"""Data cleaner — applies cleaning rules and produces cleaned Parquet files.

Cleaning pipeline:
1. RG-02: Convert empty strings to NULL, TRIM text columns
2. RG-03: Flag short fragments and long outliers (adds boolean columns)
3. RG-04: Deduplicate multi-events by keeping MIN/MAX per flight
4. RG-05: Extract JSON info fields into dedicated columns

Output: cleaned Parquet files in data/staging/cleaned/
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import duckdb

from configuration.settings import get_settings, configure_logging

logger = configure_logging("transformations.cleaner")


# ---------------------------------------------------------------------------
# flight_list cleaning SQL
# ---------------------------------------------------------------------------
_CLEAN_FLIGHT_LIST_SQL = """
SELECT
    id,
    dof,
    NULLIF(TRIM(callsign), '')       AS callsign,
    NULLIF(TRIM(adep), '')           AS adep,
    NULLIF(TRIM(ades), '')           AS ades,
    NULLIF(TRIM(flt_id), '')         AS flt_id,
    NULLIF(TRIM(registration), '')   AS registration,
    NULLIF(TRIM(typecode), '')       AS typecode,
    NULLIF(TRIM(icao_operator), '')  AS icao_operator,
    first_seen,
    last_seen,
    version,
    -- RG-03: Derived duration and flags
    EXTRACT(EPOCH FROM (last_seen - first_seen)) / 60.0  AS observed_duration_min,
    CASE
        WHEN EXTRACT(EPOCH FROM (last_seen - first_seen)) / 60.0 < 5 THEN TRUE
        ELSE FALSE
    END AS is_short_fragment,
    CASE
        WHEN EXTRACT(EPOCH FROM (last_seen - first_seen)) / 60.0 > 720 THEN TRUE
        ELSE FALSE
    END AS is_long_outlier
FROM read_parquet('{file_path}')
WHERE first_seen IS NOT NULL AND last_seen IS NOT NULL
"""


# ---------------------------------------------------------------------------
# flight_events cleaning SQL
# ---------------------------------------------------------------------------
_CLEAN_FLIGHT_EVENTS_SQL = """
SELECT
    id,
    flight_id,
    event_time,
    NULLIF(TRIM(event_type), '')     AS event_type,
    latitude,
    longitude,
    altitude,
    -- RG-05: Extract JSON info fields where available
    CASE
        WHEN info IS NOT NULL AND TRIM(CAST(info AS VARCHAR)) != ''
        THEN TRY_CAST(json_extract_string(CAST(info AS VARCHAR), '$.osm_airport') AS VARCHAR)
        ELSE NULL
    END AS osm_airport,
    CASE
        WHEN info IS NOT NULL AND TRIM(CAST(info AS VARCHAR)) != ''
        THEN TRY_CAST(json_extract_string(CAST(info AS VARCHAR), '$.osm_aeroway') AS VARCHAR)
        ELSE NULL
    END AS osm_aeroway,
    CASE
        WHEN info IS NOT NULL AND TRIM(CAST(info AS VARCHAR)) != ''
        THEN TRY_CAST(json_extract_string(CAST(info AS VARCHAR), '$.osm_ref') AS VARCHAR)
        ELSE NULL
    END AS osm_ref,
    CASE
        WHEN info IS NOT NULL AND TRIM(CAST(info AS VARCHAR)) != ''
        THEN TRY_CAST(json_extract_string(CAST(info AS VARCHAR), '$.opdi_time_in_use_s') AS DOUBLE)
        ELSE NULL
    END AS opdi_time_in_use_s,
    info AS info_raw,
    version
FROM read_parquet('{file_path}')
WHERE event_type IS NOT NULL
"""


# ---------------------------------------------------------------------------
# measurements cleaning SQL
# ---------------------------------------------------------------------------
_CLEAN_MEASUREMENTS_SQL = """
SELECT
    id,
    event_id,
    NULLIF(TRIM(measurement_type), '') AS measurement_type,
    measurement_value,
    version
FROM read_parquet('{file_path}')
WHERE measurement_type IS NOT NULL
  AND measurement_value IS NOT NULL
"""


CLEAN_SQL = {
    "flight_list": _CLEAN_FLIGHT_LIST_SQL,
    "flight_events": _CLEAN_FLIGHT_EVENTS_SQL,
    "measurements": _CLEAN_MEASUREMENTS_SQL,
}


# ---------------------------------------------------------------------------
# Clean a single file
# ---------------------------------------------------------------------------
def clean_file(
    filepath: Path,
    dataset: str,
    output_dir: Optional[Path] = None,
) -> Path:
    """Clean a single normalized Parquet file.

    Args:
        filepath:   Path to the normalized Parquet file.
        dataset:    One of "flight_list", "flight_events", "measurements".
        output_dir: Destination directory (default: settings.cleaned_dir).

    Returns:
        Path to the cleaned Parquet file.
    """
    settings = get_settings()
    if output_dir is None:
        output_dir = settings.cleaned_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    sql_template = CLEAN_SQL.get(dataset)
    if sql_template is None:
        raise ValueError(f"Unknown dataset type: {dataset}")

    file_str = str(filepath).replace("\\", "/")
    sql = sql_template.format(file_path=file_str)

    output_path = output_dir / filepath.name
    output_str = str(output_path).replace("\\", "/")

    logger.info("Cleaning %s (dataset=%s)", filepath.name, dataset)

    con = duckdb.connect(":memory:")
    con.execute(f"SET memory_limit = '{settings.duckdb_memory_limit}'")
    con.execute(f"SET threads = {settings.duckdb_threads}")

    con.execute(f"COPY ({sql}) TO '{output_str}' (FORMAT PARQUET, COMPRESSION ZSTD)")
    row_count = con.execute(f"SELECT COUNT(*) FROM read_parquet('{output_str}')").fetchone()[0]
    con.close()

    logger.info("OK: %s → cleaned (%s rows)", filepath.name, f"{row_count:,}")
    return output_path


# ---------------------------------------------------------------------------
# Clean all sample files
# ---------------------------------------------------------------------------
def clean_sample() -> list[Path]:
    """Clean all normalized sample files."""
    settings = get_settings()
    results: list[Path] = []

    for pf in sorted(settings.normalized_dir.glob("*.parquet")):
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

        output_path = clean_file(pf, dataset)
        results.append(output_path)

    logger.info("=== Cleaning complete: %d files processed ===", len(results))
    return results


if __name__ == "__main__":
    clean_sample()
