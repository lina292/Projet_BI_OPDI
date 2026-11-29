"""Tests for the DuckDB Data Warehouse (Star Schema) and Power BI exports."""

from pathlib import Path
import duckdb
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_FILE = PROJECT_ROOT / "data" / "warehouse" / "airline_warehouse.duckdb"
POWERBI_DIR = PROJECT_ROOT / "data" / "processed" / "powerbi"


class TestDataWarehouse:
    """Verify Star Schema tables, row counts, and referential integrity."""

    def test_warehouse_db_exists(self):
        assert DB_FILE.exists(), f"DuckDB warehouse not found: {DB_FILE}"

    def test_all_star_schema_tables_populated(self):
        con = duckdb.connect(str(DB_FILE), read_only=True)
        try:
            expected_tables = {
                "dim_date": 28,
                "dim_airport": 100,
                "dim_aircraft": 1000,
                "dim_operator": 50,
                "fact_flights": 1_000_000,
            }
            for table, min_rows in expected_tables.items():
                cnt = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                assert cnt >= min_rows, f"{table} has {cnt} rows, expected >= {min_rows}"
        finally:
            con.close()

    def test_fact_flights_foreign_keys_valid(self):
        con = duckdb.connect(str(DB_FILE), read_only=True)
        try:
            orphan_dates = con.execute("""
                SELECT COUNT(*) FROM fact_flights f
                LEFT JOIN dim_date d ON f.date_key = d.date_key
                WHERE f.date_key IS NOT NULL AND d.date_key IS NULL
            """).fetchone()[0]
            assert orphan_dates == 0

            orphan_dep = con.execute("""
                SELECT COUNT(*) FROM fact_flights f
                LEFT JOIN dim_airport a ON f.departure_airport_key = a.airport_key
                WHERE f.departure_airport_key IS NOT NULL AND a.airport_key IS NULL
            """).fetchone()[0]
            assert orphan_dep == 0

            orphan_arr = con.execute("""
                SELECT COUNT(*) FROM fact_flights f
                LEFT JOIN dim_airport a ON f.arrival_airport_key = a.airport_key
                WHERE f.arrival_airport_key IS NOT NULL AND a.airport_key IS NULL
            """).fetchone()[0]
            assert orphan_arr == 0

            orphan_ac = con.execute("""
                SELECT COUNT(*) FROM fact_flights f
                LEFT JOIN dim_aircraft a ON f.aircraft_key = a.aircraft_key
                WHERE f.aircraft_key IS NOT NULL AND a.aircraft_key IS NULL
            """).fetchone()[0]
            assert orphan_ac == 0

            orphan_op = con.execute("""
                SELECT COUNT(*) FROM fact_flights f
                LEFT JOIN dim_operator o ON f.operator_key = o.operator_key
                WHERE f.operator_key IS NOT NULL AND o.operator_key IS NULL
            """).fetchone()[0]
            assert orphan_op == 0
        finally:
            con.close()

    def test_fact_flights_no_negative_durations(self):
        con = duckdb.connect(str(DB_FILE), read_only=True)
        try:
            neg = con.execute("""
                SELECT COUNT(*) FROM fact_flights
                WHERE observed_duration_min < 0
                   OR taxi_out_min < 0
                   OR taxi_in_min < 0
                   OR airborne_v1_min < 0
                   OR airborne_v2_min < 0
            """).fetchone()[0]
            assert neg == 0, f"Found {neg} rows with negative durations in fact_flights"
        finally:
            con.close()


class TestPowerBIExports:
    """Verify Power BI Parquet exports match warehouse tables."""

    @pytest.mark.parametrize("table", [
        "dim_date", "dim_airport", "dim_aircraft", "dim_operator", "fact_flights"
    ])
    def test_powerbi_parquet_exists_and_non_empty(self, table):
        pq_path = POWERBI_DIR / f"{table}.parquet"
        assert pq_path.exists(), f"Missing Power BI export: {pq_path}"
        con = duckdb.connect(":memory:")
        cnt = con.execute(f"SELECT COUNT(*) FROM read_parquet('{pq_path.as_posix()}')").fetchone()[0]
        con.close()
        assert cnt > 0, f"Power BI export {table}.parquet is empty"
