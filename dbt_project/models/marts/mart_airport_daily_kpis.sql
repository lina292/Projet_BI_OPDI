WITH flights AS (
    SELECT *
    FROM {{ ref('mart_flights') }}
    WHERE NOT is_short_fragment AND NOT is_long_outlier
),
dep AS (
    SELECT
        dof,
        adep AS airport_code,
        MAX(departure_airport_name) AS airport_name,
        MAX(departure_country) AS iso_country,
        COUNT(*) AS departures_count,
        ROUND(AVG(taxi_out_min) FILTER (WHERE taxi_out_min > 0 AND taxi_out_min < 120), 2) AS avg_taxi_out_min,
        ROUND(AVG(runway_time_in_use_s) FILTER (WHERE runway_time_in_use_s > 0 AND runway_time_in_use_s < 600), 2) AS avg_runway_occupancy_s
    FROM flights
    WHERE adep IS NOT NULL
    GROUP BY dof, adep
),
arr AS (
    SELECT
        dof,
        ades AS airport_code,
        MAX(arrival_airport_name) AS airport_name,
        MAX(arrival_country) AS iso_country,
        COUNT(*) AS arrivals_count,
        ROUND(AVG(taxi_in_min) FILTER (WHERE taxi_in_min > 0 AND taxi_in_min < 60), 2) AS avg_taxi_in_min
    FROM flights
    WHERE ades IS NOT NULL
    GROUP BY dof, ades
)
SELECT
    COALESCE(dep.dof, arr.dof) AS dof,
    COALESCE(dep.airport_code, arr.airport_code) AS airport_code,
    COALESCE(dep.airport_name, arr.airport_name) AS airport_name,
    COALESCE(dep.iso_country, arr.iso_country) AS iso_country,
    COALESCE(dep.departures_count, 0) AS departures_count,
    COALESCE(arr.arrivals_count, 0) AS arrivals_count,
    COALESCE(dep.departures_count, 0) + COALESCE(arr.arrivals_count, 0) AS total_movements,
    dep.avg_taxi_out_min,
    arr.avg_taxi_in_min,
    dep.avg_runway_occupancy_s
FROM dep
FULL OUTER JOIN arr
    ON dep.dof = arr.dof
   AND dep.airport_code = arr.airport_code
