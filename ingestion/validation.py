"""Schema validation and referential integrity checks for downloaded OPDI files.

This module validates:
1. Parquet schema matches expected columns (per dataset type).
2. Row counts are > 0.
3. Referential integrity between datasets (foreign key coverage).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

import duckdb
import pyarrow.parquet as pq

from configuration.settings import get_settings, configure_logging

logger = configure_logging("ingestion.validation")


# ---------------------------------------------------------------------------
# Expected columns per dataset (minimal required set, all schema versions)
# ---------------------------------------------------------------------------
REQUIRED_COLUMNS = {
    "flight_list": {
        "id", "dof", "flt_id", "adep", "ades",
        "registration", "typecode", "icao_operator",
        "first_seen", "last_seen", "version",
    },
    "flight_events": {
        "id", "flight_id", "event_time", "type",
        "latitude", "longitude", "altitude", "version",
    },
    "measurements": {
        "id", "event_id", "type",
        "value", "version",
    },
}


@dataclass
class ValidationResult:
    """Result of a single validation check."""
    file_name: str
    dataset: str
    check_name: str
    passed: bool
    message: str
    details: dict = field(default_factory=dict)


@dataclass
class ValidationReport:
    """Aggregated validation report for a set of files."""
    generated_at: str = ""
    total_checks: int = 0
    passed: int = 0
    failed: int = 0
    results: List[ValidationResult] = field(default_factory=list)

    def add(self, result: ValidationResult) -> None:
        self.results.append(result)
        self.total_checks += 1
        if result.passed:
            self.passed += 1
        else:
            self.failed += 1

    def save(self, path: Path) -> None:
        self.generated_at = datetime.now(timezone.utc).isoformat()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2, ensure_ascii=False)
        logger.info("Validation report saved to %s", path)


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------
def check_schema(filepath: Path, dataset: str) -> ValidationResult:
    """Verify that the Parquet file contains all required columns."""
    pf = pq.ParquetFile(str(filepath))
    actual_cols = set(pf.schema_arrow.names)
    required = REQUIRED_COLUMNS.get(dataset, set())
    missing = required - actual_cols
    extra = actual_cols - required

    if missing:
        return ValidationResult(
            file_name=filepath.name, dataset=dataset,
            check_name="schema_completeness", passed=False,
            message=f"Missing required columns: {sorted(missing)}",
            details={"missing": sorted(missing), "extra": sorted(extra)},
        )
    return ValidationResult(
        file_name=filepath.name, dataset=dataset,
        check_name="schema_completeness", passed=True,
        message=f"All {len(required)} required columns present. {len(extra)} extra columns.",
        details={"extra": sorted(extra)},
    )


def check_row_count(filepath: Path, dataset: str) -> ValidationResult:
    """Verify that the file contains at least one row."""
    pf = pq.ParquetFile(str(filepath))
    n = pf.metadata.num_rows
    return ValidationResult(
        file_name=filepath.name, dataset=dataset,
        check_name="row_count_positive", passed=(n > 0),
        message=f"{n:,} rows" if n > 0 else "File is EMPTY",
        details={"row_count": n},
    )


def check_referential_integrity(
    child_path: Path,
    parent_path: Path,
    child_dataset: str,
    child_fk_col: str,
    parent_pk_col: str,
) -> ValidationResult:
    """Check foreign key coverage between two Parquet files using DuckDB."""
    settings = get_settings()
    con = duckdb.connect(":memory:")
    con.execute(f"SET memory_limit = '{settings.duckdb_memory_limit}'")
    con.execute(f"SET threads = {settings.duckdb_threads}")

    child_file = str(child_path).replace("\\", "/")
    parent_file = str(parent_path).replace("\\", "/")

    # Cast both FK and PK to VARCHAR for safe comparison across schema versions
    result = con.execute(f"""
        WITH child AS (
            SELECT DISTINCT CAST("{child_fk_col}" AS VARCHAR) AS fk
            FROM read_parquet('{child_file}')
            WHERE "{child_fk_col}" IS NOT NULL
        ),
        parent AS (
            SELECT DISTINCT CAST("{parent_pk_col}" AS VARCHAR) AS pk
            FROM read_parquet('{parent_file}')
        )
        SELECT
            COUNT(*) AS total_fk,
            COUNT(parent.pk) AS matched,
            COUNT(*) - COUNT(parent.pk) AS orphans
        FROM child
        LEFT JOIN parent ON child.fk = parent.pk
    """).fetchone()

    total_fk, matched, orphans = result
    coverage = (matched / total_fk * 100) if total_fk > 0 else 0.0
    passed = coverage >= 95.0  # 95% threshold

    con.close()

    return ValidationResult(
        file_name=child_path.name, dataset=child_dataset,
        check_name=f"referential_integrity_{child_fk_col}_to_{parent_pk_col}",
        passed=passed,
        message=f"FK coverage: {coverage:.2f}% ({matched:,}/{total_fk:,}), orphans: {orphans:,}",
        details={
            "parent_file": parent_path.name,
            "total_fk_values": total_fk,
            "matched": matched,
            "orphans": orphans,
            "coverage_pct": round(coverage, 2),
        },
    )


# ---------------------------------------------------------------------------
# High-level validation
# ---------------------------------------------------------------------------
def validate_sample() -> ValidationReport:
    """Run all validation checks on the development sample files."""
    settings = get_settings()
    report = ValidationReport()

    fl_month = settings.sample_flight_list_month
    ev_window = settings.sample_event_window

    fl_path = settings.raw_dir / f"flight_list_{fl_month}.parquet"
    fe_path = settings.raw_dir / f"flight_events_{ev_window}.parquet"
    ms_path = settings.raw_dir / f"measurements_{ev_window}.parquet"
    airports_path = settings.raw_dir / "airports.csv"

    # 1. Schema & row count checks for each Parquet file
    for path, ds in [
        (fl_path, "flight_list"),
        (fe_path, "flight_events"),
        (ms_path, "measurements"),
    ]:
        if not path.exists():
            report.add(ValidationResult(
                file_name=path.name, dataset=ds,
                check_name="file_exists", passed=False,
                message=f"File not found: {path}",
            ))
            continue

        report.add(check_schema(path, ds))
        report.add(check_row_count(path, ds))

    # 2. Referential integrity checks
    if fl_path.exists() and fe_path.exists():
        report.add(check_referential_integrity(
            fe_path, fl_path, "flight_events",
            child_fk_col="flight_id", parent_pk_col="id",
        ))

    if fe_path.exists() and ms_path.exists():
        report.add(check_referential_integrity(
            ms_path, fe_path, "measurements",
            child_fk_col="event_id", parent_pk_col="id",
        ))

    # 3. Reference data existence
    for ref_path, ds in [(airports_path, "airports"), (settings.raw_dir / "runways.csv", "runways")]:
        report.add(ValidationResult(
            file_name=ref_path.name, dataset=ds,
            check_name="file_exists", passed=ref_path.exists(),
            message="File exists" if ref_path.exists() else f"File not found: {ref_path}",
        ))

    # Save report
    report.save(settings.quality_reports_dir / "validation_report.json")
    logger.info(
        "Validation: %d/%d checks passed, %d failed",
        report.passed, report.total_checks, report.failed,
    )
    return report


if __name__ == "__main__":
    validate_sample()
