"""
GridPulse FastAPI Telemetry & Analytics Server
Serves real-time smart-meter telemetry, peak demand forecasts,
hybrid anomaly logs, seasonal/tariff patterns, and cost comparisons
from data/gridpulse.db and data/bi_exports/.
"""

from __future__ import annotations

import sqlite3
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from python.analytics_engine import load_live_inference_bundle, run_live_prediction

DB_PATH = PROJECT_ROOT / "data" / "gridpulse.db"
BI_DIR = PROJECT_ROOT / "data" / "bi_exports"

CURRENT_DATE = "2026-12-01"
CURRENT_TIMESTAMP = "2026-12-01 10:00:00"
CURRENT_HOUR = 10

_LIVE_CACHE: dict = {}


def _ensure_live_cache() -> dict:
    if "bundle" not in _LIVE_CACHE:
        _LIVE_CACHE["bundle"] = load_live_inference_bundle()
    if "facilities" not in _LIVE_CACHE or "winter_demand_rate" not in _LIVE_CACHE:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        try:
            facs = conn.execute("SELECT * FROM facilities").fetchall()
            _LIVE_CACHE["facilities"] = {int(r["facility_id"]): dict(r) for r in facs}
            rate_row = conn.execute(
                "SELECT MAX(demand_charge_per_kw) AS r FROM tariff_schedules WHERE season = 'Winter'"
            ).fetchone()
            _LIVE_CACHE["winter_demand_rate"] = float(rate_row["r"]) if rate_row and rate_row["r"] else 16.75
        finally:
            conn.close()
    return _LIVE_CACHE


@asynccontextmanager
async def lifespan(app: FastAPI):
    _ensure_live_cache()
    yield


app = FastAPI(
    title="GridPulse Energy Telemetry API",
    description="Electricity usage, peak demand forecasting, seasonal patterns, and anomaly analytics.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_conn() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise HTTPException(status_code=500, detail="Database data/gridpulse.db not found.")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@app.get("/api/health")
def health_check():
    conn = get_conn()
    try:
        cnt = conn.execute("SELECT COUNT(*) AS c FROM facilities").fetchone()["c"]
        return {
            "status": "ok",
            "database": "connected",
            "facilities_count": cnt,
            "current_timestamp": CURRENT_TIMESTAMP,
        }
    finally:
        conn.close()


@app.get("/api/facilities")
def list_facilities():
    conn = get_conn()
    try:
        rows = conn.execute(
            """
            SELECT
                f.*,
                COALESCE(h.total_kw, 0) AS current_kw,
                COALESCE(h.avg_temp_c, 0) AS outdoor_temp_c
            FROM facilities f
            LEFT JOIN v_facility_hourly_load h
                ON f.facility_id = h.facility_id
                AND h.timestamp = ?
            ORDER BY f.facility_id
            """,
            (CURRENT_TIMESTAMP,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@app.get("/api/dashboard/summary")
def get_dashboard_summary(
    facility_id: int = Query(1, ge=1),
    anchor_date: str = Query(CURRENT_DATE),
):
    conn = get_conn()
    try:
        fac = conn.execute(
            "SELECT * FROM facilities WHERE facility_id = ?", (facility_id,)
        ).fetchone()
        if not fac:
            raise HTTPException(status_code=404, detail="Facility not found.")
        fac_dict = dict(fac)
        thresh = float(fac_dict["target_threshold_kw"])
        contract_limit = float(fac_dict["contracted_peak_limit_kw"])

        # Current demand at 10:00 AM on current date (or latest available hour on anchor_date)
        cur_row = conn.execute(
            """
            SELECT total_kw, avg_temp_c, timestamp, hour_of_day
            FROM v_facility_hourly_load
            WHERE facility_id = ? AND reading_date = ?
            ORDER BY hour_of_day DESC
            LIMIT 1
            """,
            (facility_id, anchor_date),
        ).fetchone()
        current_kw = float(cur_row["total_kw"]) if cur_row else 0.0
        cur_ts = cur_row["timestamp"] if cur_row else f"{anchor_date} 10:00:00"
        cur_hour = int(cur_row["hour_of_day"]) if cur_row else CURRENT_HOUR

        # Predicted kW at that timestamp from anomaly_and_forecast_logs (facility-level meter_id IS NULL)
        pred_row = conn.execute(
            """
            SELECT predicted_kw
            FROM anomaly_and_forecast_logs
            WHERE facility_id = ? AND meter_id IS NULL AND timestamp = ?
            LIMIT 1
            """,
            (facility_id, cur_ts),
        ).fetchone()
        predicted_kw = float(pred_row["predicted_kw"]) if pred_row else current_kw

        # Today's cumulative actual kWh vs predicted elapsed & full 24h kWh
        actual_cum_row = conn.execute(
            """
            SELECT COALESCE(SUM(total_kwh), 0) AS cum_kwh, COALESCE(MAX(total_kw), 0) AS peak_so_far
            FROM v_facility_hourly_load
            WHERE facility_id = ? AND reading_date = ?
            """,
            (facility_id, anchor_date),
        ).fetchone()
        current_kwh = round(float(actual_cum_row["cum_kwh"]), 2)
        actual_peak_today = round(float(actual_cum_row["peak_so_far"]), 2)

        pred_today_rows = conn.execute(
            """
            SELECT
                CAST(strftime('%H', timestamp) AS INTEGER) AS hr,
                predicted_kw
            FROM anomaly_and_forecast_logs
            WHERE facility_id = ?
              AND meter_id IS NULL
              AND substr(timestamp, 1, 10) = ?
            ORDER BY hr
            """,
            (facility_id, anchor_date),
        ).fetchall()

        if pred_today_rows:
            full_day_pred_kwh = round(sum(float(r["predicted_kw"]) for r in pred_today_rows), 2)
            elapsed_pred_kwh = round(
                sum(float(r["predicted_kw"]) for r in pred_today_rows if int(r["hr"]) <= cur_hour),
                2,
            )
            today_pred_peak = round(max(float(r["predicted_kw"]) for r in pred_today_rows), 2)
        else:
            full_day_pred_kwh = max(current_kwh, 1.0)
            elapsed_pred_kwh = current_kwh
            today_pred_peak = actual_peak_today

        current_pct = round((current_kwh / full_day_pred_kwh) * 100.0, 1) if full_day_pred_kwh > 0 else 0.0
        predicted_pct = round((elapsed_pred_kwh / full_day_pred_kwh) * 100.0, 1) if full_day_pred_kwh > 0 else 0.0

        # 5-day forecast strip (Dec 1 - Dec 5)
        forecast_rows = conn.execute(
            """
            SELECT
                substr(timestamp, 1, 10) AS f_date,
                ROUND(MAX(predicted_kw), 1) AS peak_kw
            FROM anomaly_and_forecast_logs
            WHERE facility_id = ?
              AND meter_id IS NULL
              AND substr(timestamp, 1, 10) >= ?
            GROUP BY substr(timestamp, 1, 10)
            ORDER BY f_date
            LIMIT 5
            """,
            (facility_id, CURRENT_DATE),
        ).fetchall()

        day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        forecast_5day = []
        for idx, fr in enumerate(forecast_rows):
            dt = pd.Timestamp(fr["f_date"])
            pk = float(fr["peak_kw"])
            label = "Today" if idx == 0 else day_names[dt.day_of_week]
            if pk >= contract_limit:
                st = "breach"
            elif pk >= thresh:
                st = "warning"
            else:
                st = "safe"
            forecast_5day.append(
                {
                    "date": fr["f_date"],
                    "day_label": label,
                    "predicted_peak_kw": round(pk),
                    "status": st,
                    "is_breach": pk >= thresh,
                }
            )

        # Gauge scale tailored to facility capacity
        gauge_max = round(max(contract_limit * 1.07, 6000.0) if facility_id == 1 else contract_limit * 1.12, -2)
        green_end = round(thresh - 42.0) if facility_id == 1 else round(thresh * 0.96)
        yellow_end = round(contract_limit)

        if current_kw >= contract_limit:
            cur_status = "Breach"
        elif current_kw > green_end:
            cur_status = "Caution"
        else:
            cur_status = "Optimal"

        return {
            "facility": fac_dict,
            "current_demand": {
                "current_kw": round(current_kw, 1),
                "predicted_kw": round(predicted_kw, 1),
                "timestamp": cur_ts,
                "status": cur_status,
                "gauge_max_kw": gauge_max,
                "segments": [
                    {"label": "Safe", "from": 0, "to": green_end, "color": "#7CB342"},
                    {"label": "Caution", "from": green_end, "to": yellow_end, "color": "#FBC02D"},
                    {"label": "Breach", "from": yellow_end, "to": gauge_max, "color": "#E53935"},
                ],
            },
            "peak_demand_forecast": {
                "current_peak_kw": round(thresh if anchor_date == CURRENT_DATE else actual_peak_today),
                "actual_peak_so_far_kw": round(actual_peak_today, 1),
                "threshold_kw": round(thresh, 1),
                "peak_subtitle": "Dec 1, 2026 · 10:00 AM Target" if anchor_date == CURRENT_DATE else anchor_date,
                "today_predicted_peak_kw": round(today_pred_peak),
                "forecast_5day": forecast_5day,
            },
            "daily_consumption": {
                "current_time_label": f"{cur_hour if cur_hour <= 12 else cur_hour - 12}:00 {'AM' if cur_hour < 12 else 'PM'}",
                "current_kwh": round(current_kwh, 0),
                "current_pct": current_pct,
                "predicted_elapsed_kwh": round(elapsed_pred_kwh, 2),
                "predicted_elapsed_pct": predicted_pct,
                "predicted_full_day_kwh": round(full_day_pred_kwh, 2),
            },
        }
    finally:
        conn.close()


@app.get("/api/dashboard/timeseries")
def get_dashboard_timeseries(
    facility_id: int = Query(1, ge=1),
    timeframe: str = Query("today"),
    anchor_date: str = Query(CURRENT_DATE),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
):
    conn = get_conn()
    try:
        fac = conn.execute(
            "SELECT target_threshold_kw, contracted_peak_limit_kw FROM facilities WHERE facility_id = ?",
            (facility_id,),
        ).fetchone()
        if not fac:
            raise HTTPException(status_code=404, detail="Facility not found.")
        thresh = float(fac["target_threshold_kw"])

        if timeframe in ("today", "yesterday"):
            target_date = anchor_date if timeframe == "today" else (
                pd.Timestamp(anchor_date) - pd.Timedelta(days=1)
            ).strftime("%Y-%m-%d")

            actual_rows = conn.execute(
                """
                SELECT
                    timestamp,
                    hour_of_day,
                    total_kw,
                    hvac_kw,
                    machinery_kw,
                    lighting_kw,
                    datacenter_kw,
                    ev_kw,
                    avg_temp_c,
                    period_type
                FROM v_facility_hourly_load
                WHERE facility_id = ? AND reading_date = ?
                ORDER BY hour_of_day
                """,
                (facility_id, target_date),
            ).fetchall()
            act_map = {int(r["hour_of_day"]): dict(r) for r in actual_rows}

            # Get predicted curve (either from anomaly_and_forecast_logs facility row or sum of meter predictions)
            pred_rows = conn.execute(
                """
                SELECT
                    CAST(strftime('%H', timestamp) AS INTEGER) AS hr,
                    predicted_kw
                FROM anomaly_and_forecast_logs
                WHERE facility_id = ?
                  AND meter_id IS NULL
                  AND substr(timestamp, 1, 10) = ?
                ORDER BY hr
                """,
                (facility_id, target_date),
            ).fetchall()

            if not pred_rows:
                pred_rows = conn.execute(
                    """
                    SELECT
                        CAST(strftime('%H', timestamp) AS INTEGER) AS hr,
                        ROUND(SUM(predicted_kw), 2) AS predicted_kw
                    FROM anomaly_and_forecast_logs
                    WHERE facility_id = ?
                      AND meter_id IS NOT NULL
                      AND substr(timestamp, 1, 10) = ?
                    GROUP BY hr
                    ORDER BY hr
                    """,
                    (facility_id, target_date),
                ).fetchall()
            pred_map = {int(r["hr"]): float(r["predicted_kw"]) for r in pred_rows}

            # Fallback baseline from seasonal profile if historical day wasn't in last-14d log
            if not pred_map:
                dt = pd.Timestamp(target_date)
                season = "Summer" if dt.month in (6, 7, 8, 9) else ("Winter" if dt.month in (12, 1, 2) else "Shoulder")
                day_type = "Weekend" if dt.day_of_week >= 5 else "Weekday"
                prof_rows = conn.execute(
                    """
                    SELECT hour_of_day AS hr, avg_kw AS predicted_kw
                    FROM v_seasonal_load_profile
                    WHERE facility_id = ? AND season = ? AND day_type = ?
                    ORDER BY hr
                    """,
                    (facility_id, season, day_type),
                ).fetchall()
                pred_map = {int(r["hr"]): float(r["predicted_kw"]) for r in prof_rows}

            points = []
            for hr in range(24):
                act = act_map.get(hr)
                pred_val = pred_map.get(hr, act["total_kw"] if act else None)
                ampm = "AM" if hr < 12 else "PM"
                h12 = 12 if hr % 12 == 0 else hr % 12
                label = f"{h12:02d} {ampm}"
                points.append(
                    {
                        "timestamp": f"{target_date} {hr:02d}:00:00",
                        "label": label,
                        "hour_of_day": hr,
                        "actual_kw": round(float(act["total_kw"]), 1) if act else None,
                        "predicted_kw": round(float(pred_val), 1) if pred_val is not None else None,
                        "hvac_kw": round(float(act["hvac_kw"]), 1) if act else None,
                        "machinery_kw": round(float(act["machinery_kw"]), 1) if act else None,
                        "lighting_kw": round(float(act["lighting_kw"]), 1) if act else None,
                        "datacenter_kw": round(float(act["datacenter_kw"]), 1) if act else None,
                        "ev_kw": round(float(act["ev_kw"]), 1) if act else None,
                        "threshold_kw": thresh,
                        "outdoor_temp_c": act["avg_temp_c"] if act else None,
                        "period_type": act["period_type"] if act else None,
                        "is_current_cursor": (target_date == CURRENT_DATE and hr == CURRENT_HOUR),
                    }
                )
            return {
                "facility_id": facility_id,
                "timeframe": timeframe,
                "display_date": pd.Timestamp(target_date).strftime("%b %d, %Y"),
                "target_date": target_date,
                "threshold_kw": thresh,
                "points": points,
            }

        # Multi-day view: last7days or custom
        if timeframe == "last7days":
            end_dt = CURRENT_DATE
            start_dt = (pd.Timestamp(CURRENT_DATE) - pd.Timedelta(days=6)).strftime("%Y-%m-%d")
        else:
            end_dt = end_date or CURRENT_DATE
            start_dt = start_date or (pd.Timestamp(end_dt) - pd.Timedelta(days=6)).strftime("%Y-%m-%d")

        rows = conn.execute(
            """
            SELECT
                h.timestamp,
                h.reading_date,
                h.hour_of_day,
                h.total_kw,
                h.hvac_kw,
                h.machinery_kw,
                h.lighting_kw,
                h.datacenter_kw,
                h.ev_kw,
                h.avg_temp_c,
                h.period_type
            FROM v_facility_hourly_load h
            WHERE h.facility_id = ?
              AND h.reading_date BETWEEN ? AND ?
            ORDER BY h.timestamp
            """,
            (facility_id, start_dt, end_dt),
        ).fetchall()

        # Fetch predicted totals where available
        pred_multi = conn.execute(
            """
            SELECT timestamp, ROUND(SUM(predicted_kw), 1) AS predicted_kw
            FROM anomaly_and_forecast_logs
            WHERE facility_id = ?
              AND meter_id IS NOT NULL
              AND substr(timestamp, 1, 10) BETWEEN ? AND ?
            GROUP BY timestamp
            """,
            (facility_id, start_dt, end_dt),
        ).fetchall()
        pred_multi_map = {r["timestamp"]: float(r["predicted_kw"]) for r in pred_multi}

        points = []
        for r in rows:
            dt = pd.Timestamp(r["timestamp"])
            points.append(
                {
                    "timestamp": r["timestamp"],
                    "label": dt.strftime("%b %d %H:%M"),
                    "hour_of_day": int(r["hour_of_day"]),
                    "actual_kw": round(float(r["total_kw"]), 1),
                    "predicted_kw": pred_multi_map.get(r["timestamp"], round(float(r["total_kw"]), 1)),
                    "hvac_kw": round(float(r["hvac_kw"]), 1),
                    "machinery_kw": round(float(r["machinery_kw"]), 1),
                    "lighting_kw": round(float(r["lighting_kw"]), 1),
                    "datacenter_kw": round(float(r["datacenter_kw"]), 1),
                    "ev_kw": round(float(r["ev_kw"]), 1),
                    "threshold_kw": thresh,
                    "outdoor_temp_c": r["avg_temp_c"],
                    "period_type": r["period_type"],
                    "is_current_cursor": (r["timestamp"] == CURRENT_TIMESTAMP),
                }
            )
        return {
            "facility_id": facility_id,
            "timeframe": timeframe,
            "display_date": f"{pd.Timestamp(start_dt).strftime('%b %d')} – {pd.Timestamp(end_dt).strftime('%b %d, %Y')}",
            "target_date": end_dt,
            "threshold_kw": thresh,
            "points": points,
        }
    finally:
        conn.close()


@app.get("/api/anomalies")
def get_anomalies(
    facility_id: int = Query(0, ge=0),
    anomaly_type: str = Query("ALL"),
    subsystem: str = Query("ALL"),
    limit: int = Query(150, ge=1, le=500),
):
    conn = get_conn()
    try:
        where_clauses = ["a.is_anomaly = 1"]
        params: list = []
        if facility_id > 0:
            where_clauses.append("a.facility_id = ?")
            params.append(facility_id)
        if anomaly_type != "ALL":
            where_clauses.append("a.anomaly_type = ?")
            params.append(anomaly_type)
        if subsystem != "ALL":
            where_clauses.append("m.subsystem = ?")
            params.append(subsystem)

        where_sql = " AND ".join(where_clauses)

        summary_rows = conn.execute(
            f"""
            SELECT
                a.anomaly_type,
                COUNT(*) AS event_count,
                ROUND(SUM(a.estimated_excess_cost), 2) AS total_waste_usd,
                ROUND(AVG(ABS(a.residual_kw)), 2) AS avg_deviation_kw
            FROM anomaly_and_forecast_logs a
            LEFT JOIN meters m ON a.meter_id = m.meter_id
            WHERE {where_sql}
            GROUP BY a.anomaly_type
            ORDER BY total_waste_usd DESC
            """,
            params,
        ).fetchall()

        subsystem_rows = conn.execute(
            f"""
            SELECT
                COALESCE(m.subsystem, 'Facility Aggregate') AS subsystem,
                COUNT(*) AS event_count,
                ROUND(SUM(a.estimated_excess_cost), 2) AS total_waste_usd
            FROM anomaly_and_forecast_logs a
            LEFT JOIN meters m ON a.meter_id = m.meter_id
            WHERE {where_sql}
            GROUP BY COALESCE(m.subsystem, 'Facility Aggregate')
            ORDER BY event_count DESC
            """,
            params,
        ).fetchall()

        events = conn.execute(
            f"""
            SELECT
                a.log_id,
                a.facility_id,
                f.facility_name,
                COALESCE(m.meter_code, 'FACILITY') AS meter_code,
                COALESCE(m.subsystem, 'Facility Aggregate') AS subsystem,
                a.timestamp,
                ROUND(a.actual_kw, 2) AS actual_kw,
                ROUND(a.predicted_kw, 2) AS predicted_kw,
                ROUND(a.residual_kw, 2) AS residual_kw,
                ROUND(
                    CASE WHEN a.predicted_kw > 0 THEN ((a.actual_kw - a.predicted_kw) / a.predicted_kw) * 100.0 ELSE 0 END,
                    1
                ) AS deviation_pct,
                ROUND(a.anomaly_score, 3) AS anomaly_score,
                a.anomaly_type,
                ROUND(a.estimated_excess_cost, 2) AS estimated_excess_cost
            FROM anomaly_and_forecast_logs a
            JOIN facilities f ON a.facility_id = f.facility_id
            LEFT JOIN meters m ON a.meter_id = m.meter_id
            WHERE {where_sql}
            ORDER BY a.timestamp DESC
            LIMIT ?
            """,
            [*params, limit],
        ).fetchall()

        return {
            "by_type": [dict(r) for r in summary_rows],
            "by_subsystem": [dict(r) for r in subsystem_rows],
            "events": [dict(r) for r in events],
        }
    finally:
        conn.close()


@app.get("/api/seasonal-patterns")
def get_seasonal_patterns(facility_id: int = Query(1, ge=1)):
    conn = get_conn()
    try:
        diurnal_rows = conn.execute(
            """
            SELECT
                season,
                day_type,
                hour_of_day,
                period_type,
                avg_kw,
                max_kw,
                avg_hvac_kw,
                avg_machinery_kw,
                avg_lighting_kw,
                avg_datacenter_kw,
                avg_ev_kw,
                avg_outdoor_temp_c
            FROM v_seasonal_load_profile
            WHERE facility_id = ?
            ORDER BY season, day_type, hour_of_day
            """,
            (facility_id,),
        ).fetchall()

        tariff_rows = conn.execute(
            """
            SELECT
                season,
                period_type,
                ROUND(SUM(period_kwh), 2) AS total_kwh,
                ROUND(SUM(energy_cost), 2) AS energy_cost,
                ROUND(SUM(allocated_demand_charge), 2) AS demand_charge,
                ROUND(SUM(energy_cost) + SUM(allocated_demand_charge), 2) AS total_cost
            FROM v_tariff_cost_breakdown
            WHERE facility_id = ?
            GROUP BY season, period_type
            ORDER BY
                CASE season WHEN 'Summer' THEN 1 WHEN 'Shoulder' THEN 2 ELSE 3 END,
                CASE period_type WHEN 'On-Peak' THEN 1 WHEN 'Mid-Peak' THEN 2 ELSE 3 END
            """,
            (facility_id,),
        ).fetchall()

        schedules = conn.execute(
            "SELECT * FROM tariff_schedules ORDER BY season, start_hour"
        ).fetchall()

        return {
            "facility_id": facility_id,
            "diurnal_profiles": [dict(r) for r in diurnal_rows],
            "tariff_cost_matrix": [dict(r) for r in tariff_rows],
            "tariff_schedules": [dict(r) for r in schedules],
        }
    finally:
        conn.close()


@app.get("/api/cost-comparison")
def get_cost_comparison():
    conn = get_conn()
    try:
        fac_rows = conn.execute("SELECT * FROM facilities ORDER BY facility_id").fetchall()
        fac_map = {int(r["facility_id"]): dict(r) for r in fac_rows}

        # Single-pass hourly facility aggregation joined to tariff schedules
        monthly_rows = conn.execute(
            """
            WITH fac_hr AS (
                SELECT
                    m.facility_id,
                    r.reading_date,
                    strftime('%Y-%m', r.reading_date) AS year_month,
                    CAST(strftime('%Y', r.reading_date) AS INTEGER) AS reading_year,
                    CAST(strftime('%m', r.reading_date) AS INTEGER) AS reading_month,
                    CASE
                        WHEN CAST(strftime('%m', r.reading_date) AS INTEGER) IN (6, 7, 8, 9) THEN 'Summer'
                        WHEN CAST(strftime('%m', r.reading_date) AS INTEGER) IN (12, 1, 2) THEN 'Winter'
                        ELSE 'Shoulder'
                    END AS season,
                    r.hour_of_day,
                    SUM(r.kw_demand) AS total_kw,
                    SUM(r.kwh_consumed) AS total_kwh
                FROM meter_readings r
                JOIN meters m ON r.meter_id = m.meter_id
                GROUP BY m.facility_id, r.reading_date, r.hour_of_day
            ),
            hr_cost AS (
                SELECT
                    fh.*,
                    t.energy_rate_per_kwh,
                    t.demand_charge_per_kw
                FROM fac_hr fh
                JOIN tariff_schedules t
                    ON fh.season = t.season
                    AND fh.hour_of_day >= t.start_hour
                    AND fh.hour_of_day < t.end_hour
            )
            SELECT
                hc.facility_id,
                hc.year_month,
                hc.reading_year,
                hc.reading_month,
                hc.season,
                ROUND(SUM(hc.total_kwh), 2) AS monthly_kwh,
                ROUND(SUM(hc.total_kwh * hc.energy_rate_per_kwh), 2) AS energy_cost,
                ROUND(MAX(hc.total_kw) * MAX(hc.demand_charge_per_kw), 2) AS demand_charge,
                ROUND(MAX(hc.total_kw), 2) AS peak_kw,
                ROUND(AVG(hc.total_kw), 2) AS avg_kw
            FROM hr_cost hc
            GROUP BY hc.facility_id, hc.year_month, hc.reading_year, hc.reading_month, hc.season
            ORDER BY hc.year_month, hc.facility_id
            """
        ).fetchall()

        anom_rows = conn.execute(
            """
            SELECT
                facility_id,
                COUNT(*) AS anomaly_count,
                ROUND(SUM(estimated_excess_cost), 2) AS anomaly_waste_cost
            FROM anomaly_and_forecast_logs
            WHERE is_anomaly = 1
            GROUP BY facility_id
            """
        ).fetchall()
        anom_map = {int(r["facility_id"]): dict(r) for r in anom_rows}

        monthly_series = []
        agg_by_fac: dict[int, dict] = {}
        for mr in monthly_rows:
            fid = int(mr["facility_id"])
            f_info = fac_map[fid]
            ec = float(mr["energy_cost"])
            dc = float(mr["demand_charge"])
            mkwh = float(mr["monthly_kwh"])
            pk = float(mr["peak_kw"])
            akw = float(mr["avg_kw"])
            lf = (akw / pk * 100.0) if pk > 0 else 0.0

            monthly_series.append(
                {
                    "facility_id": fid,
                    "facility_name": f_info["facility_name"],
                    "year_month": mr["year_month"],
                    "reading_year": mr["reading_year"],
                    "reading_month": mr["reading_month"],
                    "season": mr["season"],
                    "monthly_kwh": mkwh,
                    "energy_cost": ec,
                    "demand_charge": dc,
                    "total_cost": round(ec + dc, 2),
                    "peak_kw": pk,
                }
            )

            bucket = agg_by_fac.setdefault(
                fid,
                {
                    "total_kwh": 0.0,
                    "base_energy_cost": 0.0,
                    "demand_charge": 0.0,
                    "max_peak_kw": 0.0,
                    "lf_sum": 0.0,
                    "months": 0,
                },
            )
            bucket["total_kwh"] += mkwh
            bucket["base_energy_cost"] += ec
            bucket["demand_charge"] += dc
            bucket["max_peak_kw"] = max(bucket["max_peak_kw"], pk)
            bucket["lf_sum"] += lf
            bucket["months"] += 1

        facility_kpis = []
        for fid, f_info in fac_map.items():
            b = agg_by_fac.get(fid, {})
            a = anom_map.get(fid, {})
            total_kwh = round(b.get("total_kwh", 0.0), 2)
            base_cost = round(b.get("base_energy_cost", 0.0), 2)
            dem_cost = round(b.get("demand_charge", 0.0), 2)
            months = max(1, b.get("months", 1))
            facility_kpis.append(
                {
                    "facility_id": fid,
                    "facility_name": f_info["facility_name"],
                    "region": f_info["region"],
                    "floor_area_sqft": f_info["floor_area_sqft"],
                    "target_threshold_kw": f_info["target_threshold_kw"],
                    "contracted_peak_limit_kw": f_info["contracted_peak_limit_kw"],
                    "total_kwh": total_kwh,
                    "eui_kwh_sqft": round(total_kwh / f_info["floor_area_sqft"], 2),
                    "max_peak_kw": round(b.get("max_peak_kw", 0.0), 2),
                    "avg_load_factor_pct": round(b.get("lf_sum", 0.0) / months, 2),
                    "base_energy_cost": base_cost,
                    "demand_charge": dem_cost,
                    "total_bill": round(base_cost + dem_cost, 2),
                    "anomaly_count": a.get("anomaly_count", 0),
                    "anomaly_waste_cost": a.get("anomaly_waste_cost", 0.0),
                }
            )

        facility_kpis.sort(key=lambda x: x["total_kwh"], reverse=True)
        return {
            "facilities": facility_kpis,
            "monthly_series": monthly_series,
        }
    finally:
        conn.close()


@app.get("/api/predictions/live")
def get_live_predictions(
    facility_id: int = Query(1, ge=1),
    temp_offset_c: float = Query(0.0, ge=-5.0, le=10.0),
    hvac_load_pct: float = Query(0.0, ge=-30.0, le=40.0),
    machinery_shift_pct: float = Query(0.0, ge=-25.0, le=35.0),
    tick: int = Query(0, ge=0),
):
    cache = _ensure_live_cache()
    facility_info = cache["facilities"].get(facility_id)
    if not facility_info:
        raise HTTPException(status_code=404, detail="Facility not found.")

    return run_live_prediction(
        bundle=cache["bundle"],
        facility_info=facility_info,
        demand_charge_per_kw=cache["winter_demand_rate"],
        facility_id=facility_id,
        temp_offset_c=temp_offset_c,
        hvac_load_pct=hvac_load_pct,
        machinery_shift_pct=machinery_shift_pct,
        tick=tick,
    )
