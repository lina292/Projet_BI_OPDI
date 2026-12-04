"""Strictly scoped analytical services for Airport Managers and Airline Managers."""

from __future__ import annotations

from typing import Any

import duckdb
from fastapi import HTTPException

from backend.config import get_config
from backend.db import cached, query_all, query_one


def get_airport_space_data(airport_code: str) -> dict[str, Any]:
    """Return KPIs, daily movements, events, and ML anomalies strictly for `airport_code`."""
    code = airport_code.strip().upper()
    if not code:
        raise HTTPException(status_code=400, detail="Code aéroport manquant.")

    def _load() -> dict[str, Any]:
        info = query_one(
            """
            SELECT airport_code, airport_name, country, airport_type, latitude, longitude
            FROM main.dim_airport
            WHERE airport_code = ?
            """,
            [code],
        )
        if not info:
            raise HTTPException(status_code=404, detail=f"Aéroport '{code}' introuvable dans dim_airport.")

        daily = query_all(
            """
            SELECT
                dof::VARCHAR AS date,
                departures_count,
                arrivals_count,
                total_movements,
                ROUND(avg_taxi_out_min, 2) AS avg_taxi_out_min,
                ROUND(avg_taxi_in_min, 2) AS avg_taxi_in_min,
                ROUND(avg_runway_occupancy_s, 1) AS avg_runway_occupancy_s
            FROM dbt_analytics_marts.mart_airport_daily_kpis
            WHERE airport_code = ?
            ORDER BY dof
            """,
            [code],
        )
        totals = query_one(
            """
            SELECT
                COALESCE(SUM(departures_count), 0)::BIGINT AS total_departures,
                COALESCE(SUM(arrivals_count), 0)::BIGINT AS total_arrivals,
                COALESCE(SUM(total_movements), 0)::BIGINT AS total_movements,
                ROUND(AVG(avg_taxi_out_min), 2) AS avg_taxi_out_min,
                ROUND(AVG(avg_taxi_in_min), 2) AS avg_taxi_in_min,
                ROUND(AVG(avg_runway_occupancy_s), 1) AS avg_runway_occupancy_s
            FROM dbt_analytics_marts.mart_airport_daily_kpis
            WHERE airport_code = ?
            """,
            [code],
        )
        events = query_all(
            """
            SELECT
                event_type,
                COUNT(*)::BIGINT AS event_count,
                COUNT(DISTINCT flight_id)::BIGINT AS distinct_flights
            FROM dbt_analytics_staging.stg_flight_events
            WHERE osm_airport = ?
            GROUP BY event_type
            ORDER BY event_count DESC
            LIMIT 15
            """,
            [code],
        )

        # ML anomalies strictly for this airport
        cfg = get_config()
        pq_path = cfg.ml_results_dir / "anomalies_detected.parquet"
        anomalies_count = 0
        anomalies_items: list[dict[str, Any]] = []
        if pq_path.exists():
            pq_str = str(pq_path).replace("\\", "/")
            con = duckdb.connect()
            try:
                anomalies_count = con.execute(
                    f"SELECT COUNT(*)::BIGINT FROM read_parquet('{pq_str}') WHERE adep = ? OR ades = ?",
                    [code, code],
                ).fetchone()[0]
                cur = con.execute(
                    f"""
                    SELECT
                        CAST(flight_id AS VARCHAR) AS flight_id,
                        dof::DATE::VARCHAR AS dof,
                        adep,
                        ades,
                        icao_operator,
                        typecode,
                        ROUND(observed_duration_min, 1) AS observed_duration_min,
                        ROUND(taxi_out_min, 1) AS taxi_out_min,
                        ROUND(taxi_in_min, 1) AS taxi_in_min,
                        ROUND(anomaly_score, 4) AS anomaly_score
                    FROM read_parquet('{pq_str}')
                    WHERE adep = ? OR ades = ?
                    ORDER BY anomaly_score ASC
                    LIMIT 50
                    """,
                    [code, code],
                )
                cols = [d[0] for d in cur.description]
                anomalies_items = [dict(zip(cols, r)) for r in cur.fetchall()]
            finally:
                con.close()

        return {
            "airport": info,
            "kpis": {**totals, "anomalies_detected": anomalies_count},
            "daily_movements": daily,
            "events_on_airport": events,
            "anomalies": {"total": anomalies_count, "items": anomalies_items},
            "limitations_note": (
                "Les indicateurs sont strictement isolés sur cet aéroport. "
                "Dans OPDI v0.0.2, certains vols ADS-B n'ont pas d'ADEP/ADES renseigné et les événements "
                "au sol reposent sur le champ osm_airport lorsqu'il est détecté ; de plus, le modèle de prévision "
                "Ridge du projet est uniquement entraîné sur le trafic global."
            ),
        }

    return cached(f"space_airport:{code}", 300, _load)


def get_airline_space_data(operator_code: str) -> dict[str, Any]:
    """Return KPIs, daily traffic, fleet, routes, and ML anomalies strictly for `operator_code`."""
    code = operator_code.strip().upper()
    if not code or code == "-":
        raise HTTPException(status_code=400, detail="Code opérateur invalide.")

    def _load() -> dict[str, Any]:
        kpis = query_one(
            """
            SELECT
                o.operator_code,
                COUNT(*)::BIGINT AS total_flights,
                COUNT(*) FILTER (WHERE NOT f.is_short_fragment AND NOT f.is_long_outlier)::BIGINT AS valid_flights,
                COUNT(DISTINCT f.aircraft_key)::BIGINT AS distinct_aircraft,
                ROUND(AVG(f.observed_duration_min) FILTER (WHERE NOT f.is_short_fragment AND NOT f.is_long_outlier), 1) AS avg_duration_min,
                ROUND(AVG(f.taxi_out_min) FILTER (WHERE f.taxi_out_min > 0 AND f.taxi_out_min < 120), 1) AS avg_taxi_out_min,
                ROUND(AVG(f.taxi_in_min) FILTER (WHERE f.taxi_in_min > 0 AND f.taxi_in_min < 60), 1) AS avg_taxi_in_min
            FROM main.fact_flights f
            JOIN main.dim_operator o ON f.operator_key = o.operator_key
            WHERE o.operator_code = ?
            GROUP BY o.operator_code
            """,
            [code],
        )
        if not kpis:
            raise HTTPException(status_code=404, detail=f"Opérateur '{code}' introuvable dans dim_operator.")

        daily = query_all(
            """
            SELECT
                d.full_date::VARCHAR AS date,
                COUNT(*)::BIGINT AS total_flights,
                COUNT(*) FILTER (WHERE NOT f.is_short_fragment AND NOT f.is_long_outlier)::BIGINT AS valid_flights
            FROM main.fact_flights f
            JOIN main.dim_operator o ON f.operator_key = o.operator_key
            JOIN main.dim_date d ON f.date_key = d.date_key
            WHERE o.operator_code = ?
            GROUP BY d.full_date
            ORDER BY d.full_date
            """,
            [code],
        )
        fleet = query_all(
            """
            SELECT
                COALESCE(NULLIF(ac.typecode, ''), 'Inconnu') AS typecode,
                COUNT(*)::BIGINT AS flights,
                ROUND(AVG(f.observed_duration_min), 1) AS avg_duration_min
            FROM main.fact_flights f
            JOIN main.dim_operator o ON f.operator_key = o.operator_key
            LEFT JOIN main.dim_aircraft ac ON f.aircraft_key = ac.aircraft_key
            WHERE o.operator_code = ?
              AND NOT f.is_short_fragment AND NOT f.is_long_outlier
            GROUP BY 1
            ORDER BY flights DESC
            LIMIT 15
            """,
            [code],
        )
        routes = query_all(
            """
            SELECT
                adep AS departure_airport,
                ades AS arrival_airport,
                COUNT(*)::BIGINT AS flights,
                ROUND(AVG(airborne_v2_min) FILTER (WHERE airborne_v2_min > 0), 1) AS avg_airborne_v2_min,
                ROUND(AVG(max_distance_flown_nm) FILTER (WHERE max_distance_flown_nm > 0), 0) AS avg_distance_nm
            FROM dbt_analytics_marts.mart_flights
            WHERE icao_operator = ?
              AND adep IS NOT NULL AND ades IS NOT NULL
              AND NOT is_short_fragment AND NOT is_long_outlier
            GROUP BY adep, ades
            ORDER BY flights DESC
            LIMIT 15
            """,
            [code],
        )

        # ML anomalies strictly for this operator
        cfg = get_config()
        pq_path = cfg.ml_results_dir / "anomalies_detected.parquet"
        anomalies_count = 0
        anomalies_items: list[dict[str, Any]] = []
        if pq_path.exists():
            pq_str = str(pq_path).replace("\\", "/")
            con = duckdb.connect()
            try:
                anomalies_count = con.execute(
                    f"SELECT COUNT(*)::BIGINT FROM read_parquet('{pq_str}') WHERE icao_operator = ?",
                    [code],
                ).fetchone()[0]
                cur = con.execute(
                    f"""
                    SELECT
                        CAST(flight_id AS VARCHAR) AS flight_id,
                        dof::DATE::VARCHAR AS dof,
                        adep,
                        ades,
                        typecode,
                        ROUND(observed_duration_min, 1) AS observed_duration_min,
                        ROUND(taxi_out_min, 1) AS taxi_out_min,
                        ROUND(taxi_in_min, 1) AS taxi_in_min,
                        ROUND(anomaly_score, 4) AS anomaly_score
                    FROM read_parquet('{pq_str}')
                    WHERE icao_operator = ?
                    ORDER BY anomaly_score ASC
                    LIMIT 50
                    """,
                    [code],
                )
                cols = [d[0] for d in cur.description]
                anomalies_items = [dict(zip(cols, r)) for r in cur.fetchall()]
            finally:
                con.close()

        return {
            "operator_code": code,
            "kpis": {**kpis, "anomalies_detected": anomalies_count},
            "daily_traffic": daily,
            "fleet_types": fleet,
            "top_routes": routes,
            "anomalies": {"total": anomalies_count, "items": anomalies_items},
            "limitations_note": (
                "Les indicateurs sont strictement isolés sur ce code opérateur OACI. "
                "Dans OPDI v0.0.2, dim_operator ne fournit pas la raison sociale complète des compagnies, "
                "certains vols ADS-B n'ont pas d'icao_operator ni d'horaires prévus (retards non calculables), "
                "et la série étudiée porte sur 30 jours (septembre 2026)."
            ),
        }

    return cached(f"space_airline:{code}", 300, _load)
