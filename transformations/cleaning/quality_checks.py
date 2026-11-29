"""Data quality checks implementing rules RG-01 through RG-05.

Quality rules (from BUSINESS_REQUIREMENTS.md Phase 2):
- RG-01: Schema unification → handled by schema_normalizer.py
- RG-02: TRIM flt_id, convert empty strings to NULL
- RG-03: Flag short fragments (<5 min) and long outliers (>720 min)
- RG-04: Handle multi-takeoff/landing per flight (use MIN/MAX)
- RG-05: Extract JSON info fields from flight_events

Each check produces a quality report (JSON) in data/quality_reports/.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

import duckdb

from configuration.settings import get_settings, configure_logging

logger = configure_logging("transformations.quality_checks")


@dataclass
class QualityMetric:
    """A single quality metric measurement."""
    rule: str
    metric_name: str
    value: float
    threshold: Optional[float] = None
    passed: Optional[bool] = None
    details: str = ""


@dataclass
class QualityReport:
    """Quality report for a single file or dataset."""
    file_name: str
    dataset: str
    generated_at: str = ""
    total_rows: int = 0
    metrics: List[QualityMetric] = field(default_factory=list)

    def add(self, metric: QualityMetric) -> None:
        self.metrics.append(metric)

    def save(self, path: Path) -> None:
        self.generated_at = datetime.now(timezone.utc).isoformat()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2, ensure_ascii=False)
        logger.info("Quality report saved to %s", path)


# ---------------------------------------------------------------------------
# RG-02: NULL / empty string checks
# ---------------------------------------------------------------------------
def check_null_rates(con: duckdb.DuckDBPyConnection, file_path: str, dataset: str) -> List[QualityMetric]:
    """Check NULL and empty string rates for key columns."""
    metrics: List[QualityMetric] = []

    if dataset == "flight_list":
        columns = ["id", "dof", "callsign", "adep", "ades", "flt_id",
                    "registration", "typecode", "icao_operator", "first_seen", "last_seen"]
    elif dataset == "flight_events":
        columns = ["id", "flight_id", "event_time", "event_type", "latitude", "longitude"]
    elif dataset == "measurements":
        columns = ["id", "event_id", "measurement_type", "measurement_value"]
    else:
        return metrics

    total = con.execute(f"SELECT COUNT(*) FROM read_parquet('{file_path}')").fetchone()[0]

    for col in columns:
        try:
            null_count = con.execute(
                f"SELECT COUNT(*) FROM read_parquet('{file_path}') WHERE \"{col}\" IS NULL"
            ).fetchone()[0]

            null_rate = (null_count / total * 100) if total > 0 else 0
            metrics.append(QualityMetric(
                rule="RG-02",
                metric_name=f"null_rate_{col}",
                value=round(null_rate, 2),
                details=f"{null_count:,}/{total:,} NULL values in {col}",
            ))
        except Exception as e:
            logger.warning("Could not check NULL rate for %s.%s: %s", dataset, col, e)

    # Check empty strings specifically for text columns
    text_cols = {"callsign", "adep", "ades", "flt_id", "registration",
                 "typecode", "icao_operator", "event_type", "measurement_type"}
    for col in set(columns) & text_cols:
        try:
            empty_count = con.execute(
                f"SELECT COUNT(*) FROM read_parquet('{file_path}') "
                f"WHERE \"{col}\" IS NOT NULL AND TRIM(CAST(\"{col}\" AS VARCHAR)) = ''"
            ).fetchone()[0]

            if empty_count > 0:
                metrics.append(QualityMetric(
                    rule="RG-02",
                    metric_name=f"empty_string_{col}",
                    value=empty_count,
                    details=f"{empty_count:,} empty strings in {col} (will be converted to NULL)",
                ))
        except Exception as e:
            logger.warning("Could not check empty strings for %s.%s: %s", dataset, col, e)

    return metrics


# ---------------------------------------------------------------------------
# RG-03: Duration outlier detection (flight_list only)
# ---------------------------------------------------------------------------
def check_duration_outliers(con: duckdb.DuckDBPyConnection, file_path: str) -> List[QualityMetric]:
    """Flag flights with unrealistic durations."""
    metrics: List[QualityMetric] = []

    result = con.execute(f"""
        SELECT
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE duration_min < 5)   AS short_fragments,
            COUNT(*) FILTER (WHERE duration_min > 720)  AS long_outliers,
            COUNT(*) FILTER (WHERE duration_min < 0)    AS negative_durations,
            MIN(duration_min) AS min_dur,
            PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY duration_min) AS median_dur,
            PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY duration_min) AS p95_dur,
            MAX(duration_min) AS max_dur
        FROM (
            SELECT
                EXTRACT(EPOCH FROM (CAST(last_seen AS TIMESTAMP) - CAST(first_seen AS TIMESTAMP))) / 60.0
                    AS duration_min
            FROM read_parquet('{file_path}')
            WHERE first_seen IS NOT NULL AND last_seen IS NOT NULL
        )
    """).fetchone()

    total, short, long, negative, min_d, median_d, p95_d, max_d = result

    metrics.append(QualityMetric(
        rule="RG-03", metric_name="short_fragments_lt_5min",
        value=short, threshold=None,
        details=f"{short:,}/{total:,} flights with duration < 5 min",
    ))
    metrics.append(QualityMetric(
        rule="RG-03", metric_name="long_outliers_gt_720min",
        value=long, threshold=None,
        details=f"{long:,}/{total:,} flights with duration > 720 min (12h)",
    ))
    metrics.append(QualityMetric(
        rule="RG-03", metric_name="negative_durations",
        value=negative, threshold=0, passed=(negative == 0),
        details=f"{negative:,} flights with negative duration",
    ))
    metrics.append(QualityMetric(
        rule="RG-03", metric_name="duration_distribution",
        value=round(median_d, 1) if median_d else 0,
        details=f"min={min_d:.1f}, median={median_d:.1f}, P95={p95_d:.1f}, max={max_d:.1f} min",
    ))

    return metrics


# ---------------------------------------------------------------------------
# RG-04: Multi-event detection (flight_events)
# ---------------------------------------------------------------------------
def check_multi_events(con: duckdb.DuckDBPyConnection, file_path: str) -> List[QualityMetric]:
    """Detect flights with multiple takeoff or landing events."""
    metrics: List[QualityMetric] = []

    for event_type in ["take-off", "landing"]:
        result = con.execute(f"""
            SELECT COUNT(*) FROM (
                SELECT flight_id, COUNT(*) AS cnt
                FROM read_parquet('{file_path}')
                WHERE event_type = '{event_type}'
                GROUP BY flight_id
                HAVING cnt > 1
            )
        """).fetchone()

        multi_count = result[0]
        metrics.append(QualityMetric(
            rule="RG-04", metric_name=f"multi_{event_type}_flights",
            value=multi_count,
            details=f"{multi_count:,} flights with multiple '{event_type}' events (will use MIN/MAX)",
        ))

    return metrics


# ---------------------------------------------------------------------------
# RG-05: JSON info field validation (flight_events)
# ---------------------------------------------------------------------------
def check_info_fields(con: duckdb.DuckDBPyConnection, file_path: str) -> List[QualityMetric]:
    """Check the presence and parseability of JSON info fields."""
    metrics: List[QualityMetric] = []

    result = con.execute(f"""
        SELECT
            COUNT(*) AS total_events,
            COUNT(*) FILTER (WHERE info IS NOT NULL AND TRIM(CAST(info AS VARCHAR)) != '') AS has_info,
            COUNT(*) FILTER (WHERE event_type IN (
                'entry-runway', 'exit-runway', 'entry-apron', 'exit-apron',
                'entry-parking_position', 'exit-parking_position',
                'entry-taxiway', 'exit-taxiway'
            )) AS airport_surface_events
        FROM read_parquet('{file_path}')
    """).fetchone()

    total, has_info, surface = result
    metrics.append(QualityMetric(
        rule="RG-05", metric_name="events_with_info_json",
        value=has_info,
        details=f"{has_info:,}/{total:,} events have non-empty 'info' JSON field",
    ))
    metrics.append(QualityMetric(
        rule="RG-05", metric_name="airport_surface_events",
        value=surface,
        details=f"{surface:,} airport surface events (should contain osm_airport, osm_ref, etc.)",
    ))

    # Try to parse a sample of info fields
    try:
        sample = con.execute(f"""
            SELECT info FROM read_parquet('{file_path}')
            WHERE info IS NOT NULL AND TRIM(CAST(info AS VARCHAR)) != ''
            LIMIT 5
        """).fetchall()

        parseable = 0
        for row in sample:
            try:
                json.loads(row[0])
                parseable += 1
            except (json.JSONDecodeError, TypeError):
                pass

        metrics.append(QualityMetric(
            rule="RG-05", metric_name="info_json_parseable_sample",
            value=parseable,
            details=f"{parseable}/{len(sample)} sampled info fields are valid JSON",
        ))
    except Exception as e:
        logger.warning("Could not sample info fields: %s", e)

    return metrics


# ---------------------------------------------------------------------------
# High-level quality check
# ---------------------------------------------------------------------------
def run_quality_checks(
    file_path: Path,
    dataset: str,
    report_dir: Optional[Path] = None,
) -> QualityReport:
    """Run all applicable quality checks on a normalized Parquet file."""
    settings = get_settings()
    if report_dir is None:
        report_dir = settings.quality_reports_dir
    report_dir.mkdir(parents=True, exist_ok=True)

    report = QualityReport(file_name=file_path.name, dataset=dataset)

    con = duckdb.connect(":memory:")
    con.execute(f"SET memory_limit = '{settings.duckdb_memory_limit}'")
    con.execute(f"SET threads = {settings.duckdb_threads}")

    file_str = str(file_path).replace("\\", "/")

    # Row count
    total = con.execute(f"SELECT COUNT(*) FROM read_parquet('{file_str}')").fetchone()[0]
    report.total_rows = total

    # RG-02: NULL / empty checks
    for m in check_null_rates(con, file_str, dataset):
        report.add(m)

    # RG-03: Duration outliers (flight_list only)
    if dataset == "flight_list":
        for m in check_duration_outliers(con, file_str):
            report.add(m)

    # RG-04: Multi-events (flight_events only)
    if dataset == "flight_events":
        for m in check_multi_events(con, file_str):
            report.add(m)

    # RG-05: Info field validation (flight_events only)
    if dataset == "flight_events":
        for m in check_info_fields(con, file_str):
            report.add(m)

    con.close()

    report.save(report_dir / f"quality_{dataset}_{file_path.stem}.json")
    logger.info(
        "Quality checks for %s: %d metrics collected, %d rows",
        file_path.name, len(report.metrics), total,
    )
    return report


def run_all_quality_checks() -> List[QualityReport]:
    """Run quality checks on all normalized sample files."""
    settings = get_settings()
    reports: List[QualityReport] = []

    for pf in sorted(settings.normalized_dir.glob("*.parquet")):
        name = pf.name.lower()
        if name.startswith("flight_list"):
            dataset = "flight_list"
        elif name.startswith("flight_events"):
            dataset = "flight_events"
        elif name.startswith("measurements"):
            dataset = "measurements"
        else:
            continue
        reports.append(run_quality_checks(pf, dataset))

    logger.info("=== Quality checks complete: %d files checked ===", len(reports))
    return reports


if __name__ == "__main__":
    run_all_quality_checks()
