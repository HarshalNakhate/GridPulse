-- ============================================================================
-- GridPulse: Executive BI & Operational KPI Queries
-- ============================================================================

-- Query 1: Executive Facility KPI Summary (Total kWh, Peak kW, Load Factor, Cost)
SELECT
    f.facility_name,
    f.region,
    f.floor_area_sqft,
    ROUND(SUM(d.daily_kwh), 2) AS total_kwh_consumed,
    ROUND(SUM(d.daily_kwh) / f.floor_area_sqft, 2) AS energy_use_intensity_kwh_sqft,
    ROUND(MAX(d.peak_kw), 2) AS max_peak_kw,
    ROUND(AVG(d.avg_daily_kw), 2) AS avg_demand_kw,
    ROUND(AVG(d.load_factor_pct), 2) AS avg_load_factor_pct,
    SUM(d.breach_hours_count) AS total_threshold_breach_hours,
    ROUND(SUM(d.daily_energy_cost), 2) AS total_energy_cost_usd
FROM v_facility_daily_peaks d
JOIN facilities f ON d.facility_id = f.facility_id
GROUP BY f.facility_id, f.facility_name, f.region, f.floor_area_sqft
ORDER BY total_kwh_consumed DESC;

-- Query 2: Peak Demand Windows (Top 25 Highest Facility Demand Hours)
SELECT
    h.timestamp,
    h.facility_name,
    h.season,
    h.period_type,
    h.total_kw AS actual_peak_kw,
    h.target_threshold_kw,
    ROUND(MAX(0.0, h.total_kw - h.target_threshold_kw), 2) AS excess_kw,
    h.hvac_kw,
    h.machinery_kw,
    h.lighting_kw,
    h.datacenter_kw,
    h.ev_kw,
    h.avg_temp_c
FROM v_facility_hourly_load h
ORDER BY h.total_kw DESC
LIMIT 25;

-- Query 3: Season x Tariff Period Consumption & Cost Breakdown
SELECT
    season,
    period_type,
    ROUND(SUM(period_kwh), 2) AS total_kwh,
    ROUND(SUM(energy_cost), 2) AS total_energy_cost_usd,
    ROUND(SUM(allocated_demand_charge), 2) AS total_demand_charge_usd,
    ROUND(SUM(energy_cost) + SUM(allocated_demand_charge), 2) AS total_bill_usd
FROM v_tariff_cost_breakdown
GROUP BY season, period_type
ORDER BY
    CASE season WHEN 'Summer' THEN 1 WHEN 'Shoulder' THEN 2 ELSE 3 END,
    CASE period_type WHEN 'On-Peak' THEN 1 WHEN 'Mid-Peak' THEN 2 ELSE 3 END;

-- Query 4: Year-over-Year Monthly Consumption & Cost Comparison
WITH monthly_facility AS (
    SELECT
        facility_name,
        reading_year,
        reading_month,
        year_month,
        ROUND(SUM(period_kwh), 2) AS monthly_kwh,
        ROUND(SUM(energy_cost) + SUM(allocated_demand_charge), 2) AS monthly_total_cost,
        MAX(monthly_peak_kw) AS peak_kw
    FROM v_tariff_cost_breakdown
    GROUP BY facility_name, reading_year, reading_month, year_month
)
SELECT
    curr.facility_name,
    curr.year_month,
    curr.monthly_kwh AS current_kwh,
    prev.monthly_kwh AS prior_year_kwh,
    ROUND(
        CASE
            WHEN prev.monthly_kwh > 0 THEN ((curr.monthly_kwh - prev.monthly_kwh) / prev.monthly_kwh) * 100.0
            ELSE NULL
        END,
        2
    ) AS yoy_kwh_change_pct,
    curr.peak_kw AS current_peak_kw,
    curr.monthly_total_cost AS current_cost_usd
FROM monthly_facility curr
LEFT JOIN monthly_facility prev
    ON curr.facility_name = prev.facility_name
    AND curr.reading_month = prev.reading_month
    AND curr.reading_year = prev.reading_year + 1
ORDER BY curr.facility_name, curr.year_month;

-- Query 5: Anomaly Impact Summary by Type & Subsystem
SELECT
    f.facility_name,
    COALESCE(m.subsystem, 'Facility Aggregate') AS subsystem,
    a.anomaly_type,
    COUNT(*) AS anomaly_count,
    ROUND(AVG(a.residual_kw), 2) AS avg_deviation_kw,
    ROUND(MAX(ABS(a.residual_kw)), 2) AS max_abs_deviation_kw,
    ROUND(SUM(a.estimated_excess_cost), 2) AS total_excess_waste_usd
FROM anomaly_and_forecast_logs a
JOIN facilities f ON a.facility_id = f.facility_id
LEFT JOIN meters m ON a.meter_id = m.meter_id
WHERE a.is_anomaly = 1
GROUP BY f.facility_name, COALESCE(m.subsystem, 'Facility Aggregate'), a.anomaly_type
ORDER BY total_excess_waste_usd DESC;

-- Query 6: Subsystem Share of Total Load & Peak Coincidence
SELECT
    f.facility_name,
    m.subsystem,
    ROUND(SUM(r.kwh_consumed), 2) AS total_kwh,
    ROUND(AVG(r.kw_demand), 2) AS avg_kw,
    ROUND(MAX(r.kw_demand), 2) AS max_kw,
    ROUND(
        SUM(r.kwh_consumed) * 100.0 / SUM(SUM(r.kwh_consumed)) OVER (PARTITION BY f.facility_id),
        2
    ) AS share_of_facility_kwh_pct
FROM meter_readings r
JOIN meters m ON r.meter_id = m.meter_id
JOIN facilities f ON m.facility_id = f.facility_id
GROUP BY f.facility_id, f.facility_name, m.subsystem
ORDER BY f.facility_name, total_kwh DESC;
