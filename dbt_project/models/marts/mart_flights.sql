WITH fl AS (
    SELECT * FROM {{ ref('stg_flights') }}
),
ea AS (
    SELECT * FROM {{ ref('int_flight_milestones') }}
),
mp AS (
    SELECT * FROM {{ ref('int_flight_measurements') }}
),
airports AS (
    SELECT * FROM {{ ref('stg_airports') }}
)
SELECT
    fl.flight_id,
    fl.dof,
    fl.callsign,
    fl.adep,
    fl.ades,
    fl.registration,
    fl.typecode,
    fl.icao_operator,
    fl.first_seen,
    fl.last_seen,
    fl.observed_duration_min,
    fl.is_short_fragment,
    fl.is_long_outlier,

    {{ safe_duration_min('ea.dep_exit_parking_time', 'ea.dep_entry_runway_time') }} AS taxi_out_min,
    {{ safe_duration_min('ea.arr_exit_runway_time', 'ea.arr_entry_parking_time') }} AS taxi_in_min,
    {{ safe_duration_min('ea.takeoff_time', 'ea.landing_time') }}                   AS airborne_v1_min,
    {{ safe_duration_min('ea.first_xing_fl50_time', 'ea.last_xing_fl50_time') }}    AS airborne_v2_min,

    ea.runway_time_in_use_s,
    ea.level_segment_count,
    ea.total_events,

    mp.max_distance_flown_nm,
    mp.max_time_passed_s,

    dep.airport_name AS departure_airport_name,
    dep.iso_country  AS departure_country,
    arr.airport_name AS arrival_airport_name,
    arr.iso_country  AS arrival_country
FROM fl
LEFT JOIN ea ON fl.flight_id = ea.flight_id
LEFT JOIN mp ON fl.flight_id = mp.flight_id
LEFT JOIN airports dep ON fl.adep = dep.airport_code
LEFT JOIN airports arr ON fl.ades = arr.airport_code
