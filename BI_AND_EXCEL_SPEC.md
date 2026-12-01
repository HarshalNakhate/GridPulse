# EXCEL COST ANALYSIS & POWER BI / TABLEAU SPECIFICATION

## 1. Automated Excel Workbook (`excel/GridPulse_Energy_Cost_Analysis.xlsx`)
Generated via `python/export_excel.py` using `openpyxl` with clean formatting (Dark Slate `#1E293B` headers, white bold text, frozen panes, auto-column widths, currency `$#,##0.00` and `#,##0.0 "kW"` formats, plus native Excel charts):
- **Tab 1: `Executive_Cost_Summary`**:
  - Live Excel formula KPI summary (`SUM`, `AVERAGE`, `MAX`, `COUNTIF`, `SUMIFS`) referencing Tabs 2–4: Total kWh Consumed, Peak Demand (kW), Base Energy Cost ($), Peak Demand Charge ($), Anomaly Waste Cost ($), and Load Factor `%`.
  - Season-over-Season & Tariff Period comparison table (`Summer`, `Winter`, `Shoulder` × `On-Peak`, `Mid-Peak`, `Off-Peak`) + embedded Excel Clustered Column Chart comparing Energy Cost vs. Demand Charges.
- **Tab 2: `Facility_Monthly_Comparison`**:
  - Monthly breakdown across facilities (`Main Manufacturing Plant`, `North Cold-Storage Hub`, `Corporate Tech Campus`) with YoY Variance `%` formulas (`=(Current - Prior)/Prior`), Energy Use Intensity (`kWh / sqft`), and conditional formatting highlighting peak months.
- **Tab 3: `Peak_Demand_Events`**:
  - Top 50 highest peak demand intervals showing `Date`, `Timestamp`, `Facility`, `Actual Peak kW`, `Threshold kW`, `Excess kW` (`=MAX(0, Actual - Threshold)`), `Demand Penalty ($)`, and `Primary Driving Subsystem`.
- **Tab 4: `Anomaly_Audit_Log`**:
  - Detected unusual consumption events with `Timestamp`, `Meter`, `Subsystem`, `Expected kW`, `Actual kW`, `Deviation %`, `Anomaly Type`, and `Estimated Waste ($)` with red/amber conditional formatting.

## 2. Power BI & Tableau Ready Layer (`data/bi_exports/`)
- Export clean star-schema CSVs (`fact_hourly_consumption.csv`, `fact_daily_peaks.csv`, `fact_anomalies.csv`, `dim_facilities.csv`, `dim_meters.csv`, `dim_tariffs.csv`) and write `POWERBI_TABLEAU_SETUP.md` containing:
  - Exact data-model relationship mappings (`1:*`).
  - Ready-to-paste **Power BI DAX Measures** (`Load Factor %`, `Peak Demand Penalty $`, `YoY kWh Growth %`, `Anomaly Waste $`).
  - Equivalent **Tableau Calculated Fields** and step-by-step instructions to recreate the dark telemetry dashboard in Power BI Desktop or Tableau Public.