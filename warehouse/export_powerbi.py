
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]

DB_FILE = ROOT / "data/warehouse/airline_warehouse.duckdb"
EXPORT_DIR = ROOT / "data/processed/powerbi"

EXPORT_DIR.mkdir(parents=True, exist_ok=True)

if not DB_FILE.exists():
    raise FileNotFoundError(f"Data Warehouse introuvable : {DB_FILE}")

con = duckdb.connect(str(DB_FILE), read_only=True)

tables = [
    "dim_date",
    "dim_airport",
    "dim_aircraft",
    "dim_operator",
    "fact_flights"
]

try:
    print("=== EXPORT DES DONNEES POUR POWER BI ===")

    for table in tables:
        output_file = (EXPORT_DIR / f"{table}.parquet").as_posix()

        con.execute(f"""
            COPY (SELECT * FROM {table})
            TO '{output_file}'
            (FORMAT PARQUET)
        """)

        count = con.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

        print(f"{table} : {count:,} lignes exportees")

    print("\nExportation terminee avec succes !")
    print(f"Dossier : {EXPORT_DIR}")

finally:
    con.close()
