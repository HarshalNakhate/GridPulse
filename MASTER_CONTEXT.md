# MASTER CONTEXT: GridPulse — Electricity Usage, Peak Demand & Anomaly Analytics

## 1. Project Overview & Objective
GridPulse is an end-to-end electricity consumption, peak-demand forecasting, and anomaly detection analytics platform. It analyzes smart-meter intervals across facilities/zones, identifies seasonal and diurnal load patterns, detects unusual consumption spikes or base-load drift, forecasts peak kW demand against utility tariff thresholds, and quantifies demand-charge cost impacts.

## 2. Core Tech Stack & Deliverables
1. **Data Engineering & SQL Warehouse (`sql/`, `data/`)**:
   - Realistic synthetic smart-meter generator (`python/generate_data.py`) producing 15-minute / hourly interval readings across multiple facilities, substations/meters, and tariff seasons (Summer Peak, Winter, Shoulder) for 2+ years.
   - Normalized SQLite/PostgreSQL schema (`sql/schema.sql`), analytical views (`sql/analytics_views.sql`), and executive BI queries (`sql/kpi_queries.sql`).
2. **Python Anomaly Detection & Forecasting Engine (`python/analytics_engine.py`)**:
   - **Anomaly Detection**: Hybrid **Isolation Forest** + **Rolling Seasonal Z-Score (MAD)** detector flagging sudden kW spikes, off-hours phantom loads, and meter dropouts with root-cause tags (`HVAC Surge`, `Off-Hours Base Drift`, `Equipment Fault`, `Peak Tariff Breach`).
   - **Peak Demand & Consumption Forecasting**: Time-series decomposition (seasonal + day-of-week + hour-of-day + temperature regression / Gradient Boosting) predicting next-24h and 7-day peak kW demand (`Predicted Peak kW`) and `% Daily Forecast Consumption`.
3. **Excel Cost & Consumption Comparison Workbook (`excel/`)**:
   - Automated Python generator (`python/export_excel.py`) producing a formatted, formula-driven multi-tab workbook (`GridPulse_Energy_Cost_Analysis.xlsx`) comparing On-Peak vs. Off-Peak kWh, Demand Charge ($/kW) penalties, YoY seasonal shifts, and anomaly cost impact.
4. **Interactive Telemetry Web Dashboard (`backend/` & `frontend/`)**:
   - FastAPI backend serving SQL/Python telemetry, forecast curves, and anomaly logs.
   - React + Vite + Tailwind CSS + Recharts dark-mode telemetry dashboard replicating the **Industrial Dark Graphite & Threshold Gauge** layout below.

## 3. UI/UX & Dashboard Visual Specification (Dark Telemetry Theme)
Replicate the dark industrial energy telemetry interface from the reference design:
- **Color Palette**:
  - App Background: Deep Charcoal (`#141414` / `#18181B`)
  - Card Surfaces: Dark Slate Graphite (`#222225` / `#262629`) with `1px solid #333338` borders and `8px` border-radius
  - Text Hierarchy: Primary Crisp White (`#F4F4F5`), Muted Label Gray (`#9CA3AF`), Subtle Gridlines (`#2E2E32`)
  - Threshold & Status Colors: Safe/Optimal Green (`#7CB342` / `#22C55E`), Caution Amber (`#FBC02D` / `#F59E0B`), Peak Breach Red (`#E53935` / `#EF4444`), Telemetry Teal-Blue (`#38BDF8` / `#2DD4BF`)
- **Top 3-Card Telemetry Row**:
  1. **Current Demand Card**:
     - Large KPI readout (`5,100 kW` Current) above a horizontal segmented threshold bar (Green `0–5,100 kW`, Yellow `5,100–5,600 kW`, Red `5,600–6,000 kW`) with top/bottom triangle markers comparing **Current kW** vs. **Predicted kW** (`5,296.5 kW`).
  2. **Peak Demand Forecast Card**:
     - Central hero readout (`5,142 kW` Current Peak with timestamp subtitle) and a 5-day mini forecast strip (`Today`, `Wed`, `Thu`, `Fri`, `Sat`) with circular `P` breach/safe status badges (`5,175 kW`, `5,369 kW`, `5,565 kW`, `5,680 kW`, `3,346 kW`).
  3. **% Daily Forecast Consumption Card**:
     - Radial/Donut progress ring displaying current time (`10:00 AM`) in the center, alongside **Current** (`33.1%` / `31,050 kWh`) and **Predicted** (`33.9%` / `31,785.57 kWh`) metrics.
- **Bottom Main Load Curve & Sub-Meter Breakdown Panel**:
  - Timeframe selector buttons (`Today` active, `Yesterday`, `Last 7 Days`, `Custom`, `<`, `>`) and date header.
  - Multi-layer **Area + Dashed Forecast Line Chart** (`0` to `6,000 kW` Y-axis; `12 AM`, `06 AM`, `12 PM`, `06 PM` X-axis):
    - Solid teal-slate filled area for actual elapsed kW demand up to the vertical dotted current-time cursor.
    - Dashed gray/white curve extending across the full 24 hours showing predicted load trajectory.
    - Stacked sub-meter load layers at the bottom (HVAC, Production Line, Lighting, Server/Base Load).
    - Horizontal crimson/red **Peak Demand Threshold Line** (`~5,142 kW`) highlighting peak breach risk windows.
- **Secondary Navigation Tabs**:
  - Top/Side navigation switching between **Live Load & Peak Dashboard**, **Anomaly Detection Log**, **Seasonal & Tariff Patterns**, and **Cost & Facility Comparison**.

## 4. Directory Structure
```text
gridpulse-energy-analytics/
├── MASTER_CONTEXT.md
├── DATABASE_AND_LOGIC.md
├── BI_AND_EXCEL_SPEC.md
├── POWERBI_TABLEAU_SETUP.md
├── README.md
├── requirements.txt
├── data/
│   ├── raw/                  # Generated CSVs (meters, tariffs, readings, weather)
│   ├── bi_exports/           # Denormalized star-schema CSVs for Power BI / Tableau
│   └── gridpulse.db          # Populated SQLite database
├── sql/
│   ├── schema.sql            # Normalized DDL tables, indexes, constraints
│   ├── analytics_views.sql   # Hourly/daily rollups, peak windows, seasonal views
│   └── kpi_queries.sql       # Ready-to-run BI & tariff cost queries
├── python/
│   ├── generate_data.py      # Seeded synthetic smart-meter & weather generator
│   ├── analytics_engine.py   # Anomaly detection (Isolation Forest + Z-score) & forecasting
│   └── export_excel.py       # Generates multi-tab Excel cost & consumption workbook
├── excel/
│   └── GridPulse_Energy_Cost_Analysis.xlsx
├── backend/
│   └── main.py               # FastAPI server exposing telemetry, forecast & anomaly endpoints
└── frontend/                 # React + Vite + Tailwind + Lucide + Recharts dark dashboard