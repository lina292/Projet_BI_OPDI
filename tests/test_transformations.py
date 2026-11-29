"""Tests for schema normalization, transformations, and join integrity."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import duckdb


class TestSchemaNormalization:
    """Verify that normalized files have the expected unified schema."""

    def test_normalized_flight_list_id_is_varchar(self, settings):
        con = duckdb.connect(":memory:")
        fp = str(settings.normalized_dir / "flight_list_202609.parquet").replace("\\", "/")
        schema = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{fp}') LIMIT 0").fetchall()
        id_type = next(row[1] for row in schema if row[0] == "id")
        con.close()
        assert id_type == "VARCHAR", f"Expected VARCHAR, got {id_type}"

    def test_normalized_flight_events_ids_varchar(self, settings):
        con = duckdb.connect(":memory:")
        fp = str(settings.normalized_dir / "flight_events_20260927_20261007.parquet").replace("\\", "/")
        schema = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{fp}') LIMIT 0").fetchall()
        types = {row[0]: row[1] for row in schema}
        con.close()
        assert types["id"] == "VARCHAR"
        assert types["flight_id"] == "VARCHAR"

    def test_normalized_measurements_ids_varchar(self, settings):
        con = duckdb.connect(":memory:")
        fp = str(settings.normalized_dir / "measurements_20260927_20261007.parquet").replace("\\", "/")
        schema = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{fp}') LIMIT 0").fetchall()
        types = {row[0]: row[1] for row in schema}
        con.close()
        assert types["id"] == "VARCHAR"
        assert types["event_id"] == "VARCHAR"


class TestJoinIntegrity:
    """Verify referential integrity between datasets."""

    def test_flight_events_to_flight_list_join(self, settings):
        """flight_events.flight_id → flight_list.id should be 100% on 2026-09."""
        con = duckdb.connect(":memory:")
        fe = str(settings.cleaned_dir / "flight_events_20260927_20261007.parquet").replace("\\", "/")
        fl = str(settings.cleaned_dir / "flight_list_202609.parquet").replace("\\", "/")
        result = con.execute(f"""
            SELECT COUNT(*) AS total, COUNT(fl.id) AS matched
            FROM read_parquet('{fe}') fe
            LEFT JOIN read_parquet('{fl}') fl ON fe.flight_id = fl.id
        """).fetchone()
        con.close()
        total, matched = result
        coverage = matched / total * 100
        assert coverage >= 99.9, f"Expected >=99.9% coverage, got {coverage:.2f}%"

    def test_measurements_to_flight_events_join(self, settings):
        """measurements.event_id → flight_events.id should be 100% on 2026-09."""
        con = duckdb.connect(":memory:")
        ms = str(settings.cleaned_dir / "measurements_20260927_20261007.parquet").replace("\\", "/")
        fe = str(settings.cleaned_dir / "flight_events_20260927_20261007.parquet").replace("\\", "/")
        result = con.execute(f"""
            SELECT COUNT(*) AS total, COUNT(fe.id) AS matched
            FROM read_parquet('{ms}') ms
            LEFT JOIN read_parquet('{fe}') fe ON ms.event_id = fe.id
        """).fetchone()
        con.close()
        total, matched = result
        coverage = matched / total * 100
        assert coverage >= 99.9, f"Expected >=99.9% coverage, got {coverage:.2f}%"


class TestBusinessReadyTable:
    """Verify the final business-ready table correctness."""

    def test_business_ready_exists(self, settings):
        bp = settings.business_ready_dir / "fact_flights_business_ready.parquet"
        assert bp.exists(), f"Business-ready file not found: {bp}"

    def test_business_ready_row_count(self, settings):
        con = duckdb.connect(":memory:")
        bp = str(settings.business_ready_dir / "fact_flights_business_ready.parquet").replace("\\", "/")
        cnt = con.execute(f"SELECT COUNT(*) FROM read_parquet('{bp}')").fetchone()[0]
        con.close()
        assert cnt > 1_000_000, f"Expected > 1M rows, got {cnt:,}"

    def test_no_negative_taxi_out(self, settings):
        con = duckdb.connect(":memory:")
        bp = str(settings.business_ready_dir / "fact_flights_business_ready.parquet").replace("\\", "/")
        neg = con.execute(f"""
            SELECT COUNT(*) FROM read_parquet('{bp}') WHERE taxi_out_min < 0
        """).fetchone()[0]
        con.close()
        assert neg == 0, f"Found {neg} negative taxi_out_min values"

    def test_no_negative_taxi_in(self, settings):
        con = duckdb.connect(":memory:")
        bp = str(settings.business_ready_dir / "fact_flights_business_ready.parquet").replace("\\", "/")
        neg = con.execute(f"""
            SELECT COUNT(*) FROM read_parquet('{bp}') WHERE taxi_in_min < 0
        """).fetchone()[0]
        con.close()
        assert neg == 0, f"Found {neg} negative taxi_in_min values"

    def test_no_negative_airborne(self, settings):
        con = duckdb.connect(":memory:")
        bp = str(settings.business_ready_dir / "fact_flights_business_ready.parquet").replace("\\", "/")
        neg = con.execute(f"""
            SELECT COUNT(*) FROM read_parquet('{bp}')
            WHERE airborne_v1_min < 0 OR airborne_v2_min < 0
        """).fetchone()[0]
        con.close()
        assert neg == 0, f"Found {neg} negative airborne duration values"

    def test_has_departure_arrival_columns(self, settings):
        con = duckdb.connect(":memory:")
        bp = str(settings.business_ready_dir / "fact_flights_business_ready.parquet").replace("\\", "/")
        schema = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{bp}') LIMIT 0").fetchall()
        cols = {row[0] for row in schema}
        con.close()
        expected = {
            "flight_id", "dof", "adep", "ades", "observed_duration_min",
            "taxi_out_min", "taxi_in_min", "airborne_v1_min", "airborne_v2_min",
            "dep_entry_runway_time", "arr_exit_runway_time",
            "departure_osm_airport", "arrival_osm_airport",
            "departure_airport_name", "arrival_airport_name",
            "max_distance_flown_nm",
        }
        missing = expected - cols
        assert not missing, f"Missing columns: {missing}"

    def test_taxi_out_plausible_values(self, settings):
        """Average taxi-out should be between 3 and 30 minutes."""
        con = duckdb.connect(":memory:")
        bp = str(settings.business_ready_dir / "fact_flights_business_ready.parquet").replace("\\", "/")
        avg = con.execute(f"""
            SELECT AVG(taxi_out_min)
            FROM read_parquet('{bp}')
            WHERE taxi_out_min > 0 AND taxi_out_min < 120
        """).fetchone()[0]
        con.close()
        assert 3 <= avg <= 30, f"Average taxi-out {avg:.1f} min is outside plausible range [3,30]"

    def test_taxi_in_plausible_values(self, settings):
        """Average taxi-in should be between 2 and 20 minutes."""
        con = duckdb.connect(":memory:")
        bp = str(settings.business_ready_dir / "fact_flights_business_ready.parquet").replace("\\", "/")
        avg = con.execute(f"""
            SELECT AVG(taxi_in_min)
            FROM read_parquet('{bp}')
            WHERE taxi_in_min > 0 AND taxi_in_min < 60
        """).fetchone()[0]
        con.close()
        assert 2 <= avg <= 20, f"Average taxi-in {avg:.1f} min is outside plausible range [2,20]"
