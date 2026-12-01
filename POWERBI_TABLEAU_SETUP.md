# GridPulse — Power BI & Tableau BI Setup Guide

This guide describes how to connect **Power BI Desktop** or **Tableau Public / Desktop** to the denormalized star-schema exports in `data/bi_exports/` and recreate the GridPulse dark telemetry energy analytics suite.

---

## 1. Star-Schema Export Files (`data/bi_exports/`)

| File | Role | Grain | Key Columns |
| :--- | :--- | :--- | :--- |
| `dim_facilities.csv` | Dimension | 1 row per facility | `facility_id` (PK), `facility_name`, `region`, `floor_area_sqft`, `contracted_peak_limit_kw`, `target_threshold_kw` |
| `dim_meters.csv` | Dimension | 1 row per sub-meter | `meter_id` (PK), `facility_id` (FK), `meter_code`, `subsystem`, `rated_capacity_kw` |
| `dim_tariffs.csv` | Dimension | 1 row per season × TOU block | `tariff_id` (PK), `season`, `period_type`, `start_hour`, `end_hour`, `energy_rate_per_kwh`, `demand_charge_per_kw` |
| `fact_hourly_consumption.csv` | Fact | Facility × Hour | `facility_id` (FK), `timestamp`, `reading_date`, `season`, `period_type`, `total_kw`, `predicted_kw`, `total_kwh`, `hvac_kw`, `machinery_kw`, `lighting_kw`, `datacenter_kw`, `ev_kw`, `hourly_energy_cost`, `is_threshold_breach` |
| `fact_daily_peaks.csv` | Fact | Facility × Day | `facility_id` (FK), `reading_date`, `season`, `daily_kwh`, `avg_daily_kw`, `peak_kw`, `excess_over_threshold_kw`, `load_factor_pct`, `breach_hours_count`, `daily_energy_cost` |
| `fact_anomalies.csv` | Fact | Detected Anomaly Event | `facility_id` (FK), `meter_id` (FK), `subsystem`, `timestamp`, `reading_date`, `actual_kw`, `predicted_kw`, `residual_kw`, `deviation_pct`, `z_mad`, `anomaly_score`, `anomaly_type`, `estimated_excess_cost` |
| `fact_forecast_5day.csv` | Fact | Facility × Forecast Hour (5-Day Horizon) | `facility_id` (FK), `timestamp`, `reading_date`, `season`, `hour_of_day`, `predicted_kw`, `outdoor_temp_c` |

Also create a standard **Date Dimension (`dim_date`)** in Power BI / Tableau from `fact_hourly_consumption[reading_date]` so YoY time-intelligence functions (`SAMEPERIODLASTYEAR`, `DATEADD`) evaluate cleanly.

---

## 2. Data Model Relationships (`1:*`)

Configure all relationships as **Single-direction (`1` → `*`)** from Dimensions to Facts:

1. `dim_facilities[facility_id]` (1) ──▶ (*) `dim_meters[facility_id]`
2. `dim_facilities[facility_id]` (1) ──▶ (*) `fact_hourly_consumption[facility_id]`
3. `dim_facilities[facility_id]` (1) ──▶ (*) `fact_daily_peaks[facility_id]`
4. `dim_facilities[facility_id]` (1) ──▶ (*) `fact_anomalies[facility_id]`
5. `dim_facilities[facility_id]` (1) ──▶ (*) `fact_forecast_5day[facility_id]`
6. `dim_meters[meter_id]` (1) ──▶ (*) `fact_anomalies[meter_id]` *(set cross-filter direction to Single; deactivate if ambiguous with facility_id and rely on `USERELATIONSHIP` when slicing by meter)*
7. `dim_date[Date]` (1) ──▶ (*) `fact_hourly_consumption[reading_date]`
8. `dim_date[Date]` (1) ──▶ (*) `fact_daily_peaks[reading_date]`
9. `dim_date[Date]` (1) ──▶ (*) `fact_anomalies[reading_date]`

---

## 3. Ready-to-Paste Power BI DAX Measures

Create a dedicated `_Measures` table in Power BI Desktop and paste the following measures:

```dax
// 1. Total Energy Consumed (kWh)
Total kWh = SUM(fact_hourly_consumption[total_kwh])

// 2. Peak Demand (kW)
Peak Demand kW = MAX(fact_hourly_consumption[total_kw])

// 3. Load Factor % (Average Demand / Peak Demand)
Load Factor % =
VAR AvgDemand = AVERAGE(fact_hourly_consumption[total_kw])
VAR PeakDemand = [Peak Demand kW]
RETURN
DIVIDE(AvgDemand, PeakDemand, 0)

// 4. Peak Demand Penalty $ (Monthly Peak Excess over Target Threshold * Demand Charge Rate)
Peak Demand Penalty $ =
SUMX(
    SUMMARIZE(
        fact_hourly_consumption,
        dim_facilities[facility_id],
        fact_hourly_consumption[year_month],
        fact_hourly_consumption[season]
    ),
    VAR MonthlyPeak = CALCULATE(MAX(fact_hourly_consumption[total_kw]))
    VAR Threshold = CALCULATE(MAX(dim_facilities[target_threshold_kw]))
    VAR ExcessKW = MAX(0, MonthlyPeak - Threshold)
    VAR DemandRate =
        LOOKUPVALUE(
            dim_tariffs[demand_charge_per_kw],
            dim_tariffs[season], fact_hourly_consumption[season],
            dim_tariffs[period_type], "On-Peak"
        )
    RETURN ExcessKW * COALESCE(DemandRate, 16.75)
)

// 5. YoY kWh Growth %
YoY kWh Growth % =
VAR CurrentKWh = [Total kWh]
VAR PriorYearKWh =
    CALCULATE(
        [Total kWh],
        SAMEPERIODLASTYEAR(dim_date[Date])
    )
RETURN
DIVIDE(CurrentKWh - PriorYearKWh, PriorYearKWh, BLANK())

// 6. Anomaly Waste $
Anomaly Waste $ = SUM(fact_anomalies[estimated_excess_cost])

// 7. Total Energy Cost $
Base Energy Cost $ = SUM(fact_hourly_consumption[hourly_energy_cost])

// 8. Breach Hours Count
Threshold Breach Hours =
CALCULATE(
    COUNTROWS(fact_hourly_consumption),
    fact_hourly_consumption[is_threshold_breach] = 1
)
```

---

## 4. Equivalent Tableau Calculated Fields

In **Tableau Desktop / Tableau Public**, connect to the CSVs as a multi-table text data source using the same relationships above, then create these Calculated Fields:

1. **Load Factor %**:
   ```text
   AVG([Total Kw]) / MAX([Total Kw])
   ```
2. **Peak Demand Penalty $**:
   ```text
   MAX(0, MAX([Total Kw]) - MAX([Target Threshold Kw]))
   * MAX(
       CASE [Season]
           WHEN "Summer" THEN 22.50
           WHEN "Winter" THEN 16.75
           ELSE 14.50
       END
     )
   ```
   *(Compute across Facility + `DATETRUNC('month', [Timestamp])` using a Level of Detail expression:)*
   ```text
   SUM(
       { FIXED [Facility Id], DATETRUNC('month', [Timestamp]), [Season] :
           MAX(0, MAX([Total Kw]) - MAX([Target Threshold Kw]))
           * MAX(CASE [Season] WHEN "Summer" THEN 22.50 WHEN "Winter" THEN 16.75 ELSE 14.50 END)
       }
   )
   ```
3. **YoY kWh Growth %**:
   ```text
   (SUM([Total Kwh]) - LOOKUP(SUM([Total Kwh]), -12))
   / ABS(LOOKUP(SUM([Total Kwh]), -12))
   ```
   *(Computed along Table (Across) on a Monthly `YEAR([Reading Date])` × `MONTH([Reading Date])` table.)*
4. **Anomaly Waste $**:
   ```text
   SUM([Estimated Excess Cost])
   ```
5. **Breach Status Color**:
   ```text
   IF MAX([Total Kw]) >= MAX([Contracted Peak Limit Kw]) THEN "Critical Breach"
   ELSEIF MAX([Total Kw]) > MAX([Target Threshold Kw]) THEN "Threshold Warning"
   ELSE "Optimal"
   END
   ```

---

## 5. Recreating the Dark Telemetry Dashboard

Apply the GridPulse dark industrial theme in Power BI (`View → Customize current theme`) or Tableau (`Format → Workbook`):

- **Canvas Background**: `#141414`
- **Visual Card Background**: `#222225` with `1px` border `#333338` and `8px` rounded corners
- **Primary Text**: `#F4F4F5` | **Muted Labels**: `#9CA3AF` | **Gridlines**: `#2E2E32`
- **Status Accents**:
  - Optimal / Safe: `#7CB342`
  - Caution / Mid-Peak Warning: `#FBC02D`
  - Peak Breach Threshold: `#E53935`
  - Telemetry Actual Curve: `#38BDF8`

### Recommended Visual Layout
1. **Top KPI Row (3 Cards)**:
   - *Current Demand Gauge*: Bullet/Linear gauge showing latest `total_kw` vs `predicted_kw` against green/amber/red threshold bands (`0–5,100`, `5,100–5,600`, `5,600–6,000 kW`).
   - *5-Day Peak Forecast Strip*: Multi-row card or horizontal bar strip using `fact_forecast_5day` grouped by `reading_date` with conditional `P` icon/badge when `MAX(predicted_kw) > target_threshold_kw`.
   - *Daily Progress Donut*: Ring chart comparing elapsed `SUM(total_kwh)` vs remaining 24h `SUM(predicted_kw)` for the selected date.
2. **Main Load Trajectory Chart**:
   - Line & Stacked Area combo chart (`hour_of_day` on X-axis): stacked sub-meter layers (`datacenter_kw`, `machinery_kw`, `hvac_kw`, `lighting_kw`, `ev_kw`), solid `#38BDF8` line for `total_kw`, dashed `#E5E7EB` line for `predicted_kw`, and a constant red `#E53935` reference line at `target_threshold_kw`.
3. **Secondary Pages**:
   - *Anomaly Audit*: Table + Scatter plot of `actual_kw` vs `predicted_kw` colored by `anomaly_type` (`Peak Surge`, `Off-Hours Phantom Load`, `Seasonal Drift`, `Sensor Drop`).
   - *Seasonal & Tariff Matrix*: Heatmap of `season` × `hour_of_day` average kW plus Clustered Bar comparing Base Energy Cost vs Peak Demand Penalties.
