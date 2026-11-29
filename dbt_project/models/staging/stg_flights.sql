SELECT
    id AS flight_id,
    dof,
    callsign,
    adep,
    ades,
    flt_id,
    registration,
    typecode,
    icao_operator,
    first_seen,
    last_seen,
    observed_duration_min,
    is_short_fragment,
    is_long_outlier,
    version
FROM read_parquet('C:/Users/dell/OneDrive/Desktop/Projet_BI/data/staging/cleaned/flight_list_*.parquet')
