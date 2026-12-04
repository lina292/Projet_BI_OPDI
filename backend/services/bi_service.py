"""BI & Warehouse data service backed by DuckDB, mirroring the 4 completed PBIX pages."""

from __future__ import annotations

import json
from typing import Any

from backend.config import get_config
from backend.db import cached, query_all, query_one


def _load_anomaly_count() -> int | None:
    stats_path = get_config().ml_results_dir / "anomaly_detection_stats.json"
    if not stats_path.exists():
        return None
    try:
        data = json.loads(stats_path.read_text(encoding="utf-8"))
        val = data.get("anomalies_detected")
        return int(val) if val is not None else None
    except Exception:
        return None


def get_overview_kpis() -> dict[str, Any]:
    """Home page KPIs pulled strictly from DuckDB and existing ML stats."""

    def _load() -> dict[str, Any]:
        summary = query_one(
            """
            SELECT
                COUNT(*)::BIGINT AS total_flights,
                COUNT(*) FILTER (WHERE NOT is_short_fragment AND NOT is_long_outlier)::BIGINT AS valid_flights,
                COUNT(DISTINCT departure_airport_key)::BIGINT AS departure_airports_active,
                ROUND(AVG(observed_duration_min) FILTER (WHERE NOT is_short_fragment AND NOT is_long_outlier), 1) AS avg_duration_min,
                ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY taxi_out_min)
                      FILTER (WHERE taxi_out_min > 0 AND taxi_out_min < 120), 1) AS median_taxi_out_min
            FROM main.fact_flights
            """
        )
        dims = query_one(
            """
            SELECT
                (SELECT COUNT(*)::BIGINT FROM main.dim_airport) AS total_airports,
                (SELECT COUNT(*)::BIGINT FROM main.dim_operator WHERE operator_code <> '-') AS total_operators,
                (SELECT COUNT(*)::BIGINT FROM main.dim_aircraft) AS total_aircraft,
                (SELECT MIN(full_date)::VARCHAR FROM main.dim_date) AS date_min,
                (SELECT MAX(full_date)::VARCHAR FROM main.dim_date) AS date_max,
                (SELECT COUNT(*)::BIGINT FROM dbt_analytics_staging.stg_flight_events) AS total_events
            """
        )
        daily = query_all(
            """
            SELECT
                d.full_date::VARCHAR AS date,
                COUNT(*)::BIGINT AS total_flights,
                COUNT(*) FILTER (WHERE NOT f.is_short_fragment AND NOT f.is_long_outlier)::BIGINT AS valid_flights
            FROM main.fact_flights f
            JOIN main.dim_date d ON f.date_key = d.date_key
            GROUP BY d.full_date
            ORDER BY d.full_date
            """
        )
        anomalies_detected = _load_anomaly_count()
        return {
            "total_flights": summary.get("total_flights", 0),
            "valid_flights": summary.get("valid_flights", 0),
            "total_airports": dims.get("total_airports", 0),
            "departure_airports_active": summary.get("departure_airports_active", 0),
            "total_operators": dims.get("total_operators", 0),
            "total_aircraft": dims.get("total_aircraft", 0),
            "total_events": dims.get("total_events", 0),
            "avg_duration_min": summary.get("avg_duration_min"),
            "median_taxi_out_min": summary.get("median_taxi_out_min"),
            "anomalies_detected": anomalies_detected,
            "date_range": {
                "start": dims.get("date_min"),
                "end": dims.get("date_max"),
            },
            "daily_traffic": daily,
        }

    return cached("overview_kpis", 300, _load)


def get_bi_vue_generale(start_date: str | None = None, end_date: str | None = None) -> dict[str, Any]:
    """Data mirroring PBIX Page 1 ('Vue Générale') with optional date range filter."""
    cache_key = f"bi_vg:{start_date}:{end_date}"

    def _load() -> dict[str, Any]:
        where_clauses = ["1=1"]
        params: list[Any] = []
        if start_date:
            where_clauses.append("d.full_date >= ?::DATE")
            params.append(start_date)
        if end_date:
            where_clauses.append("d.full_date <= ?::DATE")
            params.append(end_date)
        where_sql = " AND ".join(where_clauses)

        cards = query_one(
            f"""
            SELECT
                COUNT(*)::BIGINT AS total_flights,
                COUNT(DISTINCT f.departure_airport_key)::BIGINT AS airports_dep,
                COUNT(DISTINCT f.operator_key)::BIGINT AS operators_count,
                COUNT(DISTINCT f.aircraft_key)::BIGINT AS aircraft_count
            FROM main.fact_flights f
            JOIN main.dim_date d ON f.date_key = d.date_key
            WHERE {where_sql}
            """,
            params,
        )
        daily = query_all(
            f"""
            SELECT
                d.full_date::VARCHAR AS date,
                COUNT(*)::BIGINT AS total_flights,
                COUNT(*) FILTER (WHERE NOT f.is_short_fragment AND NOT f.is_long_outlier)::BIGINT AS valid_flights
            FROM main.fact_flights f
            JOIN main.dim_date d ON f.date_key = d.date_key
            WHERE {where_sql}
            GROUP BY d.full_date
            ORDER BY d.full_date
            """,
            params,
        )
        top_operators = query_all(
            f"""
            SELECT
                o.operator_code,
                COUNT(*)::BIGINT AS total_flights
            FROM main.fact_flights f
            JOIN main.dim_date d ON f.date_key = d.date_key
            JOIN main.dim_operator o ON f.operator_key = o.operator_key
            WHERE {where_sql}
              AND o.operator_code IS NOT NULL
              AND o.operator_code <> '-'
            GROUP BY o.operator_code
            ORDER BY total_flights DESC
            LIMIT 5
            """,
            params,
        )
        top_airports = query_all(
            f"""
            SELECT
                a.airport_code,
                a.airport_name,
                a.country,
                COUNT(*)::BIGINT AS departures
            FROM main.fact_flights f
            JOIN main.dim_date d ON f.date_key = d.date_key
            JOIN main.dim_airport a ON f.departure_airport_key = a.airport_key
            WHERE {where_sql}
            GROUP BY a.airport_code, a.airport_name, a.country
            ORDER BY departures DESC
            LIMIT 10
            """,
            params,
        )
        return {
            "cards": cards,
            "daily_traffic": daily,
            "top_operators": top_operators,
            "top_airports_departures": top_airports,
        }

    return cached(cache_key, 300, _load)


def get_bi_aeroports(country: str | None = None, airport_type: str | None = None) -> dict[str, Any]:
    """Data mirroring PBIX Page 2 ('aéroports') with Country & Airport Type filters."""
    cache_key = f"bi_airports_v2:{country}:{airport_type}"

    def _load() -> dict[str, Any]:
        countries = [
            r["country"]
            for r in query_all(
                "SELECT DISTINCT country FROM main.dim_airport WHERE country IS NOT NULL ORDER BY country"
            )
        ]
        types = [
            r["airport_type"]
            for r in query_all(
                "SELECT DISTINCT airport_type FROM main.dim_airport WHERE airport_type IS NOT NULL ORDER BY airport_type"
            )
        ]

        where_clauses = ["1=1"]
        params: list[Any] = []
        if country:
            where_clauses.append("a.country = ?")
            params.append(country)
        if airport_type:
            where_clauses.append("a.airport_type = ?")
            params.append(airport_type)
        where_sql = " AND ".join(where_clauses)

        rows = query_all(
            f"""
            WITH dep_stats AS (
                SELECT
                    f.departure_airport_key AS airport_key,
                    COUNT(*)::BIGINT AS total_vols,
                    ROUND(AVG(f.observed_duration_min), 1) AS avg_duration_min
                FROM main.fact_flights f
                GROUP BY f.departure_airport_key
            ),
            grand_total AS (
                SELECT COALESCE(SUM(ds.total_vols), 0)::DOUBLE AS all_vols
                FROM dep_stats ds
                JOIN main.dim_airport a ON a.airport_key = ds.airport_key
                WHERE {where_sql}
            ),
            marts AS (
                SELECT
                    airport_code,
                    SUM(departures_count)::BIGINT AS departures,
                    SUM(arrivals_count)::BIGINT AS arrivals,
                    SUM(total_movements)::BIGINT AS total_movements,
                    ROUND(AVG(avg_taxi_out_min), 2) AS avg_taxi_out_min,
                    ROUND(AVG(avg_taxi_in_min), 2) AS avg_taxi_in_min
                FROM dbt_analytics_marts.mart_airport_daily_kpis
                GROUP BY airport_code
            )
            SELECT
                a.airport_code,
                a.airport_name,
                a.country,
                a.airport_type,
                a.latitude,
                a.longitude,
                COALESCE(ds.total_vols, 0)::BIGINT AS total_vols,
                ROUND(COALESCE(ds.total_vols, 0) * 100.0 / NULLIF((SELECT all_vols FROM grand_total), 0), 2) AS pct_total,
                ds.avg_duration_min,
                COALESCE(m.departures, 0)::BIGINT AS departures,
                COALESCE(m.arrivals, 0)::BIGINT AS arrivals,
                COALESCE(m.total_movements, 0)::BIGINT AS total_movements,
                m.avg_taxi_out_min,
                m.avg_taxi_in_min
            FROM main.dim_airport a
            JOIN dep_stats ds ON ds.airport_key = a.airport_key
            LEFT JOIN marts m ON m.airport_code = a.airport_code
            WHERE {where_sql}
            ORDER BY total_vols DESC
            """,
            params + params,
        )

        avg_dur = query_one(
            f"""
            SELECT
                ROUND(AVG(f.observed_duration_min), 1) AS avg_duration_min,
                COUNT(*)::BIGINT AS total_flights
            FROM main.fact_flights f
            JOIN main.dim_airport a ON f.departure_airport_key = a.airport_key
            WHERE {where_sql}
            """,
            params,
        )

        return {
            "filters": {"countries": countries, "airport_types": types},
            "cards": {
                "total_flights": avg_dur.get("total_flights", 0),
                "total_airports": len(rows),
                "avg_duration_min": avg_dur.get("avg_duration_min"),
            },
            "top_10_airports": rows[:10],
            "airports_table": rows[:100],
            "map_points": [
                r
                for r in rows[:150]
                if r.get("latitude") is not None and r.get("longitude") is not None
            ],
        }

    return cached(cache_key, 300, _load)


def get_bi_operateurs_avions(
    operator_code: str | None = None,
    typecode: str | None = None,
    country: str | None = None,
) -> dict[str, Any]:
    """Data mirroring PBIX Page 3 ('opérateurs et avions') with Country, Operator, and Typecode slicers."""
    cache_key = f"bi_ops_v2:{operator_code}:{typecode}:{country}"

    def _load() -> dict[str, Any]:
        countries_list = [
            r["country"]
            for r in query_all(
                "SELECT DISTINCT country FROM main.dim_airport WHERE country IS NOT NULL ORDER BY country"
            )
        ]
        operators_list = [
            r["operator_code"]
            for r in query_all(
                """
                SELECT o.operator_code
                FROM main.fact_flights f
                JOIN main.dim_operator o ON f.operator_key = o.operator_key
                WHERE o.operator_code IS NOT NULL AND o.operator_code <> '-'
                GROUP BY o.operator_code
                ORDER BY COUNT(*) DESC
                LIMIT 100
                """
            )
        ]
        typecodes_list = [
            r["typecode"]
            for r in query_all(
                """
                SELECT ac.typecode
                FROM main.fact_flights f
                JOIN main.dim_aircraft ac ON f.aircraft_key = ac.aircraft_key
                WHERE ac.typecode IS NOT NULL AND ac.typecode <> ''
                GROUP BY ac.typecode
                ORDER BY COUNT(*) DESC
                LIMIT 100
                """
            )
        ]

        where_clauses = ["NOT f.is_short_fragment", "NOT f.is_long_outlier"]
        params: list[Any] = []
        if operator_code:
            where_clauses.append("o.operator_code = ?")
            params.append(operator_code)
        if typecode:
            where_clauses.append("ac.typecode = ?")
            params.append(typecode)
        if country:
            where_clauses.append("ap.country = ?")
            params.append(country)
        where_sql = " AND ".join(where_clauses)

        cards = query_one(
            f"""
            SELECT
                COUNT(DISTINCT o.operator_code) FILTER (WHERE o.operator_code IS NOT NULL AND o.operator_code <> '-')::BIGINT AS identified_operators,
                COUNT(DISTINCT ac.aircraft_key) FILTER (WHERE ac.typecode IS NOT NULL OR ac.registration IS NOT NULL)::BIGINT AS identified_aircraft,
                COUNT(*)::BIGINT AS valid_flights
            FROM main.fact_flights f
            LEFT JOIN main.dim_operator o ON f.operator_key = o.operator_key
            LEFT JOIN main.dim_aircraft ac ON f.aircraft_key = ac.aircraft_key
            LEFT JOIN main.dim_airport ap ON f.departure_airport_key = ap.airport_key
            WHERE {where_sql}
            """,
            params,
        )
        top_operators = query_all(
            f"""
            SELECT
                o.operator_code,
                COUNT(*)::BIGINT AS flights,
                ROUND(AVG(f.observed_duration_min), 1) AS avg_duration_min,
                ROUND(AVG(f.taxi_out_min) FILTER (WHERE f.taxi_out_min > 0 AND f.taxi_out_min < 120), 1) AS avg_taxi_out_min
            FROM main.fact_flights f
            JOIN main.dim_operator o ON f.operator_key = o.operator_key
            LEFT JOIN main.dim_aircraft ac ON f.aircraft_key = ac.aircraft_key
            LEFT JOIN main.dim_airport ap ON f.departure_airport_key = ap.airport_key
            WHERE {where_sql}
              AND o.operator_code IS NOT NULL AND o.operator_code <> '-'
            GROUP BY o.operator_code
            ORDER BY flights DESC
            LIMIT 10
            """,
            params,
        )
        top_aircraft_types = query_all(
            f"""
            SELECT
                ac.typecode,
                COUNT(*)::BIGINT AS flights,
                ROUND(AVG(f.observed_duration_min), 1) AS avg_duration_min,
                ROUND(AVG(f.max_distance_flown_nm) FILTER (WHERE f.max_distance_flown_nm > 0), 0) AS avg_distance_nm
            FROM main.fact_flights f
            JOIN main.dim_aircraft ac ON f.aircraft_key = ac.aircraft_key
            LEFT JOIN main.dim_operator o ON f.operator_key = o.operator_key
            LEFT JOIN main.dim_airport ap ON f.departure_airport_key = ap.airport_key
            WHERE {where_sql}
              AND ac.typecode IS NOT NULL AND ac.typecode <> ''
            GROUP BY ac.typecode
            ORDER BY flights DESC
            LIMIT 8
            """,
            params,
        )
        return {
            "filters": {
                "countries": countries_list,
                "operators": operators_list,
                "typecodes": typecodes_list,
            },
            "cards": cards,
            "top_operators": top_operators,
            "top_aircraft_types": top_aircraft_types,
        }

    return cached(cache_key, 300, _load)


def get_bi_evenements(
    event_type: str | None = None, country: str | None = None
) -> dict[str, Any]:
    """Data mirroring PBIX Page 4 ('événements aéronautiques') with Country & Event Type filters."""
    cache_key = f"bi_events_v2:{event_type}:{country}"

    def _load() -> dict[str, Any]:
        countries = [
            r["country"]
            for r in query_all(
                "SELECT DISTINCT country FROM main.dim_airport WHERE country IS NOT NULL ORDER BY country"
            )
        ]
        event_types = [
            r["event_type"]
            for r in query_all(
                """
                SELECT event_type
                FROM dbt_analytics_staging.stg_flight_events
                GROUP BY event_type
                ORDER BY COUNT(*) DESC
                """
            )
        ]

        fact_where = ["1=1"]
        fact_params: list[Any] = []
        if country:
            fact_where.append("dep.country = ?")
            fact_params.append(country)
        fact_where_sql = " AND ".join(fact_where)

        if country or event_type:
            ev_where = ["1=1"]
            ev_params: list[Any] = []
            if event_type:
                ev_where.append("e.event_type = ?")
                ev_params.append(event_type)
            if country:
                ev_where.append("dep.country = ?")
                ev_params.append(country)
            ev_where_sql = " AND ".join(ev_where)
            join_clause = (
                "JOIN main.fact_flights f ON e.flight_id = f.flight_id "
                "JOIN main.dim_airport dep ON f.departure_airport_key = dep.airport_key"
                if country
                else ""
            )
        else:
            ev_where_sql = "1=1"
            ev_params = []
            join_clause = ""

        cards = query_one(
            f"""
            SELECT
                COUNT(*)::BIGINT AS total_events,
                COUNT(*) FILTER (WHERE e.event_type = 'take-off')::BIGINT AS takeoffs,
                COUNT(*) FILTER (WHERE e.event_type = 'landing')::BIGINT AS landings,
                COUNT(DISTINCT e.flight_id)::BIGINT AS flights_with_events
            FROM dbt_analytics_staging.stg_flight_events e
            {join_clause}
            WHERE {ev_where_sql}
            """,
            ev_params,
        )
        by_type = query_all(
            f"""
            SELECT
                e.event_type,
                COUNT(*)::BIGINT AS event_count,
                COUNT(DISTINCT e.flight_id)::BIGINT AS distinct_flights
            FROM dbt_analytics_staging.stg_flight_events e
            {join_clause}
            WHERE {ev_where_sql}
            GROUP BY e.event_type
            ORDER BY event_count DESC
            """,
            ev_params,
        )
        daily = query_all(
            f"""
            SELECT
                e.event_time::DATE::VARCHAR AS date,
                COUNT(*)::BIGINT AS event_count
            FROM dbt_analytics_staging.stg_flight_events e
            {join_clause}
            WHERE {ev_where_sql}
              AND e.event_time IS NOT NULL
            GROUP BY e.event_time::DATE
            ORDER BY e.event_time::DATE
            """,
            ev_params,
        )
        top_takeoff_airports = query_all(
            f"""
            SELECT
                dep.airport_code,
                dep.airport_name,
                SUM(f.takeoff_count)::BIGINT AS takeoffs
            FROM main.fact_flights f
            JOIN main.dim_airport dep ON f.departure_airport_key = dep.airport_key
            WHERE f.takeoff_count > 0 AND {fact_where_sql}
            GROUP BY dep.airport_code, dep.airport_name
            ORDER BY takeoffs DESC
            LIMIT 10
            """,
            fact_params,
        )
        top_landing_airports = query_all(
            f"""
            SELECT
                arr.airport_code,
                arr.airport_name,
                SUM(f.landing_count)::BIGINT AS landings
            FROM main.fact_flights f
            JOIN main.dim_airport arr ON f.arrival_airport_key = arr.airport_key
            LEFT JOIN main.dim_airport dep ON f.departure_airport_key = dep.airport_key
            WHERE f.landing_count > 0 AND {fact_where_sql}
            GROUP BY arr.airport_code, arr.airport_name
            ORDER BY landings DESC
            LIMIT 10
            """,
            fact_params,
        )
        # Exact PBIX tableEx columns: callsign, takeoff_time, landing_time, observed_duration_min, total_events, departure airport_name, arrival airport_name
        flights_events_table = query_all(
            f"""
            SELECT
                COALESCE(NULLIF(f.callsign, ''), f.flight_id) AS callsign,
                strftime(f.takeoff_time, '%Y-%m-%d %H:%M') AS takeoff_time,
                strftime(f.landing_time, '%Y-%m-%d %H:%M') AS landing_time,
                ROUND(f.observed_duration_min, 1) AS observed_duration_min,
                f.total_events,
                dep.airport_name AS departure_airport_name,
                arr.airport_name AS arrival_airport_name
            FROM main.fact_flights f
            LEFT JOIN main.dim_airport dep ON f.departure_airport_key = dep.airport_key
            LEFT JOIN main.dim_airport arr ON f.arrival_airport_key = arr.airport_key
            WHERE f.total_events > 0 AND {fact_where_sql}
            ORDER BY f.total_events DESC
            LIMIT 30
            """,
            fact_params,
        )
        return {
            "filters": {"countries": countries, "event_types": event_types},
            "cards": cards,
            "by_type": by_type,
            "daily_events": daily,
            "top_takeoff_airports": top_takeoff_airports,
            "top_landing_airports": top_landing_airports,
            "flights_events_table": flights_events_table,
        }

    return cached(cache_key, 300, _load)
