"""Schema normalizer — handles OPDI schema drift between 2022-2024 and 2026.

OPDI v002 has TWO distinct schema variants:

1. **2022-2024 (DuckDB export):**
   - `id: uint64`, timestamps as native `timestamp[us]`, has `unix_time` column
   - flight_list has 17 columns, measurements.id/event_id are string-based

2. **2026 (Arrow export):**
   - `id: int64` (signed, may be negative), timestamps as `string`
   - flight_list has 16 columns (no `unix_time`), measurements.id/event_id are int64

This module detects the variant and normalizes all files to a unified schema:
- All `id` columns → VARCHAR (safe across both variants)
- All timestamps → TIMESTAMP (parsed from string when necessary)
- Unified column set per dataset type

Output: normalized Parquet files in data/staging/normalized/
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import duckdb

from configuration.settings import get_settings, configure_logging

logger = configure_logging("ingestion.schema_normalizer")


# ---------------------------------------------------------------------------
# Schema variant detection
# ---------------------------------------------------------------------------
def detect_variant(filepath: Path) -> str:
    """Detect schema variant from a Parquet file.

    Returns 'duckdb_export' (2022-2024) or 'arrow_export' (2026).
    """
    con = duckdb.connect(":memory:")
    file_str = str(filepath).replace("\\", "/")
    schema = con.execute(
        f"SELECT column_name, column_type FROM (DESCRIBE SELECT * FROM read_parquet('{file_str}') LIMIT 0)"
    ).fetchall()
    con.close()

    col_types = {row[0]: row[1] for row in schema}

    # Key discriminators:
    # - 2022-2024: has 'unix_time' column, id is UBIGINT or UINTEGER
    # - 2026: no 'unix_time', id is BIGINT
    if "unix_time" in col_types:
        return "duckdb_export"

    id_type = col_types.get("id", "").upper()
    if "UBIGINT" in id_type or "UINTEGER" in id_type or "UHUGEINT" in id_type:
        return "duckdb_export"

    return "arrow_export"


# ---------------------------------------------------------------------------
# Normalization SQL per dataset
# ---------------------------------------------------------------------------
_FLIGHT_LIST_SQL = """
SELECT
    CAST(id AS VARCHAR)              AS id,
    CAST(dof AS DATE)                AS dof,
    flt_id AS callsign,
    adep,
    ades,
    NULLIF(TRIM(flt_id), '')         AS flt_id,
    registration,
    typecode,
    icao_operator,
    CAST(first_seen AS TIMESTAMP)    AS first_seen,
    CAST(last_seen  AS TIMESTAMP)    AS last_seen,
    version
FROM read_parquet('{file_path}')
"""

_FLIGHT_EVENTS_SQL = """
SELECT
    CAST(id        AS VARCHAR)       AS id,
    CAST(flight_id AS VARCHAR)       AS flight_id,
    CAST(event_time AS TIMESTAMP)    AS event_time,
    type AS event_type,
    latitude,
    longitude,
    altitude,
    info,
    version
FROM read_parquet('{file_path}')
"""

_MEASUREMENTS_SQL = """
SELECT
    CAST(id       AS VARCHAR)        AS id,
    CAST(event_id AS VARCHAR)        AS event_id,
    type AS measurement_type,
    value AS measurement_value,
    version
FROM read_parquet('{file_path}')
"""

NORMALIZE_SQL = {
    "flight_list": _FLIGHT_LIST_SQL,
    "flight_events": _FLIGHT_EVENTS_SQL,
    "measurements": _MEASUREMENTS_SQL,
}


# ---------------------------------------------------------------------------
# Normalize a single file
# ---------------------------------------------------------------------------
def normalize_file(
    filepath: Path,
    dataset: str,
    output_dir: Optional[Path] = None,
) -> Path:
    """Normalize a single Parquet file to the unified schema.

    Args:
        filepath:   Path to the raw Parquet file.
        dataset:    One of "flight_list", "flight_events", "measurements".
        output_dir: Destination directory (default: settings.normalized_dir).

    Returns:
        Path to the normalized Parquet file.
    """
    settings = get_settings()
    if output_dir is None:
        output_dir = settings.normalized_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    variant = detect_variant(filepath)
    logger.info("Normalizing %s (variant=%s, dataset=%s)", filepath.name, variant, dataset)

    sql_template = NORMALIZE_SQL.get(dataset)
    if sql_template is None:
        raise ValueError(f"Unknown dataset type: {dataset}")

    file_str = str(filepath).replace("\\", "/")
    sql = sql_template.format(file_path=file_str)

    output_path = output_dir / filepath.name
    output_str = str(output_path).replace("\\", "/")

    con = duckdb.connect(":memory:")
    con.execute(f"SET memory_limit = '{settings.duckdb_memory_limit}'")
    con.execute(f"SET threads = {settings.duckdb_threads}")

    con.execute(f"COPY ({sql}) TO '{output_str}' (FORMAT PARQUET, COMPRESSION ZSTD)")
    # Get row count
    row_count = con.execute(f"SELECT COUNT(*) FROM read_parquet('{output_str}')").fetchone()[0]
    con.close()

    logger.info("OK: %s → %s (%s rows)", filepath.name, output_path.name, f"{row_count:,}")
    return output_path


# ---------------------------------------------------------------------------
# Normalize all sample files
# ---------------------------------------------------------------------------
def normalize_sample() -> list[Path]:
    """Normalize all files in the development sample set.

    Detects file type from filename prefix and applies appropriate normalization.
    """
    settings = get_settings()
    raw_dir = settings.raw_dir
    output_dir = settings.normalized_dir
    results: list[Path] = []

    # Process Parquet files in raw/
    for pf in sorted(raw_dir.glob("*.parquet")):
        name = pf.name.lower()
        if name.startswith("flight_list"):
            dataset = "flight_list"
        elif name.startswith("flight_events"):
            dataset = "flight_events"
        elif name.startswith("measurements"):
            dataset = "measurements"
        else:
            logger.warning("Skipping unknown file: %s", pf.name)
            continue

        output_path = normalize_file(pf, dataset, output_dir)
        results.append(output_path)

    logger.info("=== Normalization complete: %d files processed ===", len(results))
    return results


if __name__ == "__main__":
    normalize_sample()
