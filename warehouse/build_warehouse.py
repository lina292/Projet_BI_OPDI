
from pathlib import Path
import duckdb

# Chemins du projet
ROOT = Path(__file__).resolve().parents[1]

SOURCE = ROOT / "data/processed/business_ready/fact_flights_business_ready.parquet"
SQL_FILE = ROOT / "warehouse/sql/create_dimensions.sql"
DB_DIR = ROOT / "data/warehouse"
DB_FILE = DB_DIR / "airline_warehouse.duckdb"

DB_DIR.mkdir(parents=True, exist_ok=True)

if not SOURCE.exists():
    raise FileNotFoundError(f"Fichier source introuvable : {SOURCE}")

if not SQL_FILE.exists():
    raise FileNotFoundError(f"Fichier SQL introuvable : {SQL_FILE}")

source_path = SOURCE.as_posix()

con = duckdb.connect(str(DB_FILE))

try:
    print("1. Préparation du Data Warehouse...")

    # Suppression des anciennes tables pour permettre
    # une reconstruction propre en cas de nouvelle exécution
    con.execute("DROP TABLE IF EXISTS fact_flights")
    con.execute("DROP TABLE IF EXISTS dim_date")
    con.execute("DROP TABLE IF EXISTS dim_airport")
    con.execute("DROP TABLE IF EXISTS dim_aircraft")
    con.execute("DROP TABLE IF EXISTS dim_operator")

    # Création des dimensions
    con.execute(SQL_FILE.read_text(encoding="utf-8"))

    print("2. Remplissage de la dimension Date...")

    con.execute(f"""
        INSERT INTO dim_date
        SELECT
            CAST(strftime(CAST(d AS DATE), '%Y%m%d') AS INTEGER),
            CAST(d AS DATE),
            DAY(CAST(d AS DATE)),
            MONTH(CAST(d AS DATE)),
            YEAR(CAST(d AS DATE)),
            QUARTER(CAST(d AS DATE)),
            DAYOFWEEK(CAST(d AS DATE))
        FROM generate_series(
            (SELECT MIN(dof) FROM read_parquet('{source_path}')),
            (SELECT MAX(dof) FROM read_parquet('{source_path}')),
            INTERVAL 1 DAY
        ) AS dates(d)
    """)

    print("3. Remplissage de la dimension Aéroport...")

    con.execute(f"""
        INSERT INTO dim_airport
        SELECT
            CAST(ROW_NUMBER() OVER (ORDER BY airport_code) AS INTEGER),
            airport_code,
            airport_name,
            country,
            airport_type,
            latitude,
            longitude
        FROM (
            SELECT *
            FROM (
                SELECT
                    adep AS airport_code,
                    departure_airport_name AS airport_name,
                    departure_country AS country,
                    departure_airport_type AS airport_type,
                    departure_lat AS latitude,
                    departure_lon AS longitude
                FROM read_parquet('{source_path}')
                WHERE adep IS NOT NULL AND adep <> ''

                UNION ALL

                SELECT
                    ades AS airport_code,
                    arrival_airport_name AS airport_name,
                    arrival_country AS country,
                    arrival_airport_type AS airport_type,
                    arrival_lat AS latitude,
                    arrival_lon AS longitude
                FROM read_parquet('{source_path}')
                WHERE ades IS NOT NULL AND ades <> ''
            )
            QUALIFY ROW_NUMBER() OVER (
                PARTITION BY airport_code
                ORDER BY airport_name NULLS LAST
            ) = 1
        )
    """)

    print("4. Remplissage de la dimension Avion...")

    con.execute(f"""
        INSERT INTO dim_aircraft
        SELECT
            CAST(ROW_NUMBER() OVER (
                ORDER BY registration, typecode
            ) AS INTEGER),
            registration,
            typecode
        FROM (
            SELECT DISTINCT registration, typecode
            FROM read_parquet('{source_path}')
            WHERE registration IS NOT NULL AND registration <> ''
        )
    """)

    print("5. Remplissage de la dimension Compagnie...")

    con.execute(f"""
        INSERT INTO dim_operator
        SELECT
            CAST(ROW_NUMBER() OVER (
                ORDER BY icao_operator
            ) AS INTEGER),
            icao_operator
        FROM (
            SELECT DISTINCT icao_operator
            FROM read_parquet('{source_path}')
            WHERE icao_operator IS NOT NULL
              AND icao_operator <> ''
        )
    """)

    print("6. Création de la table des faits...")

    con.execute(f"""
        CREATE TABLE fact_flights AS
        SELECT
            ROW_NUMBER() OVER (
                ORDER BY f.flight_id
            ) AS flight_key,

            d.date_key,
            dep.airport_key AS departure_airport_key,
            arr.airport_key AS arrival_airport_key,
            ac.aircraft_key,
            op.operator_key,

            f.flight_id,
            f.callsign,
            f.observed_duration_min,
            f.taxi_out_min,
            f.taxi_in_min,
            f.airborne_v1_min,
            f.airborne_v2_min,
            f.max_distance_flown_nm,
            f.max_time_passed_s,

            f.takeoff_time,
            f.landing_time,
            f.runway_time_in_use_s,
            f.takeoff_count,
            f.landing_count,
            f.total_events,

            f.is_short_fragment,
            f.is_long_outlier

        FROM read_parquet('{source_path}') f

        LEFT JOIN dim_date d
            ON f.dof = d.full_date

        LEFT JOIN dim_airport dep
            ON f.adep = dep.airport_code

        LEFT JOIN dim_airport arr
            ON f.ades = arr.airport_code

        LEFT JOIN dim_aircraft ac
    ON f.registration = ac.registration
   AND (
        f.typecode = ac.typecode
        OR (
            (f.typecode IS NULL OR TRIM(f.typecode) = '')
            AND ac.registration IN (
                SELECT registration
                FROM dim_aircraft
                WHERE registration IS NOT NULL
                GROUP BY registration
                HAVING COUNT(*) = 1
            )
        )
   )

        LEFT JOIN dim_operator op
            ON f.icao_operator = op.operator_code
    """)

    views_file = ROOT / "warehouse/sql/duckdb_views.sql"
    if views_file.exists():
        print("7. Création des vues analytiques...")
        con.execute(views_file.read_text(encoding="utf-8"))

    print("\n=== RESULTAT DU DATA WAREHOUSE ===")

    tables = [
        "dim_date",
        "dim_airport",
        "dim_aircraft",
        "dim_operator",
        "fact_flights"
    ]

    for table in tables:
        count = con.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

        print(f"{table} : {count:,} lignes")

    print("\nData Warehouse créé avec succès !")
    print(f"Fichier : {DB_FILE}")

finally:
    con.close()
