# DATABASE SCHEMA, FORECASTING & ANOMALY ALGORITHMS

## 1. SQL Schema Specification (`sql/schema.sql`)
Implement 5 normalized tables with foreign keys and time-series indexes:

1. **`facilities`**:
   - `facility_id` (PK), `facility_name`, `region`, `floor_area_sqft` (INT), `contracted_peak_limit_kw` (FLOAT), `target_threshold_kw` (FLOAT).
2. **`meters`**:
   - `meter_id` (PK), `facility_id` (FK), `meter_code` (UNIQUE), `subsystem` (`HVAC`, `Industrial Machinery`, `Lighting & Office`, `Data Center / Base`, `EV Chargers`), `rated_capacity_kw` (FLOAT).
3. **`tariff_schedules`**:
   - `tariff_id` (PK), `season` (`Summer`, `Winter`, `Shoulder`), `period_type` (`On-Peak`, `Mid-Peak`, `Off-Peak`), `start_hour` (INT), `end_hour` (INT), `energy_rate_per_kwh` (DECIMAL), `demand_charge_per_kw` (DECIMAL).
4. **`meter_readings`**:
   - `reading_id` (PK), `meter_id` (FK), `timestamp` (DATETIME, indexed), `reading_date` (DATE), `hour_of_day` (INT), `kw_demand` (FLOAT), `kwh_consumed` (FLOAT), `power_factor` (FLOAT), `outdoor_temp_c` (FLOAT).
5. **`anomaly_and_forecast_logs`**:
   - `log_id` (PK), `facility_id` (FK), `meter_id` (FK, NULLABLE), `timestamp` (DATETIME), `actual_kw` (FLOAT), `predicted_kw` (FLOAT), `residual_kw` (FLOAT), `anomaly_score` (FLOAT), `is_anomaly` (BOOLEAN), `anomaly_type` (`Normal`, `Peak Surge`, `Off-Hours Phantom Load`, `Seasonal Drift`, `Sensor Drop`), `estimated_excess_cost` (DECIMAL).

## 2. Analytical & ML Algorithms (`python/analytics_engine.py`)

### A. Seasonal & Diurnal Load Decomposition + Peak Forecasting
- **Expected Baseline Load ($\hat{y}_{m,t}$)**:
  Model hourly kW per meter $m$ using season $S$, day-of-week $D$, hour-of-day $H$, and Cooling/Heating Degree Hours ($CDH = \max(0, T_{out} - 22^\circ\text{C})$, $HDH = \max(0, 18^\circ\text{C} - T_{out})$):
  $$\hat{y}_{m,t} = \mu_{m, S, D, H} + \beta_1 \cdot CDH_t + \beta_2 \cdot HDH_t$$
- **Facility Total Demand ($kW_{total, t}$)**:
  $$kW_{total, t} = \sum_{m \in \text{Facility}} kW_{m, t}$$
- **Peak Demand Forecast & Breach Detection**:
  - Compute rolling 15-min/hourly peak demand $kW_{peak, d} = \max_{t \in d}(kW_{total, t})$.
  - Flag **Peak Breach Risk** whenever $\widehat{kW}_{total, t} > \text{Target Threshold kW}$ (e.g., `5,142 kW`).
- **% Daily Forecast Consumption**:
  $$\% \text{Daily Current} = \frac{\sum_{t=00:00}^{t_{now}} kWh_{actual, t}}{\sum_{t=00:00}^{23:45} \widehat{kWh}_{t}} \times 100$$

### B. Unusual Consumption / Anomaly Detection
Combine two complementary detectors so both sudden spikes and subtle off-hours waste are caught:
1. **Seasonal Modified Z-Score (MAD)**:
   $$r_{m,t} = y_{m,t} - \hat{y}_{m,t}, \quad Z_{MAD} = \frac{0.6745 \cdot (r_{m,t} - \text{median}(r))}{\text{MAD}(r)}$$
2. **Multivariate Isolation Forest (`scikit-learn`)**:
   Trained on `[kw_demand, hour_sin, hour_cos, is_weekend, outdoor_temp_c, rolling_3h_mean, delta_kw_1h]`.
3. **Classification Rules**:
   - `Peak Surge`: $|Z_{MAD}| > 3.2$ and $y_{m,t} > \hat{y}_{m,t}$ during peak hours (`09:00–20:00`).
   - `Off-Hours Phantom Load`: $y_{m,t} > 1.35 \times \hat{y}_{m,t}$ between `22:00` and `05:00` on weekends/nights.
   - `Sensor Drop`: $y_{m,t} < 0.15 \times \hat{y}_{m,t}$ when rated base load $> 50\text{ kW}$.

### C. Utility Cost & Demand Charge Formula
$$\text{Total Monthly Bill} = \sum_{t} \left(kWh_t \times \text{Rate}_{season, period(t)}\right) + \left(\max_{t \in \text{Month}}(kW_{total, t}) \times \text{DemandCharge}_{season}\right)$$