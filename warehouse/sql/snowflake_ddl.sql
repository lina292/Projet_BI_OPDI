-- ============================================================================
-- Target Snowflake Data Warehouse DDL — OPDI Aviation BI Platform
-- Schemas: RAW, CLEANED, BUSINESS_READY (Star Schema)
-- Matches the local DuckDB Star Schema in warehouse/sql/create_dimensions.sql
-- and warehouse/build_warehouse.py.
-- ============================================================================

CREATE DATABASE IF NOT EXISTS OPDI_DWH;
USE DATABASE OPDI_DWH;

CREATE SCHEMA IF NOT EXISTS RAW;
CREATE SCHEMA IF NOT EXISTS CLEANED;
CREATE SCHEMA IF NOT EXISTS BUSINESS_READY;

USE SCHEMA BUSINESS_READY;

-- ----------------------------------------------------------------------------
-- Dimensions
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS DIM_DATE (
    date_key        INTEGER         PRIMARY KEY,
    full_date       DATE            NOT NULL,
    day             INTEGER         NOT NULL,
    month           INTEGER         NOT NULL,
    year            INTEGER         NOT NULL,
    quarter         INTEGER         NOT NULL,
    day_of_week     INTEGER         NOT NULL
);

CREATE TABLE IF NOT EXISTS DIM_AIRPORT (
    airport_key     INTEGER         PRIMARY KEY,
    airport_code    VARCHAR(16)     NOT NULL,
    airport_name    VARCHAR(255),
    country         VARCHAR(16),
    airport_type    VARCHAR(64),
    latitude        DOUBLE,
    longitude       DOUBLE
);

CREATE TABLE IF NOT EXISTS DIM_AIRCRAFT (
    aircraft_key    INTEGER         PRIMARY KEY,
    registration    VARCHAR(32),
    typecode        VARCHAR(32)
);

CREATE TABLE IF NOT EXISTS DIM_OPERATOR (
    operator_key    INTEGER         PRIMARY KEY,
    operator_code   VARCHAR(32)     NOT NULL
);

-- ----------------------------------------------------------------------------
-- Fact Table: FACT_FLIGHTS (1 row = 1 observed flight)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS FACT_FLIGHTS (
    flight_key              BIGINT          PRIMARY KEY,
    date_key                INTEGER         REFERENCES DIM_DATE(date_key),
    departure_airport_key   INTEGER         REFERENCES DIM_AIRPORT(airport_key),
    arrival_airport_key     INTEGER         REFERENCES DIM_AIRPORT(airport_key),
    aircraft_key            INTEGER         REFERENCES DIM_AIRCRAFT(aircraft_key),
    operator_key            INTEGER         REFERENCES DIM_OPERATOR(operator_key),

    flight_id               VARCHAR(64)     NOT NULL,
    callsign                VARCHAR(32),
    observed_duration_min   DOUBLE,
    taxi_out_min            DOUBLE,
    taxi_in_min             DOUBLE,
    airborne_v1_min         DOUBLE,
    airborne_v2_min         DOUBLE,
    max_distance_flown_nm   DOUBLE,
    max_time_passed_s       DOUBLE,

    takeoff_time            TIMESTAMP_NTZ,
    landing_time            TIMESTAMP_NTZ,
    runway_time_in_use_s    DOUBLE,
    takeoff_count           BIGINT,
    landing_count           BIGINT,
    total_events            BIGINT,

    is_short_fragment       BOOLEAN         NOT NULL,
    is_long_outlier         BOOLEAN         NOT NULL
)
CLUSTER BY (date_key, departure_airport_key);
