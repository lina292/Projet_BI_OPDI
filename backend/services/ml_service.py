"""Machine Learning results service reading real artifacts from ml/data and ml/results."""

from __future__ import annotations

import json
from typing import Any

import duckdb

from backend.config import get_config
from backend.db import cached, query_all, query_one


def _duck_query(sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
    con = duckdb.connect()
    try:
        cur = con.execute(sql, params or [])
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        return [dict(zip(cols, row)) for row in rows]
    finally:
        con.close()


def get_anomalies_overview(
    search: str | None = None,
    airport: str | None = None,
    operator: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Return anomaly detection metrics, distributions, and filtered anomalous flights."""
    cfg = get_config()
    stats_path = cfg.ml_results_dir / "anomaly_detection_stats.json"
    parquet_path = cfg.ml_results_dir / "anomalies_detected.parquet"

    if not stats_path.exists() or not parquet_path.exists():
        return {
            "available": False,
            "message": "Résultats de détection d'anomalies non générés. Exécutez ml/models/anomaly_detector.py.",
        }

    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    pq_str = str(parquet_path).replace("\\", "/")

    aggregations = cached(
        "ml_anomalies_agg",
        300,
        lambda: {
            "by_day": _duck_query(
                f"""
                SELECT dof::DATE::VARCHAR AS date, COUNT(*)::BIGINT AS anomalies,
                       ROUND(AVG(anomaly_score), 4) AS avg_score
                FROM read_parquet('{pq_str}')
                GROUP BY dof::DATE
                ORDER BY dof::DATE
                """
            ),
            "by_airport": _duck_query(
                f"""
                SELECT COALESCE(NULLIF(adep, ''), 'Inconnu') AS airport_code,
                       COUNT(*)::BIGINT AS anomalies,
                       ROUND(AVG(taxi_out_min), 1) AS avg_taxi_out_min,
                       ROUND(AVG(observed_duration_min), 1) AS avg_duration_min
                FROM read_parquet('{pq_str}')
                GROUP BY 1
                ORDER BY anomalies DESC
                LIMIT 10
                """
            ),
            "by_operator": _duck_query(
                f"""
                SELECT COALESCE(NULLIF(icao_operator, ''), 'Inconnu') AS operator_code,
                       COUNT(*)::BIGINT AS anomalies,
                       ROUND(MIN(anomaly_score), 4) AS min_score
                FROM read_parquet('{pq_str}')
                GROUP BY 1
                ORDER BY anomalies DESC
                LIMIT 10
                """
            ),
            "by_aircraft": _duck_query(
                f"""
                SELECT COALESCE(NULLIF(typecode, ''), 'Inconnu') AS typecode,
                       COUNT(*)::BIGINT AS anomalies,
                       ROUND(AVG(observed_duration_min), 1) AS avg_duration_min
                FROM read_parquet('{pq_str}')
                GROUP BY 1
                ORDER BY anomalies DESC
                LIMIT 10
                """
            ),
            "score_histogram": _duck_query(
                f"""
                SELECT
                    CASE
                        WHEN anomaly_score < -0.15 THEN '< -0.15 (Critique)'
                        WHEN anomaly_score < -0.10 THEN '-0.15 à -0.10 (Élevé)'
                        WHEN anomaly_score < -0.05 THEN '-0.10 à -0.05 (Modéré)'
                        ELSE '-0.05 à 0.00 (Seuil)'
                    END AS severity_band,
                    COUNT(*)::BIGINT AS count,
                    MIN(anomaly_score) AS sort_key
                FROM read_parquet('{pq_str}')
                GROUP BY 1
                ORDER BY sort_key ASC
                """
            ),
            "summary_metrics": _duck_query(
                f"""
                SELECT
                    ROUND(AVG(taxi_out_min), 1) AS avg_taxi_out_min,
                    ROUND(AVG(taxi_in_min), 1) AS avg_taxi_in_min,
                    ROUND(AVG(airborne_v2_min), 1) AS avg_airborne_v2_min,
                    ROUND(AVG(observed_duration_min), 1) AS avg_observed_duration_min,
                    ROUND(AVG(distance_nm), 1) AS avg_distance_nm,
                    COUNT(*) FILTER (WHERE taxi_out_min > 30)::BIGINT AS taxi_out_over_30m,
                    COUNT(*) FILTER (WHERE observed_duration_min > 360)::BIGINT AS duration_over_6h
                FROM read_parquet('{pq_str}')
                """
            )[0],
            "filter_options": {
                "airports": [
                    r["adep"]
                    for r in _duck_query(
                        f"SELECT DISTINCT adep FROM read_parquet('{pq_str}') WHERE adep IS NOT NULL AND adep <> '' ORDER BY adep LIMIT 100"
                    )
                ],
                "operators": [
                    r["icao_operator"]
                    for r in _duck_query(
                        f"SELECT DISTINCT icao_operator FROM read_parquet('{pq_str}') WHERE icao_operator IS NOT NULL AND icao_operator <> '' ORDER BY icao_operator LIMIT 100"
                    )
                ],
            },
        },
    )

    where_clauses = ["1=1"]
    params: list[Any] = []
    if airport:
        where_clauses.append("(adep = ? OR ades = ?)")
        params.extend([airport, airport])
    if operator:
        where_clauses.append("icao_operator = ?")
        params.append(operator)
    if search:
        like_term = f"%{search.strip()}%"
        where_clauses.append(
            "(CAST(flight_id AS VARCHAR) ILIKE ? OR COALESCE(adep, '') ILIKE ? OR COALESCE(ades, '') ILIKE ? OR COALESCE(icao_operator, '') ILIKE ? OR COALESCE(typecode, '') ILIKE ?)"
        )
        params.extend([like_term] * 5)

    where_sql = " AND ".join(where_clauses)
    total_filtered = _duck_query(
        f"SELECT COUNT(*)::BIGINT AS cnt FROM read_parquet('{pq_str}') WHERE {where_sql}",
        params,
    )[0]["cnt"]

    safe_limit = max(1, min(limit, 200))
    safe_offset = max(0, offset)
    flights = _duck_query(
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
            ROUND(airborne_v2_min, 1) AS airborne_v2_min,
            level_segment_count,
            ROUND(runway_time_in_use_min, 2) AS runway_time_in_use_min,
            ROUND(distance_nm, 1) AS distance_nm,
            ROUND(anomaly_score, 4) AS anomaly_score
        FROM read_parquet('{pq_str}')
        WHERE {where_sql}
        ORDER BY anomaly_score ASC
        LIMIT ? OFFSET ?
        """,
        params + [safe_limit, safe_offset],
    )

    return {
        "available": True,
        "stats": stats,
        "aggregations": aggregations,
        "flights": {
            "total": total_filtered,
            "limit": safe_limit,
            "offset": safe_offset,
            "items": flights,
        },
    }


def get_traffic_forecast_overview() -> dict[str, Any]:
    """Return real traffic time-series features, Ridge test predictions, and peak periods."""
    cfg = get_config()
    stats_path = cfg.ml_results_dir / "traffic_forecast_stats.json"
    test_pq = cfg.ml_results_dir / "traffic_forecast_test.parquet"
    feat_pq = cfg.ml_data_dir / "traffic_features.parquet"

    if not stats_path.exists() or not test_pq.exists() or not feat_pq.exists():
        return {
            "available": False,
            "message": "Résultats de prévision de trafic non générés. Exécutez ml/models/traffic_forecaster.py.",
        }

    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    feat_str = str(feat_pq).replace("\\", "/")
    test_str = str(test_pq).replace("\\", "/")

    def _load() -> dict[str, Any]:
        series = _duck_query(
            f"""
            SELECT
                f.date::DATE::VARCHAR AS date,
                f.total_flights::BIGINT AS total_flights,
                f.day_of_week,
                f.is_weekend,
                f.lag_7d,
                f.lag_14d,
                f.rolling_7d_mean,
                t.predicted_flights,
                t.error
            FROM read_parquet('{feat_str}') f
            LEFT JOIN read_parquet('{test_str}') t
                ON f.date::DATE = t.date::DATE
            ORDER BY f.date::DATE
            """
        )
        test_comparison = _duck_query(
            f"""
            SELECT
                date::DATE::VARCHAR AS date,
                total_flights::BIGINT AS actual_flights,
                predicted_flights::BIGINT AS predicted_flights,
                error::BIGINT AS error
            FROM read_parquet('{test_str}')
            ORDER BY date::DATE
            """
        )
        peak_days = _duck_query(
            f"""
            SELECT
                date::DATE::VARCHAR AS date,
                total_flights::BIGINT AS total_flights,
                day_of_week,
                is_weekend
            FROM read_parquet('{feat_str}')
            ORDER BY total_flights DESC
            LIMIT 7
            """
        )
        weekday_vs_weekend = _duck_query(
            f"""
            SELECT
                CASE WHEN is_weekend = 1 THEN 'Week-end' ELSE 'Semaine' END AS period_type,
                COUNT(*)::BIGINT AS days_count,
                ROUND(AVG(total_flights), 0)::BIGINT AS avg_daily_flights,
                MIN(total_flights)::BIGINT AS min_daily_flights,
                MAX(total_flights)::BIGINT AS max_daily_flights
            FROM read_parquet('{feat_str}')
            GROUP BY is_weekend
            ORDER BY is_weekend
            """
        )
        by_dow = _duck_query(
            f"""
            SELECT
                day_of_week,
                CASE day_of_week
                    WHEN 0 THEN 'Lundi'
                    WHEN 1 THEN 'Mardi'
                    WHEN 2 THEN 'Mercredi'
                    WHEN 3 THEN 'Jeudi'
                    WHEN 4 THEN 'Vendredi'
                    WHEN 5 THEN 'Samedi'
                    ELSE 'Dimanche'
                END AS day_name,
                ROUND(AVG(total_flights), 0)::BIGINT AS avg_flights
            FROM read_parquet('{feat_str}')
            GROUP BY day_of_week
            ORDER BY day_of_week
            """
        )
        return {
            "series": series,
            "test_comparison": test_comparison,
            "peak_days": peak_days,
            "weekday_vs_weekend": weekday_vs_weekend,
            "by_day_of_week": by_dow,
        }

    data = cached("ml_forecast_overview", 300, _load)
    return {
        "available": True,
        "stats": stats,
        **data,
        "limitations_note": (
            "Le modèle Ridge (alpha=1.0) est entraîné sur les données réellement disponibles (30 jours de septembre 2026 ; "
            "16 jours exploitables après calcul des lags à 7 et 14 jours : 12 jours d'entraînement et 4 jours de test). "
            "Les valeurs prédites affichées concernent uniquement la fenêtre de test réelle (27 au 30 septembre 2026) ; "
            "aucune prédiction future fictive n'est extrapolée."
        ),
    }


def get_perturbations_summary() -> dict[str, Any]:
    """Return real operational perturbation indicators computed from DuckDB fact_flights."""

    def _load() -> dict[str, Any]:
        counts = query_one(
            """
            SELECT
                COUNT(*)::BIGINT AS total_flights,
                COUNT(*) FILTER (WHERE is_short_fragment)::BIGINT AS short_fragments,
                COUNT(*) FILTER (WHERE is_long_outlier)::BIGINT AS long_outliers_24h,
                COUNT(*) FILTER (WHERE taxi_out_min > 30)::BIGINT AS taxi_out_over_30_min,
                COUNT(*) FILTER (WHERE taxi_in_min > 20)::BIGINT AS taxi_in_over_20_min,
                ROUND(COUNT(*) FILTER (WHERE is_short_fragment) * 100.0 / NULLIF(COUNT(*), 0), 2) AS pct_short_fragments,
                ROUND(COUNT(*) FILTER (WHERE is_long_outlier) * 100.0 / NULLIF(COUNT(*), 0), 3) AS pct_long_outliers,
                ROUND(MAX(observed_duration_min) FILTER (WHERE is_long_outlier), 1) AS max_outlier_duration_min,
                ROUND(MAX(taxi_out_min) FILTER (WHERE taxi_out_min > 30), 1) AS max_taxi_out_min
            FROM main.fact_flights
            """
        )
        by_day = query_all(
            """
            SELECT
                d.full_date::VARCHAR AS date,
                COUNT(*) FILTER (WHERE f.is_short_fragment)::BIGINT AS short_fragments,
                COUNT(*) FILTER (WHERE f.is_long_outlier)::BIGINT AS long_outliers_24h,
                COUNT(*) FILTER (WHERE f.taxi_out_min > 30)::BIGINT AS taxi_out_over_30_min,
                COUNT(*) FILTER (WHERE f.taxi_in_min > 20)::BIGINT AS taxi_in_over_20_min
            FROM main.fact_flights f
            JOIN main.dim_date d ON f.date_key = d.date_key
            GROUP BY d.full_date
            ORDER BY d.full_date
            """
        )
        top_taxi_out_airports = query_all(
            """
            SELECT
                a.airport_code,
                a.airport_name,
                a.country,
                COUNT(*) FILTER (WHERE f.taxi_out_min > 30)::BIGINT AS long_taxi_out_count,
                ROUND(AVG(f.taxi_out_min) FILTER (WHERE f.taxi_out_min > 30), 1) AS avg_long_taxi_out_min
            FROM main.fact_flights f
            JOIN main.dim_airport a ON f.departure_airport_key = a.airport_key
            WHERE f.taxi_out_min > 30
            GROUP BY a.airport_code, a.airport_name, a.country
            ORDER BY long_taxi_out_count DESC
            LIMIT 10
            """
        )
        top_long_flights = query_all(
            """
            SELECT
                f.flight_id,
                COALESCE(NULLIF(f.callsign, ''), '—') AS callsign,
                dep.airport_code AS depart,
                arr.airport_code AS arrivee,
                ROUND(f.observed_duration_min, 1) AS observed_duration_min,
                ROUND(f.observed_duration_min / 60.0, 1) AS observed_duration_hours
            FROM main.fact_flights f
            LEFT JOIN main.dim_airport dep ON f.departure_airport_key = dep.airport_key
            LEFT JOIN main.dim_airport arr ON f.arrival_airport_key = arr.airport_key
            WHERE f.is_long_outlier = TRUE
            ORDER BY f.observed_duration_min DESC
            LIMIT 15
            """
        )
        return {
            "indicators": counts,
            "by_day": by_day,
            "top_taxi_out_airports": top_taxi_out_airports,
            "top_long_flights": top_long_flights,
        }

    return cached("ml_perturbations_summary", 300, _load)
