SELECT
    id AS event_id,
    flight_id,
    event_time,
    event_type,
    latitude,
    longitude,
    altitude,
    osm_airport,
    osm_aeroway,
    osm_ref,
    opdi_time_in_use_s,
    version
FROM read_parquet('C:/Users/dell/OneDrive/Desktop/Projet_BI/data/staging/cleaned/flight_events_*.parquet')
