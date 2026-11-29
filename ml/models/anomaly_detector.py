"""
ml/models/anomaly_detector.py
Détection d'anomalies opérationnelles sur les vols OPDI.
Algorithme : Isolation Forest (sklearn)
"""

from __future__ import annotations

import json
import logging
import pickle
from pathlib import Path

import duckdb
import numpy as np

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ML_DATA_PATH = PROJECT_ROOT / "ml" / "data"
ML_MODELS_PATH = PROJECT_ROOT / "ml" / "saved_models"
ML_MODELS_PATH.mkdir(parents=True, exist_ok=True)
ML_RESULTS_PATH = PROJECT_ROOT / "ml" / "results"
ML_RESULTS_PATH.mkdir(parents=True, exist_ok=True)


FEATURE_COLS = [
    "taxi_out_min",
    "taxi_in_min",
    "airborne_v2_min",
    "observed_duration_min",
    "level_segment_count",
    "runway_time_in_use_min",
    "distance_nm",
]

# Paramètres Isolation Forest
IF_PARAMS = {
    "n_estimators": 200,
    "max_samples": "auto",
    "contamination": 0.05,  # 5% de vols supposés anomalies
    "random_state": 42,
    "n_jobs": -1,
}


def load_features() -> "pd.DataFrame":
    """Charge la matrice de features depuis le Parquet."""
    features_path = ML_DATA_PATH / "anomaly_features.parquet"
    if not features_path.exists():
        raise FileNotFoundError(
            f"Features non trouvées : {features_path}\n"
            "Exécutez d'abord : python ml/preprocessing/feature_engineering.py"
        )
    con = duckdb.connect()
    df = con.execute(f"SELECT * FROM read_parquet('{features_path}')").df()
    con.close()
    logger.info(f"Features chargées : {df.shape[0]:,} lignes × {df.shape[1]} colonnes")
    return df


def train_isolation_forest(df: "pd.DataFrame") -> tuple:
    """
    Entraîne un Isolation Forest sur les features opérationnelles.

    Retourne : (model, X_scaled, scaler)
    """
    try:
        from sklearn.ensemble import IsolationForest
        from sklearn.preprocessing import RobustScaler
    except ImportError:
        raise ImportError("sklearn requis : pip install scikit-learn")

    # Sélection et nettoyage des features
    X = df[FEATURE_COLS].copy()
    # Supprimer les lignes avec trop de NaN résiduels (ne devrait pas arriver après imputation)
    X = X.dropna()
    logger.info(f"Matrice d'entraînement : {X.shape[0]:,} × {X.shape[1]}")

    # Mise à l'échelle robuste (insensible aux outliers)
    scaler = RobustScaler()
    X_scaled = scaler.fit_transform(X)

    # Entraînement Isolation Forest
    model = IsolationForest(**IF_PARAMS)
    model.fit(X_scaled)
    logger.info("Isolation Forest entraîné.")

    return model, X_scaled, scaler, X.index


def predict_anomalies(
    model,
    X_scaled: "np.ndarray",
    df: "pd.DataFrame",
    original_index: "pd.Index",
) -> "pd.DataFrame":
    """
    Prédit les anomalies et retourne un DataFrame enrichi.

    Colonnes ajoutées :
    - anomaly_score : Score d'anomalie (plus négatif = plus anormal)
    - is_anomaly    : True si le vol est classé anomalie (score < seuil)
    """
    scores = model.decision_function(X_scaled)   # score : négatif = anormal
    labels = model.predict(X_scaled)              # -1 = anomalie, 1 = normal

    result_df = df.loc[original_index].copy()
    result_df["anomaly_score"] = scores
    result_df["is_anomaly"] = labels == -1

    n_anomalies = result_df["is_anomaly"].sum()
    pct_anomalies = n_anomalies / len(result_df) * 100
    logger.info(f"Anomalies détectées : {n_anomalies:,} ({pct_anomalies:.1f}%)")

    return result_df


def save_results(result_df: "pd.DataFrame", model, scaler) -> dict:
    """Sauvegarde le modèle, le scaler et les résultats."""
    # Modèle + scaler
    model_path = ML_MODELS_PATH / "isolation_forest.pkl"
    with open(model_path, "wb") as f:
        pickle.dump({"model": model, "scaler": scaler, "features": FEATURE_COLS}, f)
    logger.info(f"Modèle sauvegardé : {model_path}")

    # Résultats anomalies (vols flaggés uniquement)
    anomalies = result_df[result_df["is_anomaly"]].sort_values("anomaly_score")
    out_parquet = ML_RESULTS_PATH / "anomalies_detected.parquet"
    con = duckdb.connect()
    con.execute(f"COPY (SELECT * FROM anomalies) TO '{out_parquet}' (FORMAT PARQUET)")
    con.close()
    logger.info(f"Anomalies exportées : {out_parquet} ({len(anomalies):,} lignes)")

    # Métriques
    stats = {
        "total_flights_analyzed": len(result_df),
        "anomalies_detected": int(result_df["is_anomaly"].sum()),
        "anomaly_rate_pct": round(result_df["is_anomaly"].mean() * 100, 2),
        "contamination_param": IF_PARAMS["contamination"],
        "n_estimators": IF_PARAMS["n_estimators"],
        "features_used": FEATURE_COLS,
        "anomaly_score_min": float(result_df["anomaly_score"].min()),
        "anomaly_score_max": float(result_df["anomaly_score"].max()),
        "anomaly_score_mean": float(result_df["anomaly_score"].mean()),
        "top_anomaly_flight_ids": anomalies["flight_id"].head(10).tolist(),
    }
    stats_path = ML_RESULTS_PATH / "anomaly_detection_stats.json"
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2, default=str)
    logger.info(f"Statistiques : {stats_path}")

    return stats


def run_anomaly_detection() -> dict:
    """Pipeline complet de détection d'anomalies."""
    logger.info("=== Détection d'anomalies — Isolation Forest ===")

    df = load_features()
    model, X_scaled, scaler, original_index = train_isolation_forest(df)
    result_df = predict_anomalies(model, X_scaled, df, original_index)
    stats = save_results(result_df, model, scaler)

    logger.info("\n--- Résumé ---")
    for k, v in stats.items():
        if not isinstance(v, list):
            logger.info(f"  {k}: {v}")

    return stats


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s — %(message)s")
    # Prérequis : exécuter d'abord feature_engineering.py
    stats = run_anomaly_detection()
    print(f"\n✅ Détection terminée : {stats['anomalies_detected']:,} anomalies détectées "
          f"({stats['anomaly_rate_pct']}% des vols analysés)")
