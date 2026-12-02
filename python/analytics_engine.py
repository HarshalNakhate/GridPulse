"""
GridPulse Analytics Engine
1. Seasonal & Diurnal Load Decomposition + CDH/HDH Regression Forecasting
2. Hybrid Anomaly Detection (Seasonal Modified Z-Score MAD + Isolation Forest)
3. Populates anomaly_and_forecast_logs in SQLite & exports star-schema BI CSVs
   to data/bi_exports/.
"""

from __future__ import annotations

import math
import sqlite3
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import Ridge

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
BI_DIR = DATA_DIR / "bi_exports"
DB_PATH = DATA_DIR / "gridpulse.db"
LIVE_MODEL_PATH = DATA_DIR / "live_models.joblib"

CURRENT_TIMESTAMP = pd.Timestamp("2026-12-01 10:00:00")
CURRENT_DATE = "2026-12-01"
CURRENT_HOUR = 10
FORECAST_END = pd.Timestamp("2026-12-05 23:00:00")


def get_season_series(months: pd.Series) -> pd.Series:
    return np.where(
        months.isin([6, 7, 8, 9]),
        "Summer",
        np.where(months.isin([12, 1, 2]), "Winter", "Shoulder"),
    )


def fit_and_predict_meters(
    readings: pd.DataFrame, weather: pd.DataFrame, meters: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """
    Fits seasonal + day-of-week + hour-of-day baseline mu_{m, S, D, H}
    plus CDH/HDH + annual trend Ridge regression per meter, and predicts
    both historical in-sample expected load and the 5-day forecast horizon.
    Returns (hist_all, fut_all, meter_models).
    """
    df = readings.copy()
    df["ts"] = pd.to_datetime(df["timestamp"])
    df["month"] = df["ts"].dt.month
    df["year"] = df["ts"].dt.year
    df["dow"] = df["ts"].dt.day_of_week
    df["is_weekend"] = (df["dow"] >= 5).astype(int)
    df["season"] = get_season_series(df["month"])
    df["cdh"] = np.maximum(0.0, df["outdoor_temp_c"] - 22.0)
    df["hdh"] = np.maximum(0.0, 18.0 - df["outdoor_temp_c"])
    df["year_idx"] = df["year"] - 2024

    # Prepare 5-day forecast frame (2026-12-01 00:00 through 2026-12-05 23:00)
    w_fut = weather[
        (weather["timestamp"] >= "2026-12-01 00:00:00")
        & (weather["timestamp"] <= FORECAST_END.strftime("%Y-%m-%d %H:%M:%S"))
    ].copy()
    w_fut["ts"] = pd.to_datetime(w_fut["timestamp"])
    w_fut["month"] = w_fut["ts"].dt.month
    w_fut["year"] = w_fut["ts"].dt.year
    w_fut["dow"] = w_fut["ts"].dt.day_of_week
    w_fut["is_weekend"] = (w_fut["dow"] >= 5).astype(int)
    w_fut["hour_of_day"] = w_fut["ts"].dt.hour
    w_fut["season"] = get_season_series(w_fut["month"])
    w_fut["year_idx"] = w_fut["year"] - 2024

    hist_frames = []
    fut_frames = []
    meter_models: dict[int, dict] = {}

    for _, m_row in meters.iterrows():
        m_id = int(m_row["meter_id"])
        sub = m_row["subsystem"]
        fac_id = int(m_row["facility_id"])

        m_df = df[df["meter_id"] == m_id].copy().sort_values("ts").reset_index(drop=True)

        # Robust median seasonal-dow-hour baseline (immune to injected outliers)
        grp_cols = ["season", "dow", "hour_of_day"]
        mu_table = (
            m_df.groupby(grp_cols, as_index=False)["kw_demand"]
            .median()
            .rename(columns={"kw_demand": "mu_base"})
        )
        m_df = m_df.merge(mu_table, on=grp_cols, how="left")

        # Fit Ridge regression on residual (kw_demand - mu_base) vs [cdh, hdh, year_idx]
        # Exclude extreme outliers (>35% from mu) from regression fit
        clean_mask = (m_df["kw_demand"] > 0.65 * m_df["mu_base"]) & (
            m_df["kw_demand"] < 1.35 * m_df["mu_base"]
        )
        X_train = m_df.loc[clean_mask, ["cdh", "hdh", "year_idx"]].to_numpy()
        y_train = (m_df.loc[clean_mask, "kw_demand"] - m_df.loc[clean_mask, "mu_base"]).to_numpy()

        reg = Ridge(alpha=10.0)
        reg.fit(X_train, y_train)

        X_all = m_df[["cdh", "hdh", "year_idx"]].to_numpy()
        m_df["predicted_kw"] = np.clip(m_df["mu_base"] + reg.predict(X_all), 5.0, None).round(2)
        m_df["residual_kw"] = (m_df["kw_demand"] - m_df["predicted_kw"]).round(2)
        m_df["facility_id"] = fac_id
        m_df["subsystem"] = sub
        hist_frames.append(m_df)

        clean_resid = m_df.loc[clean_mask, "residual_kw"].to_numpy()
        resid_std = float(np.std(clean_resid)) if len(clean_resid) > 0 else 15.0

        mu_lookup = {
            (r["season"], int(r["dow"]), int(r["hour_of_day"])): float(r["mu_base"])
            for _, r in mu_table.iterrows()
        }
        meter_models[m_id] = {
            "meter_id": m_id,
            "facility_id": fac_id,
            "meter_code": m_row["meter_code"],
            "subsystem": sub,
            "rated_capacity_kw": float(m_row["rated_capacity_kw"]),
            "mu_lookup": mu_lookup,
            "reg": reg,
            "resid_std": resid_std,
        }

        # Predict 5-day horizon
        f_df = w_fut.copy()
        f_df["meter_id"] = m_id
        f_df["facility_id"] = fac_id
        f_df["subsystem"] = sub
        f_df = f_df.merge(mu_table, on=grp_cols, how="left")
        X_fut = f_df[["cdh", "hdh", "year_idx"]].to_numpy()
        f_df["predicted_kw"] = np.clip(f_df["mu_base"] + reg.predict(X_fut), 5.0, None).round(2)
        fut_frames.append(f_df)

    hist_all = pd.concat(hist_frames, ignore_index=True)
    fut_all = pd.concat(fut_frames, ignore_index=True)
    return hist_all, fut_all, meter_models


def detect_anomalies(
    hist_all: pd.DataFrame,
    tariffs: pd.DataFrame,
    facilities: pd.DataFrame,
    meter_models: dict | None = None,
) -> pd.DataFrame:
    """
    Combines Seasonal Modified Z-Score (MAD) and Multivariate Isolation Forest
    per meter to detect and classify Peak Surge, Off-Hours Phantom Load,
    Seasonal Drift, and Sensor Drop events.
    """
    # Map tariff energy rate & demand charge onto readings
    t_map = tariffs.copy()
    fac_thresh = facilities.set_index("facility_id")["target_threshold_kw"].to_dict()

    results = []
    for m_id, m_df in hist_all.groupby("meter_id", sort=True):
        m_df = m_df.sort_values("ts").copy().reset_index(drop=True)
        resid = m_df["residual_kw"].to_numpy()

        # 1. Seasonal Modified Z-Score (MAD)
        med_r = np.median(resid)
        mad_r = np.median(np.abs(resid - med_r))
        mad_r = max(mad_r, 1.0)
        z_mad = 0.6745 * (resid - med_r) / mad_r

        # 2. Multivariate Isolation Forest features
        m_df["hour_sin"] = np.sin(2 * np.pi * m_df["hour_of_day"] / 24.0)
        m_df["hour_cos"] = np.cos(2 * np.pi * m_df["hour_of_day"] / 24.0)
        m_df["rolling_3h_mean"] = (
            m_df["kw_demand"].rolling(window=3, min_periods=1).mean()
        )
        m_df["delta_kw_1h"] = m_df["kw_demand"].diff().fillna(0.0)

        feat_cols = [
            "kw_demand",
            "hour_sin",
            "hour_cos",
            "is_weekend",
            "outdoor_temp_c",
            "rolling_3h_mean",
            "delta_kw_1h",
        ]
        iso = IsolationForest(
            n_estimators=120,
            contamination=0.012,
            random_state=42,
            n_jobs=-1,
        )
        iso_pred = iso.fit_predict(m_df[feat_cols].to_numpy())  # -1 = anomaly
        iso_score = -iso.decision_function(m_df[feat_cols].to_numpy())  # higher = more anomalous
        if meter_models is not None and m_id in meter_models:
            iso.n_jobs = 1  # Fast single-thread inference (<2ms on 24 rows)
            meter_models[m_id]["iso"] = iso
            meter_models[m_id]["resid_mad"] = float(mad_r)

        # Normalize combined anomaly score to 0..1+ scale
        combined_score = np.round(
            0.55 * (np.abs(z_mad) / 5.0) + 0.45 * np.clip(iso_score + 0.5, 0.0, 1.5),
            4,
        )

        hr = m_df["hour_of_day"].to_numpy()
        act = m_df["kw_demand"].to_numpy()
        pred = m_df["predicted_kw"].to_numpy()

        # Classification rules per DATABASE_AND_LOGIC.md
        is_sensor_drop = (act < 0.20 * pred) & (pred > 50.0)
        is_phantom = (
            ((hr >= 22) | (hr <= 5))
            & (act > 1.35 * pred)
            & ((z_mad > 2.8) | (iso_pred == -1))
        )
        is_peak_surge = (
            (hr >= 9)
            & (hr <= 20)
            & (z_mad > 3.2)
            & (act > 1.22 * pred)
        )
        # Sustained or uncategorized severe residual flagged by both detectors
        rolling_resid = (
            pd.Series(resid).rolling(window=6, min_periods=1).mean().to_numpy()
        )
        is_seasonal_drift = (
            (~is_sensor_drop)
            & (~is_phantom)
            & (~is_peak_surge)
            & (iso_pred == -1)
            & (np.abs(z_mad) > 3.5)
            & (np.abs(rolling_resid) > 2.0 * mad_r)
        )

        # Keep current day 2026-12-01 clean (not flagged as fault)
        not_today = (m_df["reading_date"] != CURRENT_DATE).to_numpy()

        anomaly_type = np.full(len(m_df), "Normal", dtype=object)
        anomaly_type[is_seasonal_drift & not_today] = "Seasonal Drift"
        anomaly_type[is_peak_surge & not_today] = "Peak Surge"
        anomaly_type[is_phantom & not_today] = "Off-Hours Phantom Load"
        anomaly_type[is_sensor_drop & not_today] = "Sensor Drop"

        is_anom = (anomaly_type != "Normal").astype(int)

        m_df["z_mad"] = np.round(z_mad, 3)
        m_df["anomaly_score"] = combined_score
        m_df["is_anomaly"] = is_anom
        m_df["anomaly_type"] = anomaly_type
        results.append(m_df)

    out = pd.concat(results, ignore_index=True)

    # Join energy rate to compute estimated_excess_cost
    rates = tariffs[["season", "start_hour", "end_hour", "energy_rate_per_kwh", "demand_charge_per_kw"]]
    out = out.merge(rates, on="season", how="left")
    out = out[
        (out["hour_of_day"] >= out["start_hour"])
        & (out["hour_of_day"] < out["end_hour"])
    ].copy()

    excess_kwh = np.maximum(0.0, out["kw_demand"] - out["predicted_kw"])
    base_waste = excess_kwh * out["energy_rate_per_kwh"]
    # Peak Surge adds marginal demand-charge impact ($/kW * 0.25 monthly amortization factor)
    demand_impact = np.where(
        out["anomaly_type"] == "Peak Surge",
        excess_kwh * (out["demand_charge_per_kw"] * 0.20),
        0.0,
    )
    out["estimated_excess_cost"] = np.where(
        (out["is_anomaly"] == 1) & (out["anomaly_type"] != "Sensor Drop"),
        np.round(base_waste + demand_impact, 2),
        0.00,
    )
    return out


def write_logs_to_sqlite(
    anom_df: pd.DataFrame, fut_df: pd.DataFrame
) -> None:
    """
    Populates anomaly_and_forecast_logs in data/gridpulse.db with:
    1. All detected meter-level anomalies + last 14 days of meter telemetry
    2. Facility-level 5-day forecast trajectory (meter_id = NULL)
    """
    recent_cutoff = (CURRENT_TIMESTAMP - pd.Timedelta(days=14)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    meter_logs = anom_df[
        (anom_df["is_anomaly"] == 1) | (anom_df["timestamp"] >= recent_cutoff)
    ][
        [
            "facility_id",
            "meter_id",
            "timestamp",
            "kw_demand",
            "predicted_kw",
            "residual_kw",
            "anomaly_score",
            "is_anomaly",
            "anomaly_type",
            "estimated_excess_cost",
        ]
    ].rename(columns={"kw_demand": "actual_kw"})

    # Aggregate 5-day facility forecast
    fac_fut = (
        fut_df.groupby(["facility_id", "timestamp"], as_index=False)["predicted_kw"]
        .sum()
        .round(2)
    )
    # Join actual facility totals for elapsed hours on 2026-12-01
    fac_actual_today = (
        anom_df[anom_df["reading_date"] == CURRENT_DATE]
        .groupby(["facility_id", "timestamp"], as_index=False)["kw_demand"]
        .sum()
        .rename(columns={"kw_demand": "actual_kw"})
    )
    fac_fut = fac_fut.merge(fac_actual_today, on=["facility_id", "timestamp"], how="left")
    fac_fut["actual_kw"] = fac_fut["actual_kw"].fillna(0.0).round(2)
    fac_fut["meter_id"] = None
    fac_fut["residual_kw"] = np.where(
        fac_fut["actual_kw"] > 0,
        (fac_fut["actual_kw"] - fac_fut["predicted_kw"]).round(2),
        0.0,
    )
    fac_fut["anomaly_score"] = 0.0
    fac_fut["is_anomaly"] = 0
    fac_fut["anomaly_type"] = "Normal"
    fac_fut["estimated_excess_cost"] = 0.0

    combined = pd.concat(
        [
            meter_logs,
            fac_fut[
                [
                    "facility_id",
                    "meter_id",
                    "timestamp",
                    "actual_kw",
                    "predicted_kw",
                    "residual_kw",
                    "anomaly_score",
                    "is_anomaly",
                    "anomaly_type",
                    "estimated_excess_cost",
                ]
            ],
        ],
        ignore_index=True,
    )
    combined["timestamp"] = combined["timestamp"].astype(str)

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("DELETE FROM anomaly_and_forecast_logs;")
        combined.to_sql(
            "anomaly_and_forecast_logs",
            conn,
            if_exists="append",
            index=False,
            chunksize=10000,
        )
        conn.commit()
    finally:
        conn.close()


def export_bi_star_schema(
    anom_df: pd.DataFrame,
    fut_df: pd.DataFrame,
    facilities: pd.DataFrame,
    meters: pd.DataFrame,
    tariffs: pd.DataFrame,
) -> None:
    """Exports clean star-schema CSVs to data/bi_exports/ for Power BI & Tableau."""
    BI_DIR.mkdir(parents=True, exist_ok=True)

    # Dimensions
    facilities.to_csv(BI_DIR / "dim_facilities.csv", index=False)
    meters.to_csv(BI_DIR / "dim_meters.csv", index=False)
    tariffs.to_csv(BI_DIR / "dim_tariffs.csv", index=False)

    # Fact 1: Hourly Facility Consumption & Sub-Meters (with predicted & cost)
    conn = sqlite3.connect(DB_PATH)
    try:
        hourly_sql = pd.read_sql("SELECT * FROM v_facility_hourly_load", conn)
        daily_sql = pd.read_sql("SELECT * FROM v_facility_daily_peaks", conn)
    finally:
        conn.close()

    fac_pred = (
        anom_df.groupby(["facility_id", "timestamp"], as_index=False)["predicted_kw"]
        .sum()
        .round(2)
    )
    hourly_out = hourly_sql.merge(fac_pred, on=["facility_id", "timestamp"], how="left")
    hourly_out.to_csv(BI_DIR / "fact_hourly_consumption.csv", index=False)

    # Fact 2: Daily Peaks
    daily_sql.to_csv(BI_DIR / "fact_daily_peaks.csv", index=False)

    # Fact 3: Detected Anomalies
    anomalies_only = anom_df[anom_df["is_anomaly"] == 1].copy()
    anomalies_only["deviation_pct"] = np.where(
        anomalies_only["predicted_kw"] > 0,
        np.round(
            (anomalies_only["kw_demand"] - anomalies_only["predicted_kw"])
            / anomalies_only["predicted_kw"]
            * 100.0,
            2,
        ),
        0.0,
    )
    fact_anom = anomalies_only[
        [
            "facility_id",
            "meter_id",
            "subsystem",
            "timestamp",
            "reading_date",
            "season",
            "hour_of_day",
            "kw_demand",
            "predicted_kw",
            "residual_kw",
            "deviation_pct",
            "z_mad",
            "anomaly_score",
            "anomaly_type",
            "estimated_excess_cost",
        ]
    ].rename(columns={"kw_demand": "actual_kw"})
    fact_anom.to_csv(BI_DIR / "fact_anomalies.csv", index=False)

    # Fact 4: 5-Day Forecast Horizon (Facility + Subsystem)
    fut_fac = (
        fut_df.groupby(["facility_id", "timestamp", "season", "hour_of_day"], as_index=False)
        .agg(
            predicted_kw=("predicted_kw", "sum"),
            outdoor_temp_c=("outdoor_temp_c", "mean"),
        )
        .round(2)
    )
    fut_fac["reading_date"] = pd.to_datetime(fut_fac["timestamp"]).dt.strftime("%Y-%m-%d")
    fut_fac.to_csv(BI_DIR / "fact_forecast_5day.csv", index=False)


def save_live_models(
    meter_models: dict,
    weather: pd.DataFrame,
    readings: pd.DataFrame,
) -> None:
    """Persists trained per-meter models and current-day context for sub-50ms live inference."""
    w_today = (
        weather[weather["timestamp"].str.startswith(CURRENT_DATE)]
        .copy()
        .sort_values("timestamp")
    )
    w_today["hour_of_day"] = pd.to_datetime(w_today["timestamp"]).dt.hour
    today_weather = [
        {"hour_of_day": int(r["hour_of_day"]), "outdoor_temp_c": float(r["outdoor_temp_c"])}
        for _, r in w_today.iterrows()
    ]

    r_today = readings[readings["reading_date"] == CURRENT_DATE]
    today_actuals = {
        (int(r["meter_id"]), int(r["hour_of_day"])): float(r["kw_demand"])
        for _, r in r_today.iterrows()
    }

    bundle = {
        "meter_models": meter_models,
        "today_weather": today_weather,
        "today_actuals": today_actuals,
        "current_date": CURRENT_DATE,
        "current_hour": CURRENT_HOUR,
    }
    joblib.dump(bundle, LIVE_MODEL_PATH, compress=3)


def load_live_inference_bundle() -> dict:
    """Loads pre-trained live model bundle, or trains on-the-fly if absent."""
    if LIVE_MODEL_PATH.exists():
        return joblib.load(LIVE_MODEL_PATH)
    meters = pd.read_csv(RAW_DIR / "meters.csv")
    tariffs = pd.read_csv(RAW_DIR / "tariff_schedules.csv")
    facilities = pd.read_csv(RAW_DIR / "facilities.csv")
    weather = pd.read_csv(RAW_DIR / "weather_hourly.csv")
    readings = pd.read_csv(RAW_DIR / "meter_readings.csv")
    hist_all, _, meter_models = fit_and_predict_meters(readings, weather, meters)
    detect_anomalies(hist_all, tariffs, facilities, meter_models=meter_models)
    save_live_models(meter_models, weather, readings)
    return joblib.load(LIVE_MODEL_PATH)


_SHED_RECOMMENDATIONS = {
    "HVAC": "Pre-cool zones & shed 15% chiller compressor staging",
    "Industrial Machinery": "Defer non-critical batch press cycle to off-peak (>8 PM)",
    "Lighting & Office": "Engage automated perimeter daylight dimming (-20%)",
    "Data Center / Base": "Shift non-urgent batch compute; maintain UPS cooling floor",
    "EV Chargers": "Throttle Level-2 fleet chargers to 50% power limit",
}


def run_live_prediction(
    bundle: dict,
    facility_info: dict,
    demand_charge_per_kw: float,
    facility_id: int,
    temp_offset_c: float = 0.0,
    hvac_load_pct: float = 0.0,
    machinery_shift_pct: float = 0.0,
    tick: int = 0,
) -> dict:
    """
    Executes sub-50ms live inference across all meters in a facility using
    the trained seasonal decomposition + Ridge CDH/HDH + Isolation Forest models.
    """
    thresh = float(facility_info["target_threshold_kw"])
    today_weather = bundle["today_weather"]
    today_actuals = bundle["today_actuals"]
    cur_hr = int(bundle.get("current_hour", CURRENT_HOUR))

    hours = np.arange(24)
    temps_base = np.array([w["outdoor_temp_c"] for w in today_weather], dtype=float)
    temps_sim = temps_base + float(temp_offset_c)

    cdh_base = np.maximum(0.0, temps_base - 22.0)
    hdh_base = np.maximum(0.0, 18.0 - temps_base)
    cdh_sim = np.maximum(0.0, temps_sim - 22.0)
    hdh_sim = np.maximum(0.0, 18.0 - temps_sim)
    year_vec = np.full(24, 2.0)  # 2026 - 2024

    X_base = np.column_stack([cdh_base, hdh_base, year_vec])
    X_sim = np.column_stack([cdh_sim, hdh_sim, year_vec])

    hour_sin = np.sin(2.0 * np.pi * hours / 24.0)
    hour_cos = np.cos(2.0 * np.pi * hours / 24.0)
    is_weekend = np.zeros(24)

    fac_meters = [
        m for m in bundle["meter_models"].values() if m["facility_id"] == facility_id
    ]
    fac_meters.sort(key=lambda m: m["meter_id"])

    total_actual = np.zeros(24)
    total_pred = np.zeros(24)
    total_sim = np.zeros(24)
    var_sum = 0.0
    risk_weighted = np.zeros(24)
    weight_sum = 0.0

    # Subtle live SCADA meter pulse during streaming (0 when tick == 0)
    pulse_mult = 1.0 + (0.0035 * math.sin(tick * 0.9) if tick > 0 else 0.0)

    subsystems_forecast = []
    for m in fac_meters:
        m_id = m["meter_id"]
        sub = m["subsystem"]
        mu_lookup = m["mu_lookup"]
        reg = m["reg"]
        iso = m["iso"]
        resid_std = float(m["resid_std"])
        var_sum += resid_std ** 2

        mu_vec = np.array(
            [mu_lookup.get(("Winter", 1, int(h)), 100.0) for h in hours], dtype=float
        )
        pred_vec = np.clip(mu_vec + reg.predict(X_base), 5.0, None)
        sim_vec = np.clip(mu_vec + reg.predict(X_sim), 5.0, None)

        if sub == "HVAC":
            # Apply HVAC slider + cooling/ventilation sensitivity for positive temp spikes
            thermal_mult = 1.0 + max(0.0, float(temp_offset_c)) * 0.008
            sim_vec = sim_vec * (1.0 + float(hvac_load_pct) / 100.0) * thermal_mult
        elif sub == "Industrial Machinery":
            sim_vec = sim_vec * (1.0 + float(machinery_shift_pct) / 100.0)

        sim_vec = np.clip(sim_vec, 5.0, m["rated_capacity_kw"] * 1.35)

        # Elapsed actuals (00:00..10:00)
        act_vec = np.array(
            [today_actuals.get((m_id, int(h)), 0.0) for h in range(cur_hr + 1)],
            dtype=float,
        )
        act_vec[-1] *= pulse_mult

        # Run Isolation Forest inference on simulated 24h trajectory
        roll3 = pd.Series(sim_vec).rolling(window=3, min_periods=1).mean().to_numpy()
        delta1 = np.diff(sim_vec, prepend=sim_vec[0])
        X_iso = np.column_stack(
            [sim_vec, hour_sin, hour_cos, is_weekend, temps_sim, roll3, delta1]
        )
        raw_df = -iso.decision_function(X_iso)  # higher => more anomalous
        # Scale nicely to 0-100 risk score
        sub_risk_vec = np.clip((raw_df + 0.16) * 210.0, 2.0, 99.0)

        total_actual[: cur_hr + 1] += act_vec
        total_pred += pred_vec
        total_sim += sim_vec
        w_sub = float(np.max(pred_vec))
        risk_weighted += sub_risk_vec * w_sub
        weight_sum += w_sub

        cur_sub_kw = float(act_vec[-1])
        base_sub_peak = float(np.max(pred_vec))
        sim_sub_peak = float(np.max(sim_vec))
        surge_pct = ((sim_sub_peak - base_sub_peak) / base_sub_peak * 100.0) if base_sub_peak > 0 else 0.0
        sub_peak_risk = float(np.max(sub_risk_vec))

        subsystems_forecast.append(
            {
                "subsystem": sub,
                "meter_code": m["meter_code"],
                "current_kw": round(cur_sub_kw, 1),
                "baseline_peak_kw": round(base_sub_peak, 1),
                "predicted_peak_kw": round(sim_sub_peak, 1),
                "pct_of_threshold": round((sim_sub_peak / thresh) * 100.0, 1),
                "expected_surge_pct": round(surge_pct, 1),
                "anomaly_risk_score": round(sub_peak_risk, 1),
                "rated_capacity_kw": float(m["rated_capacity_kw"]),
            }
        )

    fac_risk_vec = risk_weighted / max(weight_sum, 1.0)
    fac_sigma_base = math.sqrt(var_sum)

    # Horizon uncertainty widens smoothly after current hour
    horizon_mult = np.array([1.0 + 0.028 * max(0, int(h) - cur_hr) for h in hours])
    sigma_vec = fac_sigma_base * horizon_mult
    ci_half = 1.96 * sigma_vec

    # Align hour 10 simulated curve seamlessly if sliders are at baseline
    current_kw = float(total_actual[cur_hr])
    next_15m_kw = float(
        0.72 * total_sim[cur_hr] + 0.28 * total_sim[min(23, cur_hr + 1)]
    ) * (1.0 + (0.002 * math.cos(tick * 0.7) if tick > 0 else 0.0))

    peak_idx = int(np.argmax(total_sim))
    predicted_peak_today_kw = float(total_sim[peak_idx])
    peak_sigma = float(sigma_vec[peak_idx])

    # Gaussian tail probability P(Peak > Target Threshold)
    z_thresh = (predicted_peak_today_kw - thresh) / max(peak_sigma, 1.0)
    breach_prob = 0.5 * (1.0 + math.erf(z_thresh / math.sqrt(2.0))) * 100.0
    breach_prob = round(min(99.9, max(0.1, breach_prob)), 1)

    excess_kw = max(0.0, predicted_peak_today_kw - thresh)
    demand_charge_impact = round(excess_kw * float(demand_charge_per_kw), 2)

    # Add automated load-shedding recommendations when breach risk > 75%
    for sf in subsystems_forecast:
        if breach_prob > 75.0 or sf["anomaly_risk_score"] > 75.0:
            sf["recommendation"] = _SHED_RECOMMENDATIONS.get(
                sf["subsystem"], "Monitor & curtail non-essential auxiliary load"
            )
            sf["shed_recommended"] = True
        else:
            sf["recommendation"] = "Normal operating envelope — no curtailment needed"
            sf["shed_recommended"] = False

    def fmt_hour_label(hr: int) -> str:
        ampm = "AM" if hr < 12 else "PM"
        h12 = 12 if hr % 12 == 0 else hr % 12
        return f"{h12:02d} {ampm}"

    hourly_trajectory = []
    for h in range(24):
        sim_v = round(float(total_sim[h]), 1)
        upper_v = round(float(total_sim[h] + ci_half[h]), 1)
        lower_v = round(max(0.0, float(total_sim[h] - ci_half[h])), 1)
        hourly_trajectory.append(
            {
                "timestamp": f"{CURRENT_DATE} {h:02d}:00:00",
                "label": fmt_hour_label(h),
                "hour_of_day": h,
                "actual_kw": round(float(total_actual[h]), 1) if h <= cur_hr else None,
                "predicted_kw": round(float(total_pred[h]), 1),
                "simulated_kw": sim_v,
                "confidence_upper_kw": upper_v,
                "confidence_lower_kw": lower_v,
                "threshold_kw": thresh,
                "anomaly_risk_score": round(float(fac_risk_vec[h]), 1),
                "outdoor_temp_sim_c": round(float(temps_sim[h]), 1),
                "is_current_cursor": h == cur_hr,
            }
        )

    # Live SCADA clock advancing 3 seconds per tick from 10:00:00
    total_sec = (tick * 3) % 3600
    mm, ss = divmod(total_sec, 60)
    live_ts = f"{CURRENT_DATE} {cur_hr:02d}:{mm:02d}:{ss:02d}"

    return {
        "facility_id": facility_id,
        "facility_name": facility_info["facility_name"],
        "live_timestamp": live_ts,
        "current_kw": round(current_kw, 1),
        "predicted_next_15m_kw": round(next_15m_kw, 1),
        "confidence_interval_kw": round(float(ci_half[cur_hr]), 1),
        "predicted_peak_today_kw": round(predicted_peak_today_kw, 1),
        "projected_peak_time": fmt_hour_label(peak_idx),
        "target_threshold_kw": thresh,
        "breach_probability_pct": breach_prob,
        "estimated_demand_charge_impact": demand_charge_impact,
        "demand_charge_rate_per_kw": float(demand_charge_per_kw),
        "hourly_trajectory": hourly_trajectory,
        "subsystems_forecast": subsystems_forecast,
    }


def main() -> None:
    facilities = pd.read_csv(RAW_DIR / "facilities.csv")
    meters = pd.read_csv(RAW_DIR / "meters.csv")
    tariffs = pd.read_csv(RAW_DIR / "tariff_schedules.csv")
    weather = pd.read_csv(RAW_DIR / "weather_hourly.csv")
    readings = pd.read_csv(RAW_DIR / "meter_readings.csv")

    print("Fitting seasonal decomposition + CDH/HDH regression per meter...")
    hist_all, fut_all, meter_models = fit_and_predict_meters(readings, weather, meters)

    print("Running hybrid Isolation Forest + Modified Z-Score (MAD) anomaly detector...")
    anom_df = detect_anomalies(hist_all, tariffs, facilities, meter_models=meter_models)

    print("Saving live inference model bundle to data/live_models.joblib...")
    save_live_models(meter_models, weather, readings)

    print("Writing anomaly logs & 5-day forecasts to SQLite...")
    write_logs_to_sqlite(anom_df, fut_all)

    print("Exporting Power BI / Tableau star-schema CSVs to data/bi_exports/...")
    export_bi_star_schema(anom_df, fut_all, facilities, meters, tariffs)

    # Verification summary
    total_anoms = int(anom_df["is_anomaly"].sum())
    total_waste = float(anom_df["estimated_excess_cost"].sum())
    print(f"Detected {total_anoms:,} anomalies across 15 meters | Total estimated waste: ${total_waste:,.2f}")
    print(anom_df[anom_df["is_anomaly"] == 1]["anomaly_type"].value_counts().to_string())

    # Check Main Manufacturing Plant today & 5-day forecast
    f1_fut = fut_all[fut_all["facility_id"] == 1].groupby("timestamp", as_index=False)["predicted_kw"].sum()
    f1_fut["date"] = pd.to_datetime(f1_fut["timestamp"]).dt.strftime("%Y-%m-%d")
    f1_fut["hour"] = pd.to_datetime(f1_fut["timestamp"]).dt.hour
    pred_10am = f1_fut[(f1_fut["date"] == CURRENT_DATE) & (f1_fut["hour"] == 10)]["predicted_kw"].sum()
    pred_0_10_kwh = f1_fut[(f1_fut["date"] == CURRENT_DATE) & (f1_fut["hour"] <= 10)]["predicted_kw"].sum()
    pred_24h_kwh = f1_fut[f1_fut["date"] == CURRENT_DATE]["predicted_kw"].sum()
    daily_peaks = f1_fut.groupby("date")["predicted_kw"].max()

    print(f"\nMain Manufacturing Plant Predicted @ 2026-12-01 10:00: {pred_10am:,.2f} kW")
    print(f"Predicted 00:00-10:00 kWh: {pred_0_10_kwh:,.2f} kWh | Full 24h Forecast kWh: {pred_24h_kwh:,.2f} kWh")
    print(f"Current % of 24h Forecast: {31050.0 / pred_24h_kwh * 100:.1f}% | Predicted %: {pred_0_10_kwh / pred_24h_kwh * 100:.1f}%")
    print("5-Day Peak Demand Forecast (Main Manufacturing Plant):")
    print(daily_peaks.to_string())


if __name__ == "__main__":
    main()
