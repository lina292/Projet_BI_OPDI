SELECT
    id AS measurement_id,
    event_id,
    measurement_type,
    measurement_value,
    version
FROM read_parquet('C:/Users/dell/OneDrive/Desktop/Projet_BI/data/staging/cleaned/measurements_*.parquet')
