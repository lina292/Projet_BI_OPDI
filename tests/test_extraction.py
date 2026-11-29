"""Tests for the ingestion module: URL generation, manifest, download skip logic."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ingestion.download import (
    generate_flight_list_urls,
    generate_event_urls,
    generate_measurement_urls,
    get_reference_urls,
    get_sample_targets,
)


class TestURLGeneration:
    """Test URL generation for OPDI datasets."""

    def test_flight_list_single_month(self):
        targets = generate_flight_list_urls("202609", "202609")
        assert len(targets) == 1
        t = targets[0]
        assert t.dataset == "flight_list"
        assert t.filename == "flight_list_202609.parquet"
        assert "flight_list/flight_list_202609.parquet" in t.url
        assert t.period_label == "2026-09"

    def test_flight_list_range(self):
        targets = generate_flight_list_urls("202601", "202603")
        assert len(targets) == 3
        months = [t.filename for t in targets]
        assert "flight_list_202601.parquet" in months
        assert "flight_list_202602.parquet" in months
        assert "flight_list_202603.parquet" in months

    def test_flight_list_year_boundary(self):
        targets = generate_flight_list_urls("202211", "202302")
        assert len(targets) == 4  # Nov, Dec, Jan, Feb
        filenames = {t.filename for t in targets}
        assert "flight_list_202211.parquet" in filenames
        assert "flight_list_202212.parquet" in filenames
        assert "flight_list_202301.parquet" in filenames
        assert "flight_list_202302.parquet" in filenames

    def test_event_urls_10day_window(self):
        targets = generate_event_urls("20260927", "20261007")
        assert len(targets) == 1
        t = targets[0]
        assert t.dataset == "flight_events"
        assert t.filename == "flight_events_20260927_20261007.parquet"

    def test_measurement_urls_10day_window(self):
        targets = generate_measurement_urls("20260927", "20261007")
        assert len(targets) == 1
        t = targets[0]
        assert t.dataset == "measurements"
        assert t.filename == "measurements_20260927_20261007.parquet"

    def test_reference_urls(self):
        targets = get_reference_urls()
        assert len(targets) == 2
        datasets = {t.dataset for t in targets}
        assert "airports" in datasets
        assert "runways" in datasets

    def test_sample_targets(self):
        targets = get_sample_targets()
        assert len(targets) == 5  # 1 FL + 1 FE + 1 MS + 2 ref
        datasets = {t.dataset for t in targets}
        assert datasets == {"flight_list", "flight_events", "measurements", "airports", "runways"}


class TestManifest:
    """Test manifest loading and format."""

    def test_manifest_exists(self, settings):
        assert settings.manifest_path.exists(), "Ingestion manifest should exist after extraction"

    def test_manifest_has_entries(self, settings):
        import json
        lines = settings.manifest_path.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) >= 5, f"Expected at least 5 entries, got {len(lines)}"

        for line in lines:
            rec = json.loads(line)
            assert "file_name" in rec
            assert "sha256" in rec
            assert "row_count" in rec
            assert "extracted_at_utc" in rec

    def test_manifest_sample_files(self, settings):
        import json
        lines = settings.manifest_path.read_text(encoding="utf-8").strip().splitlines()
        filenames = {json.loads(line)["file_name"] for line in lines}
        assert "flight_list_202609.parquet" in filenames
        assert "airports.csv" in filenames
