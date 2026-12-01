"""
GridPulse Excel Cost & Consumption Analysis Generator
Produces a formatted, formula-driven multi-tab Excel workbook at
excel/GridPulse_Energy_Cost_Analysis.xlsx with native Excel charts
and conditional formatting.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import openpyxl
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
BI_DIR = DATA_DIR / "bi_exports"
EXCEL_DIR = PROJECT_ROOT / "excel"
DB_PATH = DATA_DIR / "gridpulse.db"
OUT_XLSX = EXCEL_DIR / "GridPulse_Energy_Cost_Analysis.xlsx"

# Styling palette
DARK_SLATE_FILL = PatternFill("solid", fgColor="1E293B")
SUBHEADER_FILL = PatternFill("solid", fgColor="334155")
ZEBRA_FILL = PatternFill("solid", fgColor="F8FAFC")
KPI_BG_FILL = PatternFill("solid", fgColor="F1F5F9")
TOTAL_FILL = PatternFill("solid", fgColor="E2E8F0")

RED_ALERT_FILL = PatternFill("solid", fgColor="FEE2E2")
RED_ALERT_FONT = Font(name="Calibri", size=10, bold=True, color="B91C1C")
AMBER_ALERT_FILL = PatternFill("solid", fgColor="FEF3C7")
AMBER_ALERT_FONT = Font(name="Calibri", size=10, bold=True, color="B45309")

HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Calibri", size=15, bold=True, color="0F172A")
SUBTITLE_FONT = Font(name="Calibri", size=10, italic=True, color="475569")
BODY_FONT = Font(name="Calibri", size=10, color="1E293B")
BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="0F172A")
KPI_VAL_FONT = Font(name="Calibri", size=13, bold=True, color="0F172A")

THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)

FMT_CURRENCY = "$#,##0.00"
FMT_KW = '#,##0.0 "kW"'
FMT_KWH = "#,##0.0"
FMT_INT = "#,##0"
FMT_PCT = "0.0%"


def style_header_row(ws, row_idx: int, col_count: int) -> None:
    ws.row_dimensions[row_idx].height = 24
    for col in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=col)
        cell.fill = DARK_SLATE_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER


def auto_fit_columns(ws, min_width: int = 12, max_width: int = 34) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col:
            if cell.row <= 2:
                continue
            val = str(cell.value or "")
            if val.startswith("="):
                val = "123,456.78"
            max_len = max(max_len, len(val))
        ws.column_dimensions[col_letter].width = max(min_width, min(max_len + 4, max_width))


def build_workbook() -> None:
    EXCEL_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    try:
        # Query data for Tabs 1-4
        monthly_df = pd.read_sql(
            """
            SELECT
                t.year_month,
                t.reading_year,
                t.reading_month,
                t.facility_id,
                t.facility_name,
                t.floor_area_sqft,
                t.season,
                ROUND(SUM(t.period_kwh), 2) AS total_kwh,
                ROUND(SUM(t.energy_cost), 2) AS base_energy_cost,
                ROUND(SUM(t.allocated_demand_charge), 2) AS demand_charge,
                ROUND(MAX(t.monthly_peak_kw), 2) AS peak_kw
            FROM v_tariff_cost_breakdown t
            GROUP BY t.year_month, t.reading_year, t.reading_month, t.facility_id, t.facility_name, t.floor_area_sqft, t.season
            ORDER BY t.facility_id, t.year_month
            """,
            conn,
        )

        # Monthly load factor from daily peaks
        lf_df = pd.read_sql(
            """
            SELECT
                facility_id,
                year_month,
                ROUND(AVG(load_factor_pct) / 100.0, 4) AS avg_load_factor
            FROM v_facility_daily_peaks
            GROUP BY facility_id, year_month
            """,
            conn,
        )
        monthly_df = monthly_df.merge(lf_df, on=["facility_id", "year_month"], how="left")

        # Prior-year kWh lookup
        prior_map = monthly_df.set_index(["facility_id", "reading_year", "reading_month"])[
            "total_kwh"
        ].to_dict()
        monthly_df["prior_year_kwh"] = [
            prior_map.get((int(r.facility_id), int(r.reading_year) - 1, int(r.reading_month)), 0.0)
            for r in monthly_df.itertuples()
        ]

        # Season x Period summary
        season_period_df = pd.read_sql(
            """
            SELECT
                season,
                period_type,
                ROUND(SUM(period_kwh), 2) AS total_kwh,
                ROUND(SUM(energy_cost), 2) AS base_energy_cost,
                ROUND(SUM(allocated_demand_charge), 2) AS demand_charge
            FROM v_tariff_cost_breakdown
            GROUP BY season, period_type
            ORDER BY
                CASE season WHEN 'Summer' THEN 1 WHEN 'Shoulder' THEN 2 ELSE 3 END,
                CASE period_type WHEN 'On-Peak' THEN 1 WHEN 'Mid-Peak' THEN 2 ELSE 3 END
            """,
            conn,
        )

        # Top 50 Peak Demand Events
        peaks_df = pd.read_sql(
            """
            SELECT
                h.reading_date,
                h.timestamp,
                h.facility_name,
                h.total_kw AS actual_peak_kw,
                h.target_threshold_kw,
                s.demand_charge_per_kw,
                CASE
                    WHEN h.machinery_kw >= h.hvac_kw AND h.machinery_kw >= h.datacenter_kw THEN 'Industrial Machinery'
                    WHEN h.hvac_kw >= h.machinery_kw AND h.hvac_kw >= h.datacenter_kw THEN 'HVAC'
                    ELSE 'Data Center / Base'
                END AS primary_subsystem
            FROM v_facility_hourly_load h
            JOIN (
                SELECT season, MAX(demand_charge_per_kw) AS demand_charge_per_kw
                FROM tariff_schedules
                GROUP BY season
            ) s ON h.season = s.season
            ORDER BY h.total_kw DESC
            LIMIT 50
            """,
            conn,
        )

        # Anomaly Audit Log (all detected anomalies ordered by cost & recency)
        anom_df = pd.read_sql(
            """
            SELECT
                a.timestamp,
                f.facility_name,
                COALESCE(m.meter_code, 'FACILITY') AS meter_code,
                COALESCE(m.subsystem, 'Facility Aggregate') AS subsystem,
                ROUND(a.predicted_kw, 2) AS expected_kw,
                ROUND(a.actual_kw, 2) AS actual_kw,
                a.anomaly_type,
                ROUND(a.estimated_excess_cost, 2) AS estimated_waste
            FROM anomaly_and_forecast_logs a
            JOIN facilities f ON a.facility_id = f.facility_id
            LEFT JOIN meters m ON a.meter_id = m.meter_id
            WHERE a.is_anomaly = 1
            ORDER BY a.timestamp DESC
            """,
            conn,
        )
    finally:
        conn.close()

    wb = openpyxl.Workbook()
    # Remove default sheet
    wb.remove(wb.active)

    ws_exec = wb.create_sheet("Executive_Cost_Summary")
    ws_mon = wb.create_sheet("Facility_Monthly_Comparison")
    ws_peak = wb.create_sheet("Peak_Demand_Events")
    ws_anom = wb.create_sheet("Anomaly_Audit_Log")

    # ========================================================================
    # TAB 2: Facility_Monthly_Comparison
    # ========================================================================
    ws_mon["A1"] = "GridPulse — Facility Monthly Consumption & Cost Comparison"
    ws_mon["A1"].font = TITLE_FONT
    ws_mon["A2"] = "Monthly kWh, YoY Variance %, Energy Use Intensity (kWh/sqft), and Utility Cost Breakdown (2024–2026)"
    ws_mon["A2"].font = SUBTITLE_FONT

    mon_headers = [
        "Year-Month",
        "Facility",
        "Season",
        "Floor Area (sqft)",
        "Total kWh",
        "Prior Year kWh",
        "YoY Variance %",
        "Base Energy Cost ($)",
        "Demand Charge ($)",
        "Total Bill ($)",
        "Peak Demand (kW)",
        "Load Factor %",
        "EUI (kWh/sqft)",
    ]
    mon_header_row = 4
    for c_idx, h in enumerate(mon_headers, 1):
        ws_mon.cell(row=mon_header_row, column=c_idx, value=h)
    style_header_row(ws_mon, mon_header_row, len(mon_headers))
    ws_mon.freeze_panes = "A5"

    mon_start = 5
    for idx, row in enumerate(monthly_df.itertuples(), start=mon_start):
        ws_mon.cell(row=idx, column=1, value=row.year_month)
        ws_mon.cell(row=idx, column=2, value=row.facility_name)
        ws_mon.cell(row=idx, column=3, value=row.season)
        ws_mon.cell(row=idx, column=4, value=int(row.floor_area_sqft)).number_format = FMT_INT
        ws_mon.cell(row=idx, column=5, value=float(row.total_kwh)).number_format = FMT_KWH
        ws_mon.cell(row=idx, column=6, value=float(row.prior_year_kwh)).number_format = FMT_KWH
        # YoY Variance % formula
        c_yoy = ws_mon.cell(row=idx, column=7, value=f'=IF(F{idx}>0,(E{idx}-F{idx})/F{idx},"")')
        c_yoy.number_format = FMT_PCT
        ws_mon.cell(row=idx, column=8, value=float(row.base_energy_cost)).number_format = FMT_CURRENCY
        ws_mon.cell(row=idx, column=9, value=float(row.demand_charge)).number_format = FMT_CURRENCY
        # Total Bill formula
        c_bill = ws_mon.cell(row=idx, column=10, value=f"=H{idx}+I{idx}")
        c_bill.number_format = FMT_CURRENCY
        ws_mon.cell(row=idx, column=11, value=float(row.peak_kw)).number_format = FMT_KW
        ws_mon.cell(row=idx, column=12, value=float(row.avg_load_factor)).number_format = FMT_PCT
        # EUI formula
        c_eui = ws_mon.cell(row=idx, column=13, value=f"=E{idx}/D{idx}")
        c_eui.number_format = "0.00"

        for c in range(1, len(mon_headers) + 1):
            cell = ws_mon.cell(row=idx, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if idx % 2 == 1:
                cell.fill = ZEBRA_FILL

    mon_end = mon_start + len(monthly_df) - 1
    mon_tot = mon_end + 1
    ws_mon.cell(row=mon_tot, column=1, value="TOTAL / AVG").font = BOLD_FONT
    ws_mon.cell(row=mon_tot, column=5, value=f"=SUM(E{mon_start}:E{mon_end})").number_format = FMT_KWH
    ws_mon.cell(row=mon_tot, column=8, value=f"=SUM(H{mon_start}:H{mon_end})").number_format = FMT_CURRENCY
    ws_mon.cell(row=mon_tot, column=9, value=f"=SUM(I{mon_start}:I{mon_end})").number_format = FMT_CURRENCY
    ws_mon.cell(row=mon_tot, column=10, value=f"=SUM(J{mon_start}:J{mon_end})").number_format = FMT_CURRENCY
    ws_mon.cell(row=mon_tot, column=11, value=f"=MAX(K{mon_start}:K{mon_end})").number_format = FMT_KW
    ws_mon.cell(row=mon_tot, column=12, value=f"=AVERAGE(L{mon_start}:L{mon_end})").number_format = FMT_PCT
    for c in range(1, len(mon_headers) + 1):
        cell = ws_mon.cell(row=mon_tot, column=c)
        cell.fill = TOTAL_FILL
        cell.font = BOLD_FONT
        cell.border = THIN_BORDER

    # Conditional formatting highlighting peak consumption & peak kW months
    ws_mon.conditional_formatting.add(
        f"K{mon_start}:K{mon_end}",
        ColorScaleRule(
            start_type="min", start_color="DCFCE7",
            mid_type="percentile", mid_value=50, mid_color="FEF9C3",
            end_type="max", end_color="FCA5A5",
        ),
    )

    # ========================================================================
    # TAB 3: Peak_Demand_Events
    # ========================================================================
    ws_peak["A1"] = "GridPulse — Top 50 Peak Demand Intervals"
    ws_peak["A1"].font = TITLE_FONT
    ws_peak["A2"] = "Highest Hourly Facility Demand Peaks vs. Target Thresholds and Estimated Demand Charge Penalties"
    ws_peak["A2"].font = SUBTITLE_FONT

    peak_headers = [
        "Date",
        "Timestamp",
        "Facility",
        "Actual Peak kW",
        "Threshold kW",
        "Excess kW",
        "Demand Rate ($/kW)",
        "Demand Penalty ($)",
        "Primary Driving Subsystem",
    ]
    for c_idx, h in enumerate(peak_headers, 1):
        ws_peak.cell(row=4, column=c_idx, value=h)
    style_header_row(ws_peak, 4, len(peak_headers))
    ws_peak.freeze_panes = "A5"

    pk_start = 5
    for idx, row in enumerate(peaks_df.itertuples(), start=pk_start):
        ws_peak.cell(row=idx, column=1, value=row.reading_date)
        ws_peak.cell(row=idx, column=2, value=row.timestamp)
        ws_peak.cell(row=idx, column=3, value=row.facility_name)
        ws_peak.cell(row=idx, column=4, value=float(row.actual_peak_kw)).number_format = FMT_KW
        ws_peak.cell(row=idx, column=5, value=float(row.target_threshold_kw)).number_format = FMT_KW
        ws_peak.cell(row=idx, column=6, value=f"=MAX(0,D{idx}-E{idx})").number_format = FMT_KW
        ws_peak.cell(row=idx, column=7, value=float(row.demand_charge_per_kw)).number_format = FMT_CURRENCY
        ws_peak.cell(row=idx, column=8, value=f"=F{idx}*G{idx}").number_format = FMT_CURRENCY
        ws_peak.cell(row=idx, column=9, value=row.primary_subsystem)

        for c in range(1, len(peak_headers) + 1):
            cell = ws_peak.cell(row=idx, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if idx % 2 == 1:
                cell.fill = ZEBRA_FILL

    pk_end = pk_start + len(peaks_df) - 1
    ws_peak.conditional_formatting.add(
        f"F{pk_start}:F{pk_end}",
        CellIsRule(operator="greaterThan", formula=["0"], fill=RED_ALERT_FILL, font=RED_ALERT_FONT),
    )

    # Embedded BarChart on Peak_Demand_Events (Top 15 events)
    pk_chart = BarChart()
    pk_chart.type = "col"
    pk_chart.style = 10
    pk_chart.title = "Top 15 Peak Demand Events vs. Target Threshold (kW)"
    pk_chart.y_axis.title = "Demand (kW)"
    pk_chart.x_axis.title = "Event Timestamp"
    pk_chart.height = 12
    pk_chart.width = 22
    data_ref = Reference(ws_peak, min_col=4, max_col=5, min_row=4, max_row=19)
    cats_ref = Reference(ws_peak, min_col=2, min_row=5, max_row=19)
    pk_chart.add_data(data_ref, titles_from_data=True)
    pk_chart.set_categories(cats_ref)
    ws_peak.add_chart(pk_chart, "K4")

    # ========================================================================
    # TAB 4: Anomaly_Audit_Log
    # ========================================================================
    ws_anom["A1"] = "GridPulse — Hybrid Anomaly Detection Audit Log"
    ws_anom["A1"].font = TITLE_FONT
    ws_anom["A2"] = "Events Flagged by Isolation Forest + Seasonal Modified Z-Score (MAD) with Estimated Energy Waste"
    ws_anom["A2"].font = SUBTITLE_FONT

    anom_headers = [
        "Timestamp",
        "Facility",
        "Meter",
        "Subsystem",
        "Expected kW",
        "Actual kW",
        "Deviation %",
        "Anomaly Type",
        "Estimated Waste ($)",
    ]
    for c_idx, h in enumerate(anom_headers, 1):
        ws_anom.cell(row=4, column=c_idx, value=h)
    style_header_row(ws_anom, 4, len(anom_headers))
    ws_anom.freeze_panes = "A5"

    an_start = 5
    for idx, row in enumerate(anom_df.itertuples(), start=an_start):
        ws_anom.cell(row=idx, column=1, value=row.timestamp)
        ws_anom.cell(row=idx, column=2, value=row.facility_name)
        ws_anom.cell(row=idx, column=3, value=row.meter_code)
        ws_anom.cell(row=idx, column=4, value=row.subsystem)
        ws_anom.cell(row=idx, column=5, value=float(row.expected_kw)).number_format = FMT_KW
        ws_anom.cell(row=idx, column=6, value=float(row.actual_kw)).number_format = FMT_KW
        ws_anom.cell(row=idx, column=7, value=f"=IF(E{idx}>0,(F{idx}-E{idx})/E{idx},0)").number_format = FMT_PCT
        ws_anom.cell(row=idx, column=8, value=row.anomaly_type)
        ws_anom.cell(row=idx, column=9, value=float(row.estimated_waste)).number_format = FMT_CURRENCY

        for c in range(1, len(anom_headers) + 1):
            cell = ws_anom.cell(row=idx, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if idx % 2 == 1:
                cell.fill = ZEBRA_FILL

    an_end = an_start + len(anom_df) - 1
    ws_anom.conditional_formatting.add(
        f"H{an_start}:H{an_end}",
        CellIsRule(operator="equal", formula=['"Peak Surge"'], fill=RED_ALERT_FILL, font=RED_ALERT_FONT),
    )
    ws_anom.conditional_formatting.add(
        f"H{an_start}:H{an_end}",
        CellIsRule(operator="equal", formula=['"Off-Hours Phantom Load"'], fill=AMBER_ALERT_FILL, font=AMBER_ALERT_FONT),
    )
    ws_anom.conditional_formatting.add(
        f"H{an_start}:H{an_end}",
        CellIsRule(operator="equal", formula=['"Seasonal Drift"'], fill=AMBER_ALERT_FILL, font=AMBER_ALERT_FONT),
    )

    # ========================================================================
    # TAB 1: Executive_Cost_Summary (Formulas referencing Tabs 2-4 + Chart)
    # ========================================================================
    ws_exec["A1"] = "GridPulse — Executive Energy Cost & Peak Demand Summary"
    ws_exec["A1"].font = TITLE_FONT
    ws_exec["A2"] = "Portfolio-Wide KPI Summary (Formula-Driven from Facility Monthly, Peak Events & Anomaly Audit Tabs)"
    ws_exec["A2"].font = SUBTITLE_FONT

    kpi_headers = ["Executive KPI Metric", "Portfolio Value", "Formula Basis / Source"]
    for c_idx, h in enumerate(kpi_headers, 1):
        ws_exec.cell(row=4, column=c_idx, value=h)
    style_header_row(ws_exec, 4, 3)

    kpis = [
        ("Total Energy Consumed (kWh)", f"=SUM(Facility_Monthly_Comparison!E{mon_start}:E{mon_end})", FMT_KWH, "SUM across all facilities & months"),
        ("Portfolio Peak Demand (kW)", f"=MAX(Peak_Demand_Events!D{pk_start}:D{pk_end})", FMT_KW, "MAX hourly peak across all intervals"),
        ("Base Energy Cost ($)", f"=SUM(Facility_Monthly_Comparison!H{mon_start}:H{mon_end})", FMT_CURRENCY, "SUM of TOU kWh * tariff rate"),
        ("Peak Demand Charges ($)", f"=SUM(Facility_Monthly_Comparison!I{mon_start}:I{mon_end})", FMT_CURRENCY, "SUM of monthly peak kW * season demand rate"),
        ("Total Utility Bill ($)", "=B7+B8", FMT_CURRENCY, "Base Energy Cost + Peak Demand Charges"),
        ("Anomaly Energy Waste Cost ($)", f"=SUM(Anomaly_Audit_Log!I{an_start}:I{an_end})", FMT_CURRENCY, "SUM of Isolation Forest + MAD flagged waste"),
        ("Detected Anomaly Events (#)", f'=COUNTIF(Anomaly_Audit_Log!H{an_start}:H{an_end},"<>Normal")', FMT_INT, "COUNTIF across Anomaly Audit Log"),
        ("Average Portfolio Load Factor (%)", f"=AVERAGE(Facility_Monthly_Comparison!L{mon_start}:L{mon_end})", FMT_PCT, "AVERAGE monthly Load Factor (Avg kW / Peak kW)"),
    ]
    for offset, (label, formula, num_fmt, note) in enumerate(kpis):
        r = 5 + offset
        c1 = ws_exec.cell(row=r, column=1, value=label)
        c2 = ws_exec.cell(row=r, column=2, value=formula)
        c3 = ws_exec.cell(row=r, column=3, value=note)
        c1.font = BOLD_FONT
        c1.fill = KPI_BG_FILL
        c2.font = KPI_VAL_FONT
        c2.number_format = num_fmt
        c2.alignment = Alignment(horizontal="right")
        c3.font = SUBTITLE_FONT
        for c in (c1, c2, c3):
            c.border = THIN_BORDER

    # Season x Tariff Period Comparison Table
    sp_title_row = 15
    ws_exec.cell(row=sp_title_row, column=1, value="Season-over-Season & Tariff Period Cost Comparison").font = BOLD_FONT

    sp_headers = [
        "Season - Period",
        "Season",
        "Tariff Period",
        "Total kWh",
        "Base Energy Cost ($)",
        "Demand Charge ($)",
        "Total Cost ($)",
        "Share of Cost %",
    ]
    sp_hdr_row = 16
    for c_idx, h in enumerate(sp_headers, 1):
        ws_exec.cell(row=sp_hdr_row, column=c_idx, value=h)
    style_header_row(ws_exec, sp_hdr_row, len(sp_headers))

    sp_start = 17
    sp_end = sp_start + len(season_period_df) - 1
    sp_tot_row = sp_end + 1
    for idx, row in enumerate(season_period_df.itertuples(), start=sp_start):
        ws_exec.cell(row=idx, column=1, value=f"{row.season} {row.period_type}")
        ws_exec.cell(row=idx, column=2, value=row.season)
        ws_exec.cell(row=idx, column=3, value=row.period_type)
        ws_exec.cell(row=idx, column=4, value=float(row.total_kwh)).number_format = FMT_KWH
        ws_exec.cell(row=idx, column=5, value=float(row.base_energy_cost)).number_format = FMT_CURRENCY
        ws_exec.cell(row=idx, column=6, value=float(row.demand_charge)).number_format = FMT_CURRENCY
        ws_exec.cell(row=idx, column=7, value=f"=E{idx}+F{idx}").number_format = FMT_CURRENCY
        ws_exec.cell(row=idx, column=8, value=f"=G{idx}/$G${sp_tot_row}").number_format = FMT_PCT
        for c in range(1, len(sp_headers) + 1):
            cell = ws_exec.cell(row=idx, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if idx % 2 == 1:
                cell.fill = ZEBRA_FILL

    ws_exec.cell(row=sp_tot_row, column=1, value="TOTAL").font = BOLD_FONT
    ws_exec.cell(row=sp_tot_row, column=4, value=f"=SUM(D{sp_start}:D{sp_end})").number_format = FMT_KWH
    ws_exec.cell(row=sp_tot_row, column=5, value=f"=SUM(E{sp_start}:E{sp_end})").number_format = FMT_CURRENCY
    ws_exec.cell(row=sp_tot_row, column=6, value=f"=SUM(F{sp_start}:F{sp_end})").number_format = FMT_CURRENCY
    ws_exec.cell(row=sp_tot_row, column=7, value=f"=SUM(G{sp_start}:G{sp_end})").number_format = FMT_CURRENCY
    ws_exec.cell(row=sp_tot_row, column=8, value=f"=SUM(H{sp_start}:H{sp_end})").number_format = FMT_PCT
    for c in range(1, len(sp_headers) + 1):
        cell = ws_exec.cell(row=sp_tot_row, column=c)
        cell.fill = TOTAL_FILL
        cell.font = BOLD_FONT
        cell.border = THIN_BORDER

    # Embedded Clustered Column Chart: Base Energy Cost vs Demand Charge by Season x Period
    exec_chart = BarChart()
    exec_chart.type = "col"
    exec_chart.grouping = "clustered"
    exec_chart.style = 10
    exec_chart.title = "Energy Cost vs. Peak Demand Charges by Season & Tariff Period"
    exec_chart.y_axis.title = "Cost (USD)"
    exec_chart.x_axis.title = "Season & Tariff Period"
    exec_chart.height = 13
    exec_chart.width = 22
    exec_data = Reference(ws_exec, min_col=5, max_col=6, min_row=sp_hdr_row, max_row=sp_end)
    exec_cats = Reference(ws_exec, min_col=1, min_row=sp_start, max_row=sp_end)
    exec_chart.add_data(exec_data, titles_from_data=True)
    exec_chart.set_categories(exec_cats)
    ws_exec.add_chart(exec_chart, "E3")

    # Auto-fit all worksheets
    for ws in (ws_exec, ws_mon, ws_peak, ws_anom):
        ws.views.sheetView[0].showGridLines = True
        auto_fit_columns(ws)

    # Give chart anchor columns comfortable width on Executive summary
    ws_exec.column_dimensions["A"].width = 34
    ws_exec.column_dimensions["B"].width = 20
    ws_exec.column_dimensions["C"].width = 44

    wb.save(OUT_XLSX)
    print(f"Generated Excel workbook: {OUT_XLSX}")
    print(f"  - Executive_Cost_Summary: 8 live formula KPIs + {len(season_period_df)} SeasonxPeriod rows + Clustered Column Chart")
    print(f"  - Facility_Monthly_Comparison: {len(monthly_df)} monthly rows")
    print(f"  - Peak_Demand_Events: {len(peaks_df)} top peak intervals + Bar Chart")
    print(f"  - Anomaly_Audit_Log: {len(anom_df)} anomaly records")


if __name__ == "__main__":
    build_workbook()
