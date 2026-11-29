"""Business transformer — produces analysis-ready datasets.

Transformations:
1. Flight-level aggregation from flight_events (taxi times, airborne duration).
2. Measurement pivoting (max distance_flown_nm, max time_passed_s per flight).
3. Enrichment with airport reference data.

Output: business-ready Parquet files in data/processed/business_ready/
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import duckdb

from configuration.settings import get_settings, configure_logging

logger = configure_logging("transformations.business_transformer")


def _get_connection(settings) -> duckdb.DuckDBPyConnection:
    """Create a configured DuckDB in-memory connection."""
    con = duckdb.connect(":memory:")
    con.execute(f"SET memory_limit = '{settings.duckdb_memory_limit}'")
    con.execute(f"SET threads = {settings.duckdb_threads}")
    return con


# ---------------------------------------------------------------------------
# 1. Flight-level event aggregation
# ---------------------------------------------------------------------------
# IMPORTANT: OPDI surface events (entry-runway, exit-runway, parking, taxiway)
# can appear TWICE per flight — once at the DEPARTURE airport and once at the
# ARRIVAL airport.  The osm_airport field in the cleaned data tells us which
# airport each event belongs to.
#
# Strategy:
#   - FIRST entry-runway (MIN event_time)   = departure runway entry
#   - FIRST exit-runway  (MIN event_time)   = departure runway exit (takeoff roll end)
#   - LAST  entry-runway (MAX event_time)   = arrival runway entry  (touchdown area)
#   - LAST  exit-runway  (MAX event_time)   = arrival runway exit   (vacate runway)
#   - MIN exit-parking_position             = departure gate push-back
#   - MAX entry-parking_position            = arrival gate arrival
#
# Taxi-out = MIN(exit-parking) → MIN(entry-runway)  (must be > 0)
# Taxi-in  = MAX(exit-runway)  → MAX(entry-parking)  (must be > 0)
# Airborne V1 = MIN(take-off) → MAX(landing)         (OpenAP, low coverage)
# Airborne V2 = first-xing-fl50 → last-xing-fl50     (high coverage fallback)
# ---------------------------------------------------------------------------
_FLIGHT_EVENTS_AGG_SQL = """
-- Aggregate flight events into flight-level operational milestones.
-- Uses MIN for departure events and MAX for arrival events to separate
-- the two airports' surface events on the same flight (RG-04).
SELECT
    flight_id,

    -- First/last seen
    MIN(event_time) FILTER (WHERE event_type = 'first_seen')   AS event_first_seen,
    MAX(event_time) FILTER (WHERE event_type = 'last_seen')    AS event_last_seen,

    -- Takeoff / Landing (OpenAP — low coverage ~3.5%)
    MIN(event_time) FILTER (WHERE event_type = 'take-off')     AS takeoff_time,
    MAX(event_time) FILTER (WHERE event_type = 'landing')      AS landing_time,

    -- Departure runway: FIRST entry-runway / FIRST exit-runway
    MIN(event_time) FILTER (WHERE event_type = 'entry-runway') AS dep_entry_runway_time,
    MIN(event_time) FILTER (WHERE event_type = 'exit-runway')  AS dep_exit_runway_time,

    -- Arrival runway: LAST entry-runway / LAST exit-runway
    MAX(event_time) FILTER (WHERE event_type = 'entry-runway') AS arr_entry_runway_time,
    MAX(event_time) FILTER (WHERE event_type = 'exit-runway')  AS arr_exit_runway_time,

    -- Runway usage duration (from JSON info, seconds)
    MAX(opdi_time_in_use_s) FILTER (WHERE event_type = 'entry-runway')  AS runway_time_in_use_s,

    -- Taxiway events
    MIN(event_time) FILTER (WHERE event_type = 'entry-taxiway')  AS first_entry_taxiway,
    MAX(event_time) FILTER (WHERE event_type = 'exit-taxiway')   AS last_exit_taxiway,

    -- Departure gate: FIRST exit-parking (push-back)
    MIN(event_time) FILTER (WHERE event_type = 'exit-parking_position')  AS dep_exit_parking_time,
    -- Arrival gate: LAST entry-parking (gate arrival)
    MAX(event_time) FILTER (WHERE event_type = 'entry-parking_position') AS arr_entry_parking_time,

    -- Climb / Descent
    MIN(event_time) FILTER (WHERE event_type = 'top-of-climb')   AS top_of_climb_time,
    MIN(event_time) FILTER (WHERE event_type = 'top-of-descent') AS top_of_descent_time,

    -- Level flight
    MIN(event_time) FILTER (WHERE event_type = 'level-start')    AS first_level_start,
    MAX(event_time) FILTER (WHERE event_type = 'level-end')      AS last_level_end,
    COUNT(*) FILTER (WHERE event_type = 'level-start')           AS level_segment_count,

    -- FL50 crossings (high coverage fallback for airborne duration)
    MIN(event_time) FILTER (WHERE event_type = 'first-xing-fl50') AS first_xing_fl50_time,
    MAX(event_time) FILTER (WHERE event_type = 'last-xing-fl50')  AS last_xing_fl50_time,

    -- Airport reference (from cleaned info — FIRST entry-runway = departure)
    FIRST(osm_airport ORDER BY event_time ASC)
        FILTER (WHERE event_type = 'entry-runway')  AS departure_osm_airport,
    FIRST(osm_ref ORDER BY event_time ASC)
        FILTER (WHERE event_type = 'entry-runway')  AS departure_runway_ref,

    -- Arrival airport reference (LAST entry-runway = arrival)
    LAST(osm_airport ORDER BY event_time ASC)
        FILTER (WHERE event_type = 'entry-runway')  AS arrival_osm_airport,
    LAST(osm_ref ORDER BY event_time ASC)
        FILTER (WHERE event_type = 'entry-runway')  AS arrival_runway_ref,

    -- Event counts for coverage tracking
    COUNT(*) FILTER (WHERE event_type = 'take-off')     AS takeoff_count,
    COUNT(*) FILTER (WHERE event_type = 'landing')      AS landing_count,
    COUNT(*) FILTER (WHERE event_type = 'entry-runway') AS entry_runway_count,
    COUNT(*) FILTER (WHERE event_type = 'exit-runway')  AS exit_runway_count,
    COUNT(*)                                             AS total_events

FROM read_parquet('{fe_path}')
GROUP BY flight_id
"""


# ---------------------------------------------------------------------------
# 2. Measurement pivoting
# ---------------------------------------------------------------------------
_MEASUREMENTS_PIVOT_SQL = """
-- Pivot measurements to flight-level using the event-to-flight mapping.
SELECT
    fe.flight_id,
    MAX(m.measurement_value) FILTER (
        WHERE m.measurement_type = 'Distance flown (NM)'
    ) AS max_distance_flown_nm,
    MAX(m.measurement_value) FILTER (
        WHERE m.measurement_type = 'Time Passed (s)'
    ) AS max_time_passed_s
FROM read_parquet('{ms_path}') m
INNER JOIN (
    SELECT DISTINCT id, flight_id
    FROM read_parquet('{fe_path}')
) fe ON m.event_id = fe.id
GROUP BY fe.flight_id
"""


# ---------------------------------------------------------------------------
# 3. Business-ready flight table
# ---------------------------------------------------------------------------
_BUSINESS_FLIGHT_SQL = """
-- Join flight_list with event aggregations and measurement pivots.
-- Taxi-out uses departure surface events (MIN timestamps).
-- Taxi-in uses arrival surface events (MAX timestamps).
-- Duration guards ensure only positive, plausible values are kept.
SELECT
    fl.id                             AS flight_id,
    fl.dof,
    fl.callsign,
    fl.adep,
    fl.ades,
    fl.flt_id,
    fl.registration,
    fl.typecode,
    fl.icao_operator,
    fl.first_seen,
    fl.last_seen,
    fl.observed_duration_min,
    fl.is_short_fragment,
    fl.is_long_outlier,

    -- Departure surface events
    ea.dep_exit_parking_time,
    ea.dep_entry_runway_time,
    ea.dep_exit_runway_time,

    -- Arrival surface events
    ea.arr_entry_runway_time,
    ea.arr_exit_runway_time,
    ea.arr_entry_parking_time,

    -- OpenAP events
    ea.takeoff_time,
    ea.landing_time,

    -- Other milestones
    ea.runway_time_in_use_s,
    ea.top_of_climb_time,
    ea.top_of_descent_time,
    ea.first_xing_fl50_time,
    ea.last_xing_fl50_time,
    ea.level_segment_count,
    ea.departure_osm_airport,
    ea.departure_runway_ref,
    ea.arrival_osm_airport,
    ea.arrival_runway_ref,

    -- ============================================================
    -- Derived durations with positivity guard
    -- ============================================================

    -- Taxi-out: departure gate push-back → departure runway entry
    CASE
        WHEN ea.dep_exit_parking_time IS NOT NULL
         AND ea.dep_entry_runway_time IS NOT NULL
         AND ea.dep_entry_runway_time > ea.dep_exit_parking_time
        THEN EXTRACT(EPOCH FROM (ea.dep_entry_runway_time - ea.dep_exit_parking_time)) / 60.0
        ELSE NULL
    END AS taxi_out_min,

    -- Taxi-in: arrival runway exit → arrival gate
    CASE
        WHEN ea.arr_exit_runway_time IS NOT NULL
         AND ea.arr_entry_parking_time IS NOT NULL
         AND ea.arr_entry_parking_time > ea.arr_exit_runway_time
        THEN EXTRACT(EPOCH FROM (ea.arr_entry_parking_time - ea.arr_exit_runway_time)) / 60.0
        ELSE NULL
    END AS taxi_in_min,

    -- Airborne V1: take-off → landing (OpenAP, low coverage ~3.5%)
    CASE
        WHEN ea.takeoff_time IS NOT NULL
         AND ea.landing_time IS NOT NULL
         AND ea.landing_time > ea.takeoff_time
        THEN EXTRACT(EPOCH FROM (ea.landing_time - ea.takeoff_time)) / 60.0
        ELSE NULL
    END AS airborne_v1_min,

    -- Airborne V2: first-xing-fl50 → last-xing-fl50 (high coverage ~8%)
    CASE
        WHEN ea.first_xing_fl50_time IS NOT NULL
         AND ea.last_xing_fl50_time IS NOT NULL
         AND ea.last_xing_fl50_time > ea.first_xing_fl50_time
        THEN EXTRACT(EPOCH FROM (ea.last_xing_fl50_time - ea.first_xing_fl50_time)) / 60.0
        ELSE NULL
    END AS airborne_v2_min,

    -- Measurements
    mp.max_distance_flown_nm,
    mp.max_time_passed_s,

    -- Airport reference enrichment
    dep.name       AS departure_airport_name,
    dep.iso_country AS departure_country,
    dep.type       AS departure_airport_type,
    dep.latitude_deg AS departure_lat,
    dep.longitude_deg AS departure_lon,
    arr.name       AS arrival_airport_name,
    arr.iso_country AS arrival_country,
    arr.type       AS arrival_airport_type,
    arr.latitude_deg AS arrival_lat,
    arr.longitude_deg AS arrival_lon,

    -- Coverage flags
    ea.takeoff_count,
    ea.landing_count,
    ea.entry_runway_count,
    ea.exit_runway_count,
    ea.total_events

FROM read_parquet('{fl_path}') fl
LEFT JOIN event_agg ea ON fl.id = ea.flight_id
LEFT JOIN measurement_pivot mp ON fl.id = mp.flight_id
LEFT JOIN airports dep ON fl.adep = dep.ident
LEFT JOIN airports arr ON fl.ades = arr.ident
"""


# ---------------------------------------------------------------------------
# Main transformation function
# ---------------------------------------------------------------------------
def transform_to_business_ready(
    fl_path: Optional[Path] = None,
    fe_path: Optional[Path] = None,
    ms_path: Optional[Path] = None,
    airports_csv: Optional[Path] = None,
    output_dir: Optional[Path] = None,
) -> Path:
    """Produce the business-ready flight table.

    Args:
        fl_path:      Cleaned flight_list Parquet file.
        fe_path:      Cleaned flight_events Parquet file.
        ms_path:      Cleaned measurements Parquet file.
        airports_csv: OurAirports airports.csv (from raw/).
        output_dir:   Destination directory.

    Returns:
        Path to the business-ready Parquet file.
    """
    settings = get_settings()
    if output_dir is None:
        output_dir = settings.business_ready_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    # Defaults: use the sample files
    if fl_path is None:
        fl_path = settings.cleaned_dir / f"flight_list_{settings.sample_flight_list_month}.parquet"
    if fe_path is None:
        fe_path = settings.cleaned_dir / f"flight_events_{settings.sample_event_window}.parquet"
    if ms_path is None:
        ms_path = settings.cleaned_dir / f"measurements_{settings.sample_event_window}.parquet"
    if airports_csv is None:
        airports_csv = settings.raw_dir / "airports.csv"

    for p, label in [(fl_path, "flight_list"), (fe_path, "flight_events"), (ms_path, "measurements")]:
        if not p.exists():
            raise FileNotFoundError(f"{label} file not found: {p}")

    logger.info("Building business-ready flight table...")
    logger.info("  flight_list:   %s", fl_path)
    logger.info("  flight_events: %s", fe_path)
    logger.info("  measurements:  %s", ms_path)
    logger.info("  airports:      %s", airports_csv)

    con = _get_connection(settings)

    fl_str = str(fl_path).replace("\\", "/")
    fe_str = str(fe_path).replace("\\", "/")
    ms_str = str(ms_path).replace("\\", "/")
    airports_str = str(airports_csv).replace("\\", "/")

    # Load airports reference into a table
    if airports_csv.exists():
        con.execute(f"""
            CREATE TABLE airports AS
            SELECT * FROM read_csv_auto('{airports_str}',
                header=true, ignore_errors=true)
        """)
    else:
        logger.warning("airports.csv not found — airport enrichment will be skipped")
        con.execute("CREATE TABLE airports (ident VARCHAR, name VARCHAR, iso_country VARCHAR, type VARCHAR, latitude_deg DOUBLE, longitude_deg DOUBLE)")

    # Create event aggregation as a CTE/temp table
    event_agg_sql = _FLIGHT_EVENTS_AGG_SQL.format(fe_path=fe_str)
    con.execute(f"CREATE TEMP TABLE event_agg AS ({event_agg_sql})")

    ea_count = con.execute("SELECT COUNT(*) FROM event_agg").fetchone()[0]
    logger.info("  Event aggregation: %s flights", f"{ea_count:,}")

    # Create measurement pivot
    meas_pivot_sql = _MEASUREMENTS_PIVOT_SQL.format(ms_path=ms_str, fe_path=fe_str)
    con.execute(f"CREATE TEMP TABLE measurement_pivot AS ({meas_pivot_sql})")

    mp_count = con.execute("SELECT COUNT(*) FROM measurement_pivot").fetchone()[0]
    logger.info("  Measurement pivot: %s flights", f"{mp_count:,}")

    # Build the final business-ready table
    business_sql = _BUSINESS_FLIGHT_SQL.format(fl_path=fl_str)
    output_path = output_dir / "fact_flights_business_ready.parquet"
    output_str = str(output_path).replace("\\", "/")

    con.execute(f"COPY ({business_sql}) TO '{output_str}' (FORMAT PARQUET, COMPRESSION ZSTD)")

    row_count = con.execute(f"SELECT COUNT(*) FROM read_parquet('{output_str}')").fetchone()[0]
    con.close()

    logger.info("=== Business-ready table: %s rows → %s ===", f"{row_count:,}", output_path)
    return output_path


# ---------------------------------------------------------------------------
# Coverage summary
# ---------------------------------------------------------------------------
def print_coverage_summary(business_path: Optional[Path] = None) -> None:
    """Print a coverage summary of the business-ready table."""
    settings = get_settings()
    if business_path is None:
        business_path = settings.business_ready_dir / "fact_flights_business_ready.parquet"

    if not business_path.exists():
        logger.error("Business-ready file not found: %s", business_path)
        return

    con = _get_connection(settings)
    file_str = str(business_path).replace("\\", "/")

    summary = con.execute(f"""
        SELECT
            COUNT(*) AS total_flights,
            COUNT(*) FILTER (WHERE NOT is_short_fragment AND NOT is_long_outlier) AS valid_flights,
            COUNT(*) FILTER (WHERE is_short_fragment) AS short_fragments,
            COUNT(*) FILTER (WHERE is_long_outlier) AS long_outliers,
            COUNT(adep) AS has_departure,
            COUNT(ades) AS has_arrival,
            COUNT(*) FILTER (WHERE adep IS NOT NULL AND ades IS NOT NULL) AS has_od_pair,
            COUNT(takeoff_time) AS has_takeoff,
            COUNT(landing_time) AS has_landing,
            COUNT(dep_entry_runway_time) AS has_dep_entry_rwy,
            COUNT(arr_exit_runway_time) AS has_arr_exit_rwy,
            COUNT(taxi_out_min) AS has_taxi_out,
            COUNT(taxi_in_min) AS has_taxi_in,
            COUNT(airborne_v1_min) AS has_airborne_v1,
            COUNT(airborne_v2_min) AS has_airborne_v2,
            COUNT(max_distance_flown_nm) AS has_distance,
            COUNT(max_time_passed_s) AS has_time_passed,
            ROUND(AVG(observed_duration_min), 1) AS avg_duration_min,
            ROUND(AVG(taxi_out_min) FILTER (WHERE taxi_out_min > 0 AND taxi_out_min < 120), 1) AS avg_taxi_out,
            ROUND(AVG(taxi_in_min) FILTER (WHERE taxi_in_min > 0 AND taxi_in_min < 60), 1) AS avg_taxi_in,
            ROUND(AVG(airborne_v2_min) FILTER (WHERE airborne_v2_min > 0), 1) AS avg_airborne_v2
        FROM read_parquet('{file_str}')
    """).fetchone()

    cols = [
        "total_flights", "valid_flights", "short_fragments", "long_outliers",
        "has_departure", "has_arrival", "has_od_pair",
        "has_takeoff", "has_landing", "has_dep_entry_rwy", "has_arr_exit_rwy",
        "has_taxi_out", "has_taxi_in", "has_airborne_v1", "has_airborne_v2",
        "has_distance", "has_time_passed",
        "avg_duration_min", "avg_taxi_out", "avg_taxi_in", "avg_airborne_v2",
    ]

    logger.info("=== COVERAGE SUMMARY ===")
    for col, val in zip(cols, summary):
        logger.info("  %-25s : %s", col, f"{val:,}" if isinstance(val, int) else val)

    con.close()


if __name__ == "__main__":
    transform_to_business_ready()
    print_coverage_summary()
