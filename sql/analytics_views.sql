-- ============================================================================
-- GridPulse: Analytical Views for Telemetry, Peak Windows, Seasons & Tariffs
-- ============================================================================

DROP VIEW IF EXISTS v_tariff_cost_breakdown;
DROP VIEW IF EXISTS v_seasonal_load_profile;
DROP VIEW IF EXISTS v_facility_daily_peaks;
DROP VIEW IF EXISTS v_facility_hourly_load;
DROP VIEW IF EXISTS v_readings_enriched;

-- 1. Enriched Readings with Facility, Subsystem, Season, and Tariff Rate
CREATE VIEW v_readings_enriched AS
SELECT
    r.reading_id,
    f.facility_id,
    f.facility_name,
    f.region,
    f.floor_area_sqft,
    f.contracted_peak_limit_kw,
    f.target_threshold_kw,
    m.meter_id,
    m.meter_code,
    m.subsystem,
    m.rated_capacity_kw,
    r.timestamp,
    r.reading_date,
    CAST(strftime('%Y', r.reading_date) AS INTEGER) AS reading_year,
    CAST(strftime('%m', r.reading_date) AS INTEGER) AS reading_month,
    strftime('%Y-%m', r.reading_date) AS year_month,
    CAST(strftime('%w', r.reading_date) AS INTEGER) AS day_of_week_num,
    CASE
        WHEN CAST(strftime('%w', r.reading_date) AS INTEGER) IN (0, 6) THEN 'Weekend'
        ELSE 'Weekday'
    END AS day_type,
    r.hour_of_day,
    CASE
        WHEN CAST(strftime('%m', r.reading_date) AS INTEGER) IN (6, 7, 8, 9) THEN 'Summer'
        WHEN CAST(strftime('%m', r.reading_date) AS INTEGER) IN (12, 1, 2) THEN 'Winter'
        ELSE 'Shoulder'
    END AS season,
    t.period_type,
    t.energy_rate_per_kwh,
    t.demand_charge_per_kw,
    r.kw_demand,
    r.kwh_consumed,
    ROUND(r.kwh_consumed * t.energy_rate_per_kwh, 4) AS energy_cost,
    r.power_factor,
    r.outdoor_temp_c
FROM meter_readings r
JOIN meters m ON r.meter_id = m.meter_id
JOIN facilities f ON m.facility_id = f.facility_id
JOIN tariff_schedules t
    ON t.season = (
        CASE
            WHEN CAST(strftime('%m', r.reading_date) AS INTEGER) IN (6, 7, 8, 9) THEN 'Summer'
            WHEN CAST(strftime('%m', r.reading_date) AS INTEGER) IN (12, 1, 2) THEN 'Winter'
            ELSE 'Shoulder'
        END
    )
    AND r.hour_of_day >= t.start_hour
    AND r.hour_of_day < t.end_hour;

-- 2. Facility-Level Hourly Rollup (with Subsystem Pivots & Peak Flag)
CREATE VIEW v_facility_hourly_load AS
SELECT
    facility_id,
    facility_name,
    timestamp,
    reading_date,
    year_month,
    season,
    day_type,
    hour_of_day,
    period_type,
    ROUND(SUM(kw_demand), 2) AS total_kw,
    ROUND(SUM(kwh_consumed), 2) AS total_kwh,
    ROUND(SUM(CASE WHEN subsystem = 'HVAC' THEN kw_demand ELSE 0 END), 2) AS hvac_kw,
    ROUND(SUM(CASE WHEN subsystem = 'Industrial Machinery' THEN kw_demand ELSE 0 END), 2) AS machinery_kw,
    ROUND(SUM(CASE WHEN subsystem = 'Lighting & Office' THEN kw_demand ELSE 0 END), 2) AS lighting_kw,
    ROUND(SUM(CASE WHEN subsystem = 'Data Center / Base' THEN kw_demand ELSE 0 END), 2) AS datacenter_kw,
    ROUND(SUM(CASE WHEN subsystem = 'EV Chargers' THEN kw_demand ELSE 0 END), 2) AS ev_kw,
    ROUND(AVG(outdoor_temp_c), 2) AS avg_temp_c,
    ROUND(AVG(power_factor), 3) AS avg_power_factor,
    ROUND(SUM(energy_cost), 2) AS hourly_energy_cost,
    MAX(target_threshold_kw) AS target_threshold_kw,
    MAX(contracted_peak_limit_kw) AS contracted_peak_limit_kw,
    CASE
        WHEN SUM(kw_demand) > MAX(target_threshold_kw) THEN 1
        ELSE 0
    END AS is_threshold_breach
FROM v_readings_enriched
GROUP BY
    facility_id,
    facility_name,
    timestamp,
    reading_date,
    year_month,
    season,
    day_type,
    hour_of_day,
    period_type;

-- 3. Facility Daily Peak Demand & Load Factor Rollup
CREATE VIEW v_facility_daily_peaks AS
SELECT
    facility_id,
    facility_name,
    reading_date,
    year_month,
    season,
    day_type,
    ROUND(SUM(total_kwh), 2) AS daily_kwh,
    ROUND(AVG(total_kw), 2) AS avg_daily_kw,
    ROUND(MAX(total_kw), 2) AS peak_kw,
    ROUND(MIN(total_kw), 2) AS min_base_kw,
    MAX(target_threshold_kw) AS target_threshold_kw,
    MAX(contracted_peak_limit_kw) AS contracted_peak_limit_kw,
    ROUND(MAX(0.0, MAX(total_kw) - MAX(target_threshold_kw)), 2) AS excess_over_threshold_kw,
    ROUND(
        CASE WHEN MAX(total_kw) > 0 THEN (AVG(total_kw) / MAX(total_kw)) * 100.0 ELSE 0 END,
        2
    ) AS load_factor_pct,
    SUM(is_threshold_breach) AS breach_hours_count,
    ROUND(SUM(hourly_energy_cost), 2) AS daily_energy_cost
FROM v_facility_hourly_load
GROUP BY
    facility_id,
    facility_name,
    reading_date,
    year_month,
    season,
    day_type;

-- 4. Seasonal & Diurnal Load Profile (Average kW by Season, Day Type, Hour)
CREATE VIEW v_seasonal_load_profile AS
SELECT
    facility_id,
    facility_name,
    season,
    day_type,
    hour_of_day,
    period_type,
    ROUND(AVG(total_kw), 2) AS avg_kw,
    ROUND(MAX(total_kw), 2) AS max_kw,
    ROUND(MIN(total_kw), 2) AS min_kw,
    ROUND(AVG(hvac_kw), 2) AS avg_hvac_kw,
    ROUND(AVG(machinery_kw), 2) AS avg_machinery_kw,
    ROUND(AVG(lighting_kw), 2) AS avg_lighting_kw,
    ROUND(AVG(datacenter_kw), 2) AS avg_datacenter_kw,
    ROUND(AVG(ev_kw), 2) AS avg_ev_kw,
    ROUND(AVG(avg_temp_c), 2) AS avg_outdoor_temp_c
FROM v_facility_hourly_load
GROUP BY
    facility_id,
    facility_name,
    season,
    day_type,
    hour_of_day,
    period_type;

-- 5. Monthly Tariff & Demand Charge Breakdown View
CREATE VIEW v_tariff_cost_breakdown AS
WITH monthly_peaks AS (
    SELECT
        facility_id,
        year_month,
        season,
        MAX(total_kw) AS monthly_peak_kw
    FROM v_facility_hourly_load
    GROUP BY facility_id, year_month, season
),
season_demand_rates AS (
    SELECT
        season,
        MAX(demand_charge_per_kw) AS demand_charge_per_kw
    FROM tariff_schedules
    GROUP BY season
)
SELECT
    e.facility_id,
    e.facility_name,
    e.floor_area_sqft,
    e.year_month,
    e.reading_year,
    e.reading_month,
    e.season,
    e.period_type,
    ROUND(SUM(e.kwh_consumed), 2) AS period_kwh,
    ROUND(SUM(e.energy_cost), 2) AS energy_cost,
    ROUND(mp.monthly_peak_kw, 2) AS monthly_peak_kw,
    sdr.demand_charge_per_kw,
    CASE
        WHEN e.period_type = 'On-Peak' THEN ROUND(mp.monthly_peak_kw * sdr.demand_charge_per_kw, 2)
        ELSE 0.00
    END AS allocated_demand_charge
FROM v_readings_enriched e
JOIN monthly_peaks mp
    ON e.facility_id = mp.facility_id
    AND e.year_month = mp.year_month
JOIN season_demand_rates sdr
    ON e.season = sdr.season
GROUP BY
    e.facility_id,
    e.facility_name,
    e.floor_area_sqft,
    e.year_month,
    e.reading_year,
    e.reading_month,
    e.season,
    e.period_type,
    mp.monthly_peak_kw,
    sdr.demand_charge_per_kw;
