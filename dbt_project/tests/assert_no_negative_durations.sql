-- Singular test: ensure no negative durations exist in mart_flights
SELECT
    flight_id,
    observed_duration_min,
    taxi_out_min,
    taxi_in_min,
    airborne_v1_min,
    airborne_v2_min
FROM {{ ref('mart_flights') }}
WHERE observed_duration_min < 0
   OR taxi_out_min < 0
   OR taxi_in_min < 0
   OR airborne_v1_min < 0
   OR airborne_v2_min < 0
