
import duckdb

file = "data/processed/business_ready/fact_flights_business_ready.parquet"

con = duckdb.connect()

print("=== COLONNES DE LA TABLE METIER ===")

schema = con.execute(
    f"DESCRIBE SELECT * FROM read_parquet('{file}')"
).fetchall()

for column in schema:
    print(f"{column[0]} : {column[1]}")

print("\n=== NOMBRE DE LIGNES ===")

count = con.execute(
    f"SELECT COUNT(*) FROM read_parquet('{file}')"
).fetchone()[0]

print(count)
