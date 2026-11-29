"""
ml/preprocessing/feature_engineering.py
Ingénierie des variables pour la détection d'anomalies et la prévision de trafic.
Source : data/processed/business_ready/fact_flights_business_ready.parquet
"""

from __future__ import annotations

import logging
from pathlib import Path

import duckdb
import numpy as np

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BUSINESS_READY_PATH = PROJECT_ROOT / "data" / "processed" / "business_ready"
ML_DATA_PATH = PROJECT_ROOT / "ml" / "data"
ML_DATA_PATH.mkdir(parents=True, exist_ok=True)


def build_anomaly_features(output_path: Path | None = None) -> Path:
    """
    Construit la matrice de features pour la détection d'anomalies (Isolation Forest).

    Features retenues :
    - taxi_out_min         : Temps de roulage départ (min)
    - taxi_in_min          : Temps de roulage arrivée (min)
    - airborne_v2_min      : Durée de vol FL50-FL50 (min)
    - observed_duration_min: Durée totale observée (min)
    - level_segment_count  : Nombre de segments de niveau en croisière
    - runway_time_in_use_s : Durée d'occupation de piste (s)

    Seuls les vols valides avec au moins 3 features non-NULL sont conservés.
    Les valeurs manquantes sont imputées par la médiane de la colonne.
    """
    if output_path is None:
        output_path = ML_DATA_PATH / "anomaly_features.parquet"

    logger.info("Construction des features pour la détection d'anomalies...")

    con = duckdb.connect()
    query = f"""
    SELECT
        flight_id                                                       AS flight_id,
        dof,
        adep,
        ades,
        icao_operator,
        typecode,
        observed_duration_min,
        taxi_out_min,
        taxi_in_min,
        airborne_v2_min,
        COALESCE(level_segment_count, 0)                         AS level_segment_count,
        COALESCE(runway_time_in_use_s / 60.0, 0)                AS runway_time_in_use_min,
        COALESCE(max_distance_flown_nm, 0)                      AS distance_nm,
        -- Ratio taxi / durée vol (indicateur d'efficacité)
        CASE
            WHEN airborne_v2_min > 0 AND taxi_out_min IS NOT NULL
            THEN ROUND(taxi_out_min / airborne_v2_min, 4)
            ELSE NULL
        END                                                      AS ratio_taxi_out_vol,
        -- Nombre de features non-NULL (indicateur de couverture)
        (CASE WHEN taxi_out_min      IS NOT NULL THEN 1 ELSE 0 END +
         CASE WHEN taxi_in_min       IS NOT NULL THEN 1 ELSE 0 END +
         CASE WHEN airborne_v2_min   IS NOT NULL THEN 1 ELSE 0 END +
         CASE WHEN observed_duration_min IS NOT NULL THEN 1 ELSE 0 END)
                                                                 AS n_features_non_null
    FROM read_parquet('{BUSINESS_READY_PATH}/fact_flights_business_ready.parquet')
    WHERE NOT is_short_fragment
      AND NOT is_long_outlier
    """

    df = con.execute(query).df()
    con.close()

    # Filtrer : au moins 2 features numériques non-NULL
    df_filtered = df[df["n_features_non_null"] >= 2].copy()
    logger.info(f"Vols retenus pour l'anomalie : {len(df_filtered):,} / {len(df):,}")

    # Imputation médiane pour les colonnes numériques
    num_cols = [
        "taxi_out_min", "taxi_in_min", "airborne_v2_min",
        "observed_duration_min", "level_segment_count",
        "runway_time_in_use_min", "distance_nm", "ratio_taxi_out_vol"
    ]
    for col in num_cols:
        median_val = df_filtered[col].median()
        df_filtered[col] = df_filtered[col].fillna(median_val)

    # Export Parquet
    con2 = duckdb.connect()
    con2.execute(f"COPY (SELECT * FROM df_filtered) TO '{output_path}' (FORMAT PARQUET)")
    con2.close()

    logger.info(f"Features anomalie exportées : {output_path} ({len(df_filtered):,} lignes)")
    return output_path


def build_traffic_features(output_path: Path | None = None) -> Path:
    """
    Construit la série temporelle quotidienne pour la prévision de trafic.

    Features :
    - date              : Date (YYYY-MM-DD)
    - total_flights     : Nombre de vols valides
    - day_of_week       : Jour de la semaine (0=Lun, 6=Dim)
    - month             : Mois
    - is_weekend        : Indicateur week-end
    - lag_7d            : Vols J-7
    - lag_14d           : Vols J-14
    - rolling_7d_mean   : Moyenne mobile 7 jours
    """
    if output_path is None:
        output_path = ML_DATA_PATH / "traffic_features.parquet"

    logger.info("Construction des features pour la prévision de trafic...")

    con = duckdb.connect()
    df = con.execute(f"""
    SELECT
        dof::DATE                                                AS date,
        COUNT(*)                                                 AS total_flights
    FROM read_parquet('{BUSINESS_READY_PATH}/fact_flights_business_ready.parquet')
    WHERE NOT is_short_fragment AND NOT is_long_outlier
      AND dof IS NOT NULL
    GROUP BY dof::DATE
    ORDER BY dof::DATE
    """).df()
    con.close()

    # Feature engineering temporel
    df["day_of_week"] = df["date"].dt.dayofweek
    df["month"] = df["date"].dt.month
    df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)
    df["lag_7d"] = df["total_flights"].shift(7)
    df["lag_14d"] = df["total_flights"].shift(14)
    df["rolling_7d_mean"] = df["total_flights"].rolling(7, min_periods=1).mean().round(1)

    # Export
    con2 = duckdb.connect()
    con2.execute(f"COPY (SELECT * FROM df) TO '{output_path}' (FORMAT PARQUET)")
    con2.close()

    logger.info(f"Features trafic exportées : {output_path} ({len(df)} jours)")
    return output_path


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s — %(message)s")
    p1 = build_anomaly_features()
    p2 = build_traffic_features()
    print(f"\nFeatures prêtes :\n  Anomalie : {p1}\n  Trafic   : {p2}")
