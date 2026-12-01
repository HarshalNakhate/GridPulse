# GridPulse — Smart Electricity Consumption, Peak Demand & Anomaly Analytics

GridPulse is an end-to-end energy telemetry, peak-demand forecasting, seasonal tariff analytics, and anomaly detection platform. It simulates 2+ years of multi-facility, multi-meter smart-meter intervals, runs a hybrid **Isolation Forest + Seasonal Modified Z-Score (MAD)** anomaly detector and **CDH/HDH seasonal load decomposition** forecaster, exports a formula-driven **Excel Cost Analysis Workbook** and **Power BI / Tableau** star-schema layer, and serves an **Industrial Dark Graphite Telemetry Dashboard** powered by **FastAPI + React + Tailwind CSS + Recharts**.

---

## Project Architecture

```text
Smart Electricity Consumption and Energy-Waste Analytics/
├── MASTER_CONTEXT.md
├── DATABASE_AND_LOGIC.md
├── BI_AND_EXCEL_SPEC.md
├── POWERBI_TABLEAU_SETUP.md
├── README.md
├── requirements.txt
├── sql/
│   ├── schema.sql                # Normalized 5-table DDL + time-series indexes
│   ├── analytics_views.sql       # Enriched readings, hourly/daily peaks, seasonal & tariff views
│   └── kpi_queries.sql           # Executive BI, peak windows, YoY, and anomaly impact queries
├── python/
│   ├── generate_data.py          # Seeded 2024–2026 smart-meter & weather generator
│   ├── analytics_engine.py       # Seasonal decomposition + CDH/HDH forecast + hybrid anomaly engine
│   └── export_excel.py           # Formula-driven multi-tab Excel workbook generator
├── data/
│   ├── raw/                      # facilities.csv, meters.csv, tariff_schedules.csv, weather_hourly.csv, meter_readings.csv
│   ├── bi_exports/               # Star-schema CSVs (dim_* and fact_*) for Power BI & Tableau
│   └── gridpulse.db              # Populated SQLite warehouse
├── excel/
│   └── GridPulse_Energy_Cost_Analysis.xlsx
├── backend/
│   └── main.py                   # FastAPI REST telemetry, forecast, anomaly & cost API
└── frontend/                     # React + Vite + Tailwind CSS + Recharts dark dashboard
```

---

## 1. Python Environment Setup

Install Python dependencies (Python 3.10+ recommended):

```bash
pip install -r requirements.txt
```

---

## 2. Data Engineering & Analytics Pipeline

Run the three Python pipeline scripts in order from the project root:

```bash
# Step 1: Generate raw smart-meter & weather CSVs + initialize SQLite schema & views
python python/generate_data.py

# Step 2: Run seasonal decomposition forecasting & hybrid Isolation Forest + MAD anomaly detection
python python/analytics_engine.py

# Step 3: Export formula-driven Excel workbook (excel/GridPulse_Energy_Cost_Analysis.xlsx)
python python/export_excel.py
```

### What Gets Generated
- **`data/gridpulse.db`**: Normalized SQLite database (`facilities`, `meters`, `tariff_schedules`, `meter_readings`, `anomaly_and_forecast_logs`) with 5 analytical SQL views and 383,565+ hourly interval readings across 3 facilities and 15 sub-meters (`2024-01-01` to `2026-12-01 10:00`).
- **`data/bi_exports/`**: Clean star-schema CSVs (`dim_facilities.csv`, `dim_meters.csv`, `dim_tariffs.csv`, `fact_hourly_consumption.csv`, `fact_daily_peaks.csv`, `fact_anomalies.csv`, `fact_forecast_5day.csv`).
- **`excel/GridPulse_Energy_Cost_Analysis.xlsx`**: 4-tab formatted workbook (`Executive_Cost_Summary`, `Facility_Monthly_Comparison`, `Peak_Demand_Events`, `Anomaly_Audit_Log`) with live Excel formulas (`SUM`, `MAX`, `AVERAGE`, `COUNTIF`, YoY `%`, EUI), conditional formatting, and embedded Excel charts.

---

## 3. SQL Warehouse & BI Queries

The SQL layer is compatible with SQLite (and standard SQL for PostgreSQL migration):
- `sql/schema.sql`: Defines the 5 normalized tables and time-series indexes.
- `sql/analytics_views.sql`: Defines `v_readings_enriched`, `v_facility_hourly_load`, `v_facility_daily_peaks`, `v_seasonal_load_profile`, and `v_tariff_cost_breakdown`.
- `sql/kpi_queries.sql`: Contains 6 ready-to-run executive BI queries (facility KPIs, top 25 peak demand windows, season × tariff costs, YoY monthly comparisons, anomaly impact by subsystem, and subsystem load shares).

You can execute any KPI query against SQLite via Python or `sqlite3`:

```bash
python -c "import sqlite3, pandas as pd; c=sqlite3.connect('data/gridpulse.db'); print(pd.read_sql('SELECT * FROM v_facility_daily_peaks LIMIT 10', c))"
```

---

## 4. Power BI & Tableau Setup

See [POWERBI_TABLEAU_SETUP.md](POWERBI_TABLEAU_SETUP.md) for:
- Exact `1:*` star-schema relationship mappings across `data/bi_exports/*.csv`
- Ready-to-paste **Power BI DAX Measures** (`Load Factor %`, `Peak Demand Penalty $`, `YoY kWh Growth %`, `Anomaly Waste $`)
- Equivalent **Tableau Calculated Fields** and dark-theme dashboard layout instructions.

---

## 5. Interactive Telemetry Web Dashboard

### Start the FastAPI Backend (Port 8000)

```bash
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Key API endpoints:
- `GET /api/health` — Database connectivity & current telemetry timestamp
- `GET /api/facilities` — Facility directory & latest kW load
- `GET /api/dashboard/summary?facility_id=1&anchor_date=2026-12-01` — Top 3-card gauge, 5-day peak forecast strip, and daily progress metrics
- `GET /api/dashboard/timeseries?facility_id=1&timeframe=today` — Hourly actual, predicted, threshold, and sub-meter breakdown (`today`, `yesterday`, `last7days`, `custom`)
- `GET /api/anomalies` — Filterable Isolation Forest + MAD anomaly audit logs
- `GET /api/seasonal-patterns?facility_id=1` — Diurnal seasonal curves & TOU tariff breakdown
- `GET /api/cost-comparison` — Multi-year facility cost, EUI, and demand charge comparison

### Start the React + Vite Frontend (Port 5173)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser (Vite proxies `/api/*` requests directly to `http://127.0.0.1:8000`).

To produce a production build:

```bash
cd frontend
npm run build
```
