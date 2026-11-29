WITH events AS (
    SELECT * FROM {{ ref('stg_flight_events') }}
)
SELECT
    flight_id,

    -- Departure surface events (MIN timestamps)
    MIN(event_time) FILTER (WHERE event_type = 'exit-parking_position')  AS dep_exit_parking_time,
    MIN(event_time) FILTER (WHERE event_type = 'entry-runway')           AS dep_entry_runway_time,
    MIN(event_time) FILTER (WHERE event_type = 'exit-runway')            AS dep_exit_runway_time,

    -- Arrival surface events (MAX timestamps)
    MAX(event_time) FILTER (WHERE event_type = 'entry-runway')           AS arr_entry_runway_time,
    MAX(event_time) FILTER (WHERE event_type = 'exit-runway')            AS arr_exit_runway_time,
    MAX(event_time) FILTER (WHERE event_type = 'entry-parking_position') AS arr_entry_parking_time,

    -- OpenAP takeoff / landing
    MIN(event_time) FILTER (WHERE event_type = 'take-off')               AS takeoff_time,
    MAX(event_time) FILTER (WHERE event_type = 'landing')                AS landing_time,

    -- FL50 crossings & cruise
    MIN(event_time) FILTER (WHERE event_type = 'first-xing-fl50')        AS first_xing_fl50_time,
    MAX(event_time) FILTER (WHERE event_type = 'last-xing-fl50')         AS last_xing_fl50_time,
    MIN(event_time) FILTER (WHERE event_type = 'top-of-climb')           AS top_of_climb_time,
    MIN(event_time) FILTER (WHERE event_type = 'top-of-descent')         AS top_of_descent_time,
    COUNT(*) FILTER (WHERE event_type = 'level-start')                   AS level_segment_count,

    -- Runway occupancy & OSM airport reference
    MAX(opdi_time_in_use_s) FILTER (WHERE event_type = 'entry-runway')   AS runway_time_in_use_s,
    FIRST(osm_airport ORDER BY event_time ASC)
        FILTER (WHERE event_type = 'entry-runway')                       AS departure_osm_airport,
    LAST(osm_airport ORDER BY event_time ASC)
        FILTER (WHERE event_type = 'entry-runway')                       AS arrival_osm_airport,

    COUNT(*)                                                             AS total_events
FROM events
GROUP BY flight_id
