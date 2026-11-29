SELECT
    ident AS airport_code,
    name AS airport_name,
    type AS airport_type,
    iso_country,
    iso_region,
    municipality,
    latitude_deg,
    longitude_deg,
    elevation_ft
FROM read_csv_auto('C:/Users/dell/OneDrive/Desktop/Projet_BI/data/raw/airports.csv', header=true, ignore_errors=true)
WHERE ident IS NOT NULL
