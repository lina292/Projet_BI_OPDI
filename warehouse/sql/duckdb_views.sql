-- ============================================================================
-- Analytical Views for DuckDB Data Warehouse (airline_warehouse.duckdb)
-- ============================================================================

-- 1. Daily Airport Performance View (Departures + Arrivals)
CREATE OR REPLACE VIEW v_airport_daily_perf AS
WITH dep AS (
    SELECT
        f.date_key,
        f.departure_airport_key AS airport_key,
        COUNT(*) AS departures_count,
        AVG(f.taxi_out_min) FILTER (WHERE f.taxi_out_min > 0 AND f.taxi_out_min < 120) AS avg_taxi_out_min,
        AVG(f.runway_time_in_use_s) FILTER (WHERE f.runway_time_in_use_s > 0 AND f.runway_time_in_use_s < 600) AS avg_runway_occupancy_s
    FROM fact_flights f
    WHERE f.departure_airport_key IS NOT NULL
      AND NOT f.is_short_fragment
      AND NOT f.is_long_outlier
    GROUP BY f.date_key, f.departure_airport_key
),
arr AS (
    SELECT
        f.date_key,
        f.arrival_airport_key AS airport_key,
        COUNT(*) AS arrivals_count,
        AVG(f.taxi_in_min) FILTER (WHERE f.taxi_in_min > 0 AND f.taxi_in_min < 60) AS avg_taxi_in_min
    FROM fact_flights f
    WHERE f.arrival_airport_key IS NOT NULL
      AND NOT f.is_short_fragment
      AND NOT f.is_long_outlier
    GROUP BY f.date_key, f.arrival_airport_key
)
SELECT
    d.full_date,
    a.airport_code,
    a.airport_name,
    a.country,
    COALESCE(dep.departures_count, 0) AS departures_count,
    COALESCE(arr.arrivals_count, 0) AS arrivals_count,
    COALESCE(dep.departures_count, 0) + COALESCE(arr.arrivals_count, 0) AS total_movements,
    ROUND(dep.avg_taxi_out_min, 2) AS avg_taxi_out_min,
    ROUND(arr.avg_taxi_in_min, 2) AS avg_taxi_in_min,
    ROUND(dep.avg_runway_occupancy_s, 2) AS avg_runway_occupancy_s
FROM dim_airport a
CROSS JOIN dim_date d
LEFT JOIN dep ON dep.airport_key = a.airport_key AND dep.date_key = d.date_key
LEFT JOIN arr ON arr.airport_key = a.airport_key AND arr.date_key = d.date_key
WHERE COALESCE(dep.departures_count, 0) + COALESCE(arr.arrivals_count, 0) > 0;

-- 2. Top Routes Summary View
CREATE OR REPLACE VIEW v_route_summary AS
SELECT
    dep.airport_code AS departure_airport,
    dep.country AS departure_country,
    arr.airport_code AS arrival_airport,
    arr.country AS arrival_country,
    COUNT(*) AS flight_count,
    ROUND(AVG(f.observed_duration_min), 1) AS avg_observed_duration_min,
    ROUND(AVG(f.airborne_v2_min) FILTER (WHERE f.airborne_v2_min > 0), 1) AS avg_airborne_v2_min,
    ROUND(AVG(f.max_distance_flown_nm) FILTER (WHERE f.max_distance_flown_nm > 0), 1) AS avg_distance_nm
FROM fact_flights f
INNER JOIN dim_airport dep ON f.departure_airport_key = dep.airport_key
INNER JOIN dim_airport arr ON f.arrival_airport_key = arr.airport_key
WHERE NOT f.is_short_fragment AND NOT f.is_long_outlier
GROUP BY dep.airport_code, dep.country, arr.airport_code, arr.country;

-- 3. Operator Summary View
CREATE OR REPLACE VIEW v_operator_summary AS
SELECT
    o.operator_code,
    COUNT(*) AS flight_count,
    COUNT(*) FILTER (WHERE NOT f.is_short_fragment AND NOT f.is_long_outlier) AS valid_flight_count,
    ROUND(AVG(f.observed_duration_min) FILTER (WHERE NOT f.is_short_fragment AND NOT f.is_long_outlier), 1) AS avg_duration_min,
    ROUND(AVG(f.taxi_out_min) FILTER (WHERE f.taxi_out_min > 0 AND f.taxi_out_min < 120), 1) AS avg_taxi_out_min,
    ROUND(AVG(f.taxi_in_min) FILTER (WHERE f.taxi_in_min > 0 AND f.taxi_in_min < 60), 1) AS avg_taxi_in_min
FROM fact_flights f
INNER JOIN dim_operator o ON f.operator_key = o.operator_key
GROUP BY o.operator_code;
