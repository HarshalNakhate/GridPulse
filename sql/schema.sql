-- ============================================================================
-- GridPulse: Smart Electricity Consumption, Peak Demand & Anomaly Analytics
-- Normalized SQL Schema (SQLite / PostgreSQL compatible DDL)
-- ============================================================================

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS anomaly_and_forecast_logs;
DROP TABLE IF EXISTS meter_readings;
DROP TABLE IF EXISTS tariff_schedules;
DROP TABLE IF EXISTS meters;
DROP TABLE IF EXISTS facilities;

-- 1. Facilities Table
CREATE TABLE facilities (
    facility_id INTEGER PRIMARY KEY AUTOINCREMENT,
    facility_name TEXT NOT NULL UNIQUE,
    region TEXT NOT NULL,
    floor_area_sqft INTEGER NOT NULL CHECK (floor_area_sqft > 0),
    contracted_peak_limit_kw REAL NOT NULL CHECK (contracted_peak_limit_kw > 0),
    target_threshold_kw REAL NOT NULL CHECK (target_threshold_kw > 0)
);

-- 2. Sub-Meters Table
CREATE TABLE meters (
    meter_id INTEGER PRIMARY KEY AUTOINCREMENT,
    facility_id INTEGER NOT NULL,
    meter_code TEXT NOT NULL UNIQUE,
    subsystem TEXT NOT NULL CHECK (
        subsystem IN (
            'HVAC',
            'Industrial Machinery',
            'Lighting & Office',
            'Data Center / Base',
            'EV Chargers'
        )
    ),
    rated_capacity_kw REAL NOT NULL CHECK (rated_capacity_kw > 0),
    FOREIGN KEY (facility_id) REFERENCES facilities(facility_id) ON DELETE CASCADE
);

-- 3. Utility Tariff Schedules (Season x Time-of-Use Period)
CREATE TABLE tariff_schedules (
    tariff_id INTEGER PRIMARY KEY AUTOINCREMENT,
    season TEXT NOT NULL CHECK (season IN ('Summer', 'Winter', 'Shoulder')),
    period_type TEXT NOT NULL CHECK (period_type IN ('On-Peak', 'Mid-Peak', 'Off-Peak')),
    start_hour INTEGER NOT NULL CHECK (start_hour >= 0 AND start_hour < 24),
    end_hour INTEGER NOT NULL CHECK (end_hour > start_hour AND end_hour <= 24),
    energy_rate_per_kwh DECIMAL(10, 4) NOT NULL CHECK (energy_rate_per_kwh >= 0),
    demand_charge_per_kw DECIMAL(10, 2) NOT NULL CHECK (demand_charge_per_kw >= 0)
);

-- 4. Smart-Meter Interval Readings (Hourly / 15-min Telemetry)
CREATE TABLE meter_readings (
    reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
    meter_id INTEGER NOT NULL,
    timestamp DATETIME NOT NULL,
    reading_date DATE NOT NULL,
    hour_of_day INTEGER NOT NULL CHECK (hour_of_day >= 0 AND hour_of_day <= 23),
    kw_demand REAL NOT NULL CHECK (kw_demand >= 0),
    kwh_consumed REAL NOT NULL CHECK (kwh_consumed >= 0),
    power_factor REAL NOT NULL CHECK (power_factor >= 0.0 AND power_factor <= 1.0),
    outdoor_temp_c REAL NOT NULL,
    FOREIGN KEY (meter_id) REFERENCES meters(meter_id) ON DELETE CASCADE
);

-- 5. Anomaly Detection & Forecast Logs
CREATE TABLE anomaly_and_forecast_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    facility_id INTEGER NOT NULL,
    meter_id INTEGER NULL,
    timestamp DATETIME NOT NULL,
    actual_kw REAL NOT NULL,
    predicted_kw REAL NOT NULL,
    residual_kw REAL NOT NULL,
    anomaly_score REAL NOT NULL,
    is_anomaly BOOLEAN NOT NULL DEFAULT 0,
    anomaly_type TEXT NOT NULL DEFAULT 'Normal' CHECK (
        anomaly_type IN (
            'Normal',
            'Peak Surge',
            'Off-Hours Phantom Load',
            'Seasonal Drift',
            'Sensor Drop'
        )
    ),
    estimated_excess_cost DECIMAL(12, 2) NOT NULL DEFAULT 0.00,
    FOREIGN KEY (facility_id) REFERENCES facilities(facility_id) ON DELETE CASCADE,
    FOREIGN KEY (meter_id) REFERENCES meters(meter_id) ON DELETE SET NULL
);

-- Performance Indexes for Time-Series & BI Queries
CREATE INDEX idx_meters_facility ON meters(facility_id);
CREATE INDEX idx_readings_meter_ts ON meter_readings(meter_id, timestamp);
CREATE INDEX idx_readings_timestamp ON meter_readings(timestamp);
CREATE INDEX idx_readings_date_hour ON meter_readings(reading_date, hour_of_day);
CREATE INDEX idx_tariff_season_hour ON tariff_schedules(season, start_hour, end_hour);
CREATE INDEX idx_anomaly_facility_ts ON anomaly_and_forecast_logs(facility_id, timestamp);
CREATE INDEX idx_anomaly_flag ON anomaly_and_forecast_logs(is_anomaly, anomaly_type);
