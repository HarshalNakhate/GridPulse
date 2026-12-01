"""
GridPulse Smart-Meter & Weather Data Generator
Generates 2+ years (2024-01-01 to 2026-12-01 10:00) of multi-facility,
multi-meter hourly telemetry plus 5-day weather horizon, saves raw CSVs to
data/raw/, and populates data/gridpulse.db using sql/schema.sql and
sql/analytics_views.sql.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
SQL_DIR = PROJECT_ROOT / "sql"
DB_PATH = DATA_DIR / "gridpulse.db"

CURRENT_TIMESTAMP = pd.Timestamp("2026-12-01 10:00:00")
START_TIMESTAMP = pd.Timestamp("2024-01-01 00:00:00")
FORECAST_END = pd.Timestamp("2026-12-05 23:00:00")

SEED = 42


def get_season(month: int) -> str:
    if month in (6, 7, 8, 9):
        return "Summer"
    if month in (12, 1, 2):
        return "Winter"
    return "Shoulder"


def build_facilities() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "facility_id": 1,
                "facility_name": "Main Manufacturing Plant",
                "region": "Midwest Industrial Grid",
                "floor_area_sqft": 245000,
                "contracted_peak_limit_kw": 5600.0,
                "target_threshold_kw": 5142.0,
            },
            {
                "facility_id": 2,
                "facility_name": "North Cold-Storage Hub",
                "region": "Northern Logistics Corridor",
                "floor_area_sqft": 140000,
                "contracted_peak_limit_kw": 3600.0,
                "target_threshold_kw": 3250.0,
            },
            {
                "facility_id": 3,
                "facility_name": "Corporate Tech Campus",
                "region": "Metro Innovation District",
                "floor_area_sqft": 185000,
                "contracted_peak_limit_kw": 2800.0,
                "target_threshold_kw": 2450.0,
            },
        ]
    )


def build_meters() -> pd.DataFrame:
    rows = [
        # Facility 1: Main Manufacturing Plant (total peak ~5,100 - 5,800 kW)
        (1, 1, "MMP-HVAC-01", "HVAC", 1450.0),
        (2, 1, "MMP-IND-02", "Industrial Machinery", 2650.0),
        (3, 1, "MMP-LGT-03", "Lighting & Office", 580.0),
        (4, 1, "MMP-DC-04", "Data Center / Base", 920.0),
        (5, 1, "MMP-EV-05", "EV Chargers", 320.0),
        # Facility 2: North Cold-Storage Hub (total peak ~2,600 - 3,450 kW)
        (6, 2, "NCS-HVAC-01", "HVAC", 1550.0),
        (7, 2, "NCS-IND-02", "Industrial Machinery", 980.0),
        (8, 2, "NCS-LGT-03", "Lighting & Office", 340.0),
        (9, 2, "NCS-DC-04", "Data Center / Base", 520.0),
        (10, 2, "NCS-EV-05", "EV Chargers", 260.0),
        # Facility 3: Corporate Tech Campus (total peak ~1,800 - 2,650 kW)
        (11, 3, "CTC-HVAC-01", "HVAC", 860.0),
        (12, 3, "CTC-IND-02", "Industrial Machinery", 380.0),
        (13, 3, "CTC-LGT-03", "Lighting & Office", 620.0),
        (14, 3, "CTC-DC-04", "Data Center / Base", 840.0),
        (15, 3, "CTC-EV-05", "EV Chargers", 290.0),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "meter_id",
            "facility_id",
            "meter_code",
            "subsystem",
            "rated_capacity_kw",
        ],
    )


def build_tariffs() -> pd.DataFrame:
    rows = [
        # Summer (high cooling peak rates & demand charges)
        (1, "Summer", "Off-Peak", 0, 6, 0.0890, 22.50),
        (2, "Summer", "Mid-Peak", 6, 12, 0.1580, 22.50),
        (3, "Summer", "On-Peak", 12, 20, 0.2450, 22.50),
        (4, "Summer", "Mid-Peak", 20, 22, 0.1580, 22.50),
        (5, "Summer", "Off-Peak", 22, 24, 0.0890, 22.50),
        # Winter
        (6, "Winter", "Off-Peak", 0, 6, 0.0780, 16.75),
        (7, "Winter", "Mid-Peak", 6, 12, 0.1320, 16.75),
        (8, "Winter", "On-Peak", 12, 20, 0.1850, 16.75),
        (9, "Winter", "Mid-Peak", 20, 22, 0.1320, 16.75),
        (10, "Winter", "Off-Peak", 22, 24, 0.0780, 16.75),
        # Shoulder
        (11, "Shoulder", "Off-Peak", 0, 6, 0.0720, 14.50),
        (12, "Shoulder", "Mid-Peak", 6, 12, 0.1180, 14.50),
        (13, "Shoulder", "On-Peak", 12, 20, 0.1620, 14.50),
        (14, "Shoulder", "Mid-Peak", 20, 22, 0.1180, 14.50),
        (15, "Shoulder", "Off-Peak", 22, 24, 0.0720, 14.50),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "tariff_id",
            "season",
            "period_type",
            "start_hour",
            "end_hour",
            "energy_rate_per_kwh",
            "demand_charge_per_kw",
        ],
    )


def build_weather(rng: np.random.Generator) -> pd.DataFrame:
    timestamps = pd.date_range(START_TIMESTAMP, FORECAST_END, freq="1h")
    n = len(timestamps)
    day_of_year = timestamps.day_of_year.to_numpy()
    hour = timestamps.hour.to_numpy()

    # Smooth seasonal temperature curve (Midwest climate: -2C Jan to 29C Jul)
    annual_cycle = 13.5 - 14.5 * np.cos(2 * np.pi * (day_of_year - 18) / 365.25)
    diurnal_cycle = -4.2 * np.cos(2 * np.pi * (hour - 4) / 24.0)

    # Correlated multi-day weather fronts
    front_noise = np.zeros(n)
    w = 0.0
    for i in range(n):
        w = 0.985 * w + rng.normal(0.0, 0.45)
        front_noise[i] = w

    temp_c = annual_cycle + diurnal_cycle + front_noise

    # Calibrate Dec 1-5, 2026 cold snap so forecast peaks step up cleanly Wed-Fri
    df = pd.DataFrame({"timestamp": timestamps, "outdoor_temp_c": np.round(temp_c, 2)})
    dates = df["timestamp"].dt.strftime("%Y-%m-%d")
    hrs = df["timestamp"].dt.hour.to_numpy()
    diurnal_dec = -3.0 * np.cos(2 * np.pi * (hrs - 4) / 24.0)
    dec_base = {
        "2026-12-01": 6.5,
        "2026-12-02": 1.0,
        "2026-12-03": -4.0,
        "2026-12-04": -7.5,
        "2026-12-05": 3.0,
    }
    for d_str, base_t in dec_base.items():
        mask = dates == d_str
        df.loc[mask, "outdoor_temp_c"] = np.round(base_t + diurnal_dec[mask], 2)

    df["cdh"] = np.maximum(0.0, df["outdoor_temp_c"] - 22.0).round(2)
    df["hdh"] = np.maximum(0.0, 18.0 - df["outdoor_temp_c"]).round(2)
    return df


# 24-hour weekday profile shapes (normalized 0..1) per subsystem
WEEKDAY_SHAPES = {
    "HVAC": np.array(
        [
            0.33, 0.31, 0.30, 0.30, 0.32, 0.37,
            0.50, 0.66, 0.78, 0.88, 0.96, 0.96,
            0.97, 0.98, 0.98, 0.97, 0.95, 0.93,
            0.91, 0.88, 0.84, 0.78, 0.68, 0.54,
        ]
    ),
    "Industrial Machinery": np.array(
        [
            0.21, 0.20, 0.20, 0.20, 0.21, 0.27,
            0.44, 0.67, 0.84, 0.94, 0.99, 0.98,
            0.97, 0.98, 0.98, 0.97, 0.96, 0.94,
            0.92, 0.89, 0.85, 0.78, 0.66, 0.50,
        ]
    ),
    "Lighting & Office": np.array(
        [
            0.16, 0.15, 0.15, 0.15, 0.16, 0.21,
            0.37, 0.62, 0.86, 0.95, 0.99, 0.98,
            0.96, 0.97, 0.98, 0.97, 0.94, 0.88,
            0.78, 0.66, 0.54, 0.42, 0.30, 0.22,
        ]
    ),
    "Data Center / Base": np.array(
        [
            0.86, 0.85, 0.85, 0.85, 0.86, 0.87,
            0.89, 0.92, 0.95, 0.97, 0.99, 0.99,
            1.00, 1.00, 0.99, 0.99, 0.98, 0.97,
            0.96, 0.95, 0.93, 0.91, 0.90, 0.89,
        ]
    ),
    "EV Chargers": np.array(
        [
            0.08, 0.06, 0.05, 0.05, 0.06, 0.10,
            0.25, 0.55, 0.85, 0.96, 1.00, 0.88,
            0.74, 0.62, 0.55, 0.50, 0.46, 0.42,
            0.36, 0.28, 0.22, 0.16, 0.12, 0.09,
        ]
    ),
}

# Weekend scale multiplier per subsystem
WEEKEND_MULT = {
    "HVAC": 0.68,
    "Industrial Machinery": 0.56,
    "Lighting & Office": 0.42,
    "Data Center / Base": 0.95,
    "EV Chargers": 0.35,
}

# Day-of-week subtle operational ramp (Mon=0 .. Sun=6)
DOW_MULT = np.array([0.99, 1.015, 1.035, 1.065, 1.085, 1.00, 0.96])

# Facility-specific peak scaling factors per subsystem (calibrated so Facility 1 hits ~5,100-5,350 kW winter/summer peaks)
FACILITY_SUBSYSTEM_BASE = {
    1: {  # Main Manufacturing Plant
        "HVAC": 950.0,
        "Industrial Machinery": 2260.0,
        "Lighting & Office": 440.0,
        "Data Center / Base": 835.0,
        "EV Chargers": 195.0,
    },
    2: {  # North Cold-Storage Hub
        "HVAC": 1120.0,
        "Industrial Machinery": 810.0,
        "Lighting & Office": 250.0,
        "Data Center / Base": 460.0,
        "EV Chargers": 165.0,
    },
    3: {  # Corporate Tech Campus
        "HVAC": 590.0,
        "Industrial Machinery": 240.0,
        "Lighting & Office": 490.0,
        "Data Center / Base": 730.0,
        "EV Chargers": 210.0,
    },
}


def generate_readings(
    meters: pd.DataFrame, weather: pd.DataFrame, rng: np.random.Generator
) -> tuple[pd.DataFrame, list[dict]]:
    # Actual readings stop at CURRENT_TIMESTAMP (2026-12-01 10:00:00)
    w_hist = weather[weather["timestamp"] <= CURRENT_TIMESTAMP].copy().reset_index(drop=True)
    ts = w_hist["timestamp"]
    hours = ts.dt.hour.to_numpy()
    dow = ts.dt.day_of_week.to_numpy()
    is_weekend = (dow >= 5).astype(float)
    months = ts.dt.month.to_numpy()
    years = ts.dt.year.to_numpy()
    cdh = w_hist["cdh"].to_numpy()
    hdh = w_hist["hdh"].to_numpy()
    temp_c = w_hist["outdoor_temp_c"].to_numpy()
    n = len(w_hist)

    # Slight YoY growth (+2.2% per year) for realistic YoY comparisons
    yoy_factor = 1.0 + 0.022 * (years - 2024)

    # Seasonal envelope
    season_mult = np.where(
        np.isin(months, [6, 7, 8, 9]),
        1.06,
        np.where(np.isin(months, [12, 1, 2]), 1.02, 0.94),
    )

    all_frames = []
    injected_ground_truth: list[dict] = []

    for _, m_row in meters.iterrows():
        meter_id = int(m_row["meter_id"])
        fac_id = int(m_row["facility_id"])
        sub = m_row["subsystem"]
        rated = float(m_row["rated_capacity_kw"])

        base_kw = FACILITY_SUBSYSTEM_BASE[fac_id][sub]
        diurnal = WEEKDAY_SHAPES[sub][hours]
        wknd_scale = np.where(is_weekend > 0.5, WEEKEND_MULT[sub], 1.0)
        dow_scale = DOW_MULT[dow]

        # Temperature sensitivity (HVAC responds strongly to CDH & HDH; cold storage responds strongly to CDH)
        if sub == "HVAC":
            if fac_id == 2:  # Cold storage refrigeration works harder in warm weather
                temp_adj = 1.0 + 0.026 * cdh + 0.004 * hdh
            else:
                temp_adj = 1.0 + 0.022 * cdh + 0.011 * hdh
        elif sub == "Industrial Machinery":
            temp_adj = 1.0 + 0.004 * cdh + 0.003 * hdh
        else:
            temp_adj = 1.0 + 0.002 * cdh + 0.001 * hdh

        # Smooth multi-day autocorrelation noise + random jitter
        noise = rng.normal(1.0, 0.024, size=n)
        kw = base_kw * diurnal * wknd_scale * dow_scale * season_mult * yoy_factor * temp_adj * noise

        # Power factor realistic per subsystem
        base_pf = {
            "HVAC": 0.91,
            "Industrial Machinery": 0.88,
            "Lighting & Office": 0.96,
            "Data Center / Base": 0.98,
            "EV Chargers": 0.95,
        }[sub]
        pf = np.clip(base_pf + rng.normal(0.0, 0.012, size=n), 0.78, 0.998)

        # Inject controlled anomalies into historical periods (avoiding current day 2026-12-01 so current day stays clean for calibration)
        not_today = (ts.dt.strftime("%Y-%m-%d") != "2026-12-01").to_numpy()

        # 1. Peak Surge anomalies (09:00-19:00 on weekdays)
        if sub in ("HVAC", "Industrial Machinery"):
            cand_peak = np.where(
                not_today & (is_weekend < 0.5) & (hours >= 10) & (hours <= 18)
            )[0]
            chosen = rng.choice(cand_peak, size=min(14, len(cand_peak)), replace=False)
            for idx in chosen:
                mult = rng.uniform(1.38, 1.58)
                kw[idx] *= mult
                injected_ground_truth.append(
                    {"meter_id": meter_id, "idx": int(idx), "type": "Peak Surge"}
                )

        # 2. Off-Hours Phantom Load (22:00-04:00)
        if sub in ("Industrial Machinery", "Lighting & Office", "HVAC"):
            cand_night = np.where(
                not_today & ((hours >= 22) | (hours <= 4))
            )[0]
            chosen = rng.choice(cand_night, size=min(12, len(cand_night)), replace=False)
            for idx in chosen:
                mult = rng.uniform(1.75, 2.35)
                kw[idx] *= mult
                injected_ground_truth.append(
                    {"meter_id": meter_id, "idx": int(idx), "type": "Off-Hours Phantom Load"}
                )

        # 3. Sensor Drop (on high-load meters)
        if sub in ("Data Center / Base", "Industrial Machinery"):
            cand_drop = np.where(not_today & (hours >= 6) & (hours <= 20))[0]
            chosen = rng.choice(cand_drop, size=min(6, len(cand_drop)), replace=False)
            for idx in chosen:
                kw[idx] *= rng.uniform(0.04, 0.10)
                injected_ground_truth.append(
                    {"meter_id": meter_id, "idx": int(idx), "type": "Sensor Drop"}
                )

        # 4. Ensure recent visible anomalies in late Nov 2026 for immediate dashboard inspection
        if fac_id == 1 and sub == "Industrial Machinery":
            recent_surge_ts = pd.Timestamp("2026-11-30 14:00:00")
            match = np.where(ts == recent_surge_ts)[0]
            if len(match) > 0:
                kw[match[0]] *= 1.36
        if fac_id == 1 and sub == "HVAC":
            recent_phantom_ts = pd.Timestamp("2026-11-29 02:00:00")
            match = np.where(ts == recent_phantom_ts)[0]
            if len(match) > 0:
                kw[match[0]] *= 2.15
        if fac_id == 2 and sub == "HVAC":
            recent_ncs_ts = pd.Timestamp("2026-11-28 15:00:00")
            match = np.where(ts == recent_ncs_ts)[0]
            if len(match) > 0:
                kw[match[0]] *= 1.44
        if fac_id == 3 and sub == "Data Center / Base":
            recent_drop_ts = pd.Timestamp("2026-11-27 11:00:00")
            match = np.where(ts == recent_drop_ts)[0]
            if len(match) > 0:
                kw[match[0]] *= 0.07

        kw = np.clip(kw, 5.0, rated * 1.15)
        kwh = kw * rng.uniform(0.992, 1.008, size=n)

        df_m = pd.DataFrame(
            {
                "meter_id": meter_id,
                "timestamp": ts,
                "reading_date": ts.dt.strftime("%Y-%m-%d"),
                "hour_of_day": hours,
                "kw_demand": np.round(kw, 2),
                "kwh_consumed": np.round(kwh, 2),
                "power_factor": np.round(pf, 3),
                "outdoor_temp_c": temp_c,
            }
        )
        all_frames.append(df_m)

    readings = pd.concat(all_frames, ignore_index=True)

    # Calibrate Main Manufacturing Plant (facility_id=1, meter_ids 1..5) on 2026-12-01 (00:00..10:00)
    # Target: 10:00 AM total demand = 5,100.0 kW; cumulative 00:00..10:00 kWh = 31,050.0 kWh
    target_today_hourly = {
        0: 1850.0,
        1: 1840.0,
        2: 1835.0,
        3: 1840.0,
        4: 1860.0,
        5: 1875.0,
        6: 2450.0,
        7: 3350.0,
        8: 4200.0,
        9: 4850.0,
        10: 5100.0,
    }
    # Sum = 1850+1840+1835+1840+1860+1875+2450+3350+4200+4850+5100 = 31,050.0 kWh!
    fac1_mask = (readings["meter_id"].isin([1, 2, 3, 4, 5])) & (
        readings["reading_date"] == "2026-12-01"
    )
    for hr, target_kw in target_today_hourly.items():
        hr_mask = fac1_mask & (readings["hour_of_day"] == hr)
        current_sum = readings.loc[hr_mask, "kw_demand"].sum()
        if current_sum > 0:
            scale = target_kw / current_sum
            readings.loc[hr_mask, "kw_demand"] = (
                readings.loc[hr_mask, "kw_demand"] * scale
            ).round(2)
            # Adjust largest meter by tiny rounding diff so exact sum matches target_kw
            diff_kw = round(target_kw - readings.loc[hr_mask, "kw_demand"].sum(), 2)
            max_idx = readings.loc[hr_mask, "kw_demand"].idxmax()
            readings.loc[max_idx, "kw_demand"] = round(
                readings.loc[max_idx, "kw_demand"] + diff_kw, 2
            )
            readings.loc[hr_mask, "kwh_consumed"] = readings.loc[hr_mask, "kw_demand"]

    readings["timestamp"] = readings["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    readings.insert(0, "reading_id", np.arange(1, len(readings) + 1))
    return readings, injected_ground_truth


def populate_sqlite(
    facilities: pd.DataFrame,
    meters: pd.DataFrame,
    tariffs: pd.DataFrame,
    readings: pd.DataFrame,
) -> None:
    if DB_PATH.exists():
        DB_PATH.unlink()

    schema_sql = (SQL_DIR / "schema.sql").read_text(encoding="utf-8")
    views_sql = (SQL_DIR / "analytics_views.sql").read_text(encoding="utf-8")

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.executescript(schema_sql)
        facilities.to_sql("facilities", conn, if_exists="append", index=False)
        meters.to_sql("meters", conn, if_exists="append", index=False)
        tariffs.to_sql("tariff_schedules", conn, if_exists="append", index=False)

        # Chunked insert for speed and low memory overhead
        readings.to_sql(
            "meter_readings",
            conn,
            if_exists="append",
            index=False,
            chunksize=25000,
        )
        conn.executescript(views_sql)
        conn.commit()
    finally:
        conn.close()


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(SEED)

    facilities = build_facilities()
    meters = build_meters()
    tariffs = build_tariffs()
    weather = build_weather(rng)
    readings, _ = generate_readings(meters, weather, rng)

    facilities.to_csv(RAW_DIR / "facilities.csv", index=False)
    meters.to_csv(RAW_DIR / "meters.csv", index=False)
    tariffs.to_csv(RAW_DIR / "tariff_schedules.csv", index=False)
    weather.to_csv(RAW_DIR / "weather_hourly.csv", index=False)
    readings.to_csv(RAW_DIR / "meter_readings.csv", index=False)

    populate_sqlite(facilities, meters, tariffs, readings)

    # Print verification summary
    fac1_today = readings[
        (readings["meter_id"].isin([1, 2, 3, 4, 5]))
        & (readings["reading_date"] == "2026-12-01")
    ]
    current_10am_kw = fac1_today[fac1_today["hour_of_day"] == 10]["kw_demand"].sum()
    cum_kwh_today = fac1_today["kwh_consumed"].sum()

    print(f"Generated {len(facilities)} facilities, {len(meters)} meters, {len(tariffs)} tariff rows")
    print(f"Generated {len(readings):,} hourly meter readings ({START_TIMESTAMP:%Y-%m-%d} to {CURRENT_TIMESTAMP:%Y-%m-%d %H:%M})")
    print(f"Main Manufacturing Plant @ 2026-12-01 10:00 -> Current Demand: {current_10am_kw:,.2f} kW")
    print(f"Main Manufacturing Plant 2026-12-01 (00:00-10:00) -> Cumulative kWh: {cum_kwh_today:,.2f} kWh")
    print(f"Saved raw CSVs to {RAW_DIR}")
    print(f"Populated SQLite database at {DB_PATH}")


if __name__ == "__main__":
    main()
