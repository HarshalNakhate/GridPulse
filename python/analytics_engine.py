"""
GridPulse Analytics Engine
1. Seasonal & Diurnal Load Decomposition + CDH/HDH Regression Forecasting
2. Hybrid Anomaly Detection (Seasonal Modified Z-Score MAD + Isolation Forest)
3. Populates anomaly_and_forecast_logs in SQLite & exports star-schema BI CSVs
   to data/bi_exports/.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import Ridge

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
BI_DIR = DATA_DIR / "bi_exports"
DB_PATH = DATA_DIR / "gridpulse.db"

CURRENT_TIMESTAMP = pd.Timestamp("2026-12-01 10:00:00")
CURRENT_DATE = "2026-12-01"
FORECAST_END = pd.Timestamp("2026-12-05 23:00:00")


def get_season_series(months: pd.Series) -> pd.Series:
    return np.where(
        months.isin([6, 7, 8, 9]),
        "Summer",
        np.where(months.isin([12, 1, 2]), "Winter", "Shoulder"),
    )


def fit_and_predict_meters(
    readings: pd.DataFrame, weather: pd.DataFrame, meters: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Fits seasonal + day-of-week + hour-of-day baseline mu_{m, S, D, H}
    plus CDH/HDH + annual trend Ridge regression per meter, and predicts
    both historical in-sample expected load and the 5-day forecast horizon.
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
    return hist_all, fut_all


def detect_anomalies(
    hist_all: pd.DataFrame, tariffs: pd.DataFrame, facilities: pd.DataFrame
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


def main() -> None:
    facilities = pd.read_csv(RAW_DIR / "facilities.csv")
    meters = pd.read_csv(RAW_DIR / "meters.csv")
    tariffs = pd.read_csv(RAW_DIR / "tariff_schedules.csv")
    weather = pd.read_csv(RAW_DIR / "weather_hourly.csv")
    readings = pd.read_csv(RAW_DIR / "meter_readings.csv")

    print("Fitting seasonal decomposition + CDH/HDH regression per meter...")
    hist_all, fut_all = fit_and_predict_meters(readings, weather, meters)

    print("Running hybrid Isolation Forest + Modified Z-Score (MAD) anomaly detector...")
    anom_df = detect_anomalies(hist_all, tariffs, facilities)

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
