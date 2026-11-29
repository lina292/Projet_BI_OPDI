WITH ms AS (
    SELECT * FROM {{ ref('stg_measurements') }}
),
ev AS (
    SELECT DISTINCT event_id, flight_id FROM {{ ref('stg_flight_events') }}
)
SELECT
    ev.flight_id,
    MAX(ms.measurement_value) FILTER (
        WHERE ms.measurement_type = 'Distance flown (NM)'
    ) AS max_distance_flown_nm,
    MAX(ms.measurement_value) FILTER (
        WHERE ms.measurement_type = 'Time Passed (s)'
    ) AS max_time_passed_s
FROM ms
INNER JOIN ev ON ms.event_id = ev.event_id
GROUP BY ev.flight_id
