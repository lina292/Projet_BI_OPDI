"""Tests for data quality checks and cleaning rules."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import duckdb


class TestQualityReports:
    """Verify that quality reports exist and contain expected metrics."""

    def test_quality_reports_exist(self, settings):
        qr_dir = settings.quality_reports_dir
        reports = list(qr_dir.glob("quality_*.json"))
        assert len(reports) >= 3, f"Expected at least 3 quality reports, got {len(reports)}"

    def test_flight_list_quality_report(self, settings):
        import json
        report_path = settings.quality_reports_dir / "quality_flight_list_flight_list_202609.json"
        assert report_path.exists(), f"Report not found: {report_path}"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        assert report["total_rows"] > 0
        metric_names = {m["metric_name"] for m in report["metrics"]}
        assert "null_rate_adep" in metric_names
        assert "short_fragments_lt_5min" in metric_names


class TestCleanedData:
    """Verify cleaned data integrity."""

    def test_cleaned_flight_list_no_null_timestamps(self, settings):
        con = duckdb.connect(":memory:")
        fp = str(settings.cleaned_dir / "flight_list_202609.parquet").replace("\\", "/")
        result = con.execute(f"""
            SELECT COUNT(*) FROM read_parquet('{fp}')
            WHERE first_seen IS NULL OR last_seen IS NULL
        """).fetchone()[0]
        con.close()
        assert result == 0, "Cleaned flight_list should have no NULL timestamps"

    def test_cleaned_flight_list_has_duration_flags(self, settings):
        con = duckdb.connect(":memory:")
        fp = str(settings.cleaned_dir / "flight_list_202609.parquet").replace("\\", "/")
        schema = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{fp}') LIMIT 0").fetchall()
        col_names = {row[0] for row in schema}
        con.close()
        assert "observed_duration_min" in col_names
        assert "is_short_fragment" in col_names
        assert "is_long_outlier" in col_names

    def test_cleaned_flight_events_has_json_fields(self, settings):
        con = duckdb.connect(":memory:")
        fp = str(settings.cleaned_dir / "flight_events_20260927_20261007.parquet").replace("\\", "/")
        schema = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{fp}') LIMIT 0").fetchall()
        col_names = {row[0] for row in schema}
        con.close()
        assert "osm_airport" in col_names
        assert "osm_aeroway" in col_names
        assert "osm_ref" in col_names
        assert "opdi_time_in_use_s" in col_names

    def test_cleaned_measurements_no_null_values(self, settings):
        con = duckdb.connect(":memory:")
        fp = str(settings.cleaned_dir / "measurements_20260927_20261007.parquet").replace("\\", "/")
        result = con.execute(f"""
            SELECT COUNT(*) FROM read_parquet('{fp}')
            WHERE measurement_type IS NULL OR measurement_value IS NULL
        """).fetchone()[0]
        con.close()
        assert result == 0, "Cleaned measurements should have no NULL type/value"
