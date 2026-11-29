
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]

DB_FILE = ROOT / "data/warehouse/airline_warehouse.duckdb"
SOURCE = ROOT / "data/processed/business_ready/fact_flights_business_ready.parquet"

con = duckdb.connect(str(DB_FILE), read_only=True)

source = SOURCE.as_posix()

print("=== ANALYSE DES INFORMATIONS MANQUANTES ===")

queries = {
    "Code depart absent": f"""
        SELECT COUNT(*) FROM read_parquet('{source}')
        WHERE adep IS NULL OR TRIM(adep) = ''
    """,
    "Code arrivee absent": f"""
        SELECT COUNT(*) FROM read_parquet('{source}')
        WHERE ades IS NULL OR TRIM(ades) = ''
    """,
    "Immatriculation avion absente": f"""
        SELECT COUNT(*) FROM read_parquet('{source}')
        WHERE registration IS NULL OR TRIM(registration) = ''
    """,
    "Type avion absent": f"""
        SELECT COUNT(*) FROM read_parquet('{source}')
        WHERE typecode IS NULL OR TRIM(typecode) = ''
    """,
    "Compagnie absente": f"""
        SELECT COUNT(*) FROM read_parquet('{source}')
        WHERE icao_operator IS NULL OR TRIM(icao_operator) = ''
    """
}

for label, query in queries.items():
    count = con.execute(query).fetchone()[0]
    print(f"{label} : {count:,}")

print("\n=== ANALYSE DES CORRESPONDANCES ===")

queries = {
    "Codes depart non trouves": """
        SELECT COUNT(*)
        FROM read_parquet(? ) f
        LEFT JOIN dim_airport d ON f.adep = d.airport_code
        WHERE f.adep IS NOT NULL
          AND TRIM(f.adep) <> ''
          AND d.airport_key IS NULL
    """,
    "Codes arrivee non trouves": """
        SELECT COUNT(*)
        FROM read_parquet(?) f
        LEFT JOIN dim_airport d ON f.ades = d.airport_code
        WHERE f.ades IS NOT NULL
          AND TRIM(f.ades) <> ''
          AND d.airport_key IS NULL
    """,
    "Immatriculations non trouvees": """
        SELECT COUNT(*)
        FROM read_parquet(?) f
        LEFT JOIN dim_aircraft d
          ON f.registration = d.registration
         AND f.typecode = d.typecode
        WHERE f.registration IS NOT NULL
          AND TRIM(f.registration) <> ''
          AND d.aircraft_key IS NULL
    """,
    "Compagnies non trouvees": """
        SELECT COUNT(*)
        FROM read_parquet(?) f
        LEFT JOIN dim_operator d
          ON f.icao_operator = d.operator_code
        WHERE f.icao_operator IS NOT NULL
          AND TRIM(f.icao_operator) <> ''
          AND d.operator_key IS NULL
    """
}

for label, query in queries.items():
    count = con.execute(query, [source]).fetchone()[0]
    print(f"{label} : {count:,}")
print("\n=== EXEMPLES D'AVIONS NON TROUVES ===")

query = f"""
    SELECT
        f.registration,
        f.typecode
    FROM read_parquet('{source}') f
    LEFT JOIN dim_aircraft d
        ON TRIM(f.registration) = TRIM(d.registration)
       AND TRIM(f.typecode) = TRIM(d.typecode)
    WHERE f.registration IS NOT NULL
      AND TRIM(f.registration) <> ''
      AND d.aircraft_key IS NULL
    LIMIT 10
"""

print(con.execute(query).fetchdf().to_string(index=False))
print("\n=== VERIFICATION DES IMMATRICULATIONS DUPLIQUEES ===")

query = """
    SELECT
        registration,
        COUNT(*) AS nb
    FROM dim_aircraft
    WHERE registration IS NOT NULL
    GROUP BY registration
    HAVING COUNT(*) > 1
    ORDER BY nb DESC
    LIMIT 10
"""

print(con.execute(query).fetchdf().to_string(index=False))
print("\n=== IMMATRICULATIONS AVEC TYPE UNIQUE ===")

query = """
    SELECT
        COUNT(*)
    FROM (
        SELECT registration
        FROM dim_aircraft
        WHERE registration IS NOT NULL
        GROUP BY registration
        HAVING COUNT(*) = 1
    )
"""

print("Immatriculations uniques :", con.execute(query).fetchone()[0])

print("\n=== IMMATRICULATIONS AVEC PLUSIEURS TYPES ===")

query = """
    SELECT COUNT(*)
    FROM (
        SELECT registration
        FROM dim_aircraft
        WHERE registration IS NOT NULL
        GROUP BY registration
        HAVING COUNT(*) > 1
    )
"""

print("Immatriculations dupliquees :", con.execute(query).fetchone()[0])
print("\n=== VERIFICATION DES CLES AVION ===")

query = """
    SELECT
        COUNT(*) AS total_vols,
        COUNT(aircraft_key) AS vols_avec_avion,
        COUNT(*) - COUNT(aircraft_key) AS vols_sans_avion
    FROM fact_flights
"""

print(con.execute(query).fetchdf().to_string(index=False))
con.close()
print("\nAnalyse terminee.")
