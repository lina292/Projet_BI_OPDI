
-- Dimension Date
CREATE TABLE IF NOT EXISTS dim_date (
    date_key INTEGER PRIMARY KEY,
    full_date DATE,
    day INTEGER,
    month INTEGER,
    year INTEGER,
    quarter INTEGER,
    day_of_week INTEGER
);

-- Dimension Aeroport
CREATE TABLE IF NOT EXISTS dim_airport (
    airport_key INTEGER PRIMARY KEY,
    airport_code VARCHAR,
    airport_name VARCHAR,
    country VARCHAR,
    airport_type VARCHAR,
    latitude DOUBLE,
    longitude DOUBLE
);

-- Dimension Avion
CREATE TABLE IF NOT EXISTS dim_aircraft (
    aircraft_key INTEGER PRIMARY KEY,
    registration VARCHAR,
    typecode VARCHAR
);

-- Dimension Compagnie
CREATE TABLE IF NOT EXISTS dim_operator (
    operator_key INTEGER PRIMARY KEY,
    operator_code VARCHAR
);
