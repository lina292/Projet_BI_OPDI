SELECT
    adep AS departure_airport,
    MAX(departure_country) AS departure_country,
    ades AS arrival_airport,
    MAX(arrival_country) AS arrival_country,
    COUNT(*) AS flight_count,
    ROUND(AVG(observed_duration_min), 1) AS avg_observed_duration_min,
    ROUND(AVG(airborne_v2_min) FILTER (WHERE airborne_v2_min > 0), 1) AS avg_airborne_v2_min,
    ROUND(AVG(max_distance_flown_nm) FILTER (WHERE max_distance_flown_nm > 0), 1) AS avg_distance_nm
FROM {{ ref('mart_flights') }}
WHERE adep IS NOT NULL
  AND ades IS NOT NULL
  AND NOT is_short_fragment
  AND NOT is_long_outlier
GROUP BY adep, ades
