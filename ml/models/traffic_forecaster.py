"""
ml/models/traffic_forecaster.py
Prévision du trafic aérien quotidien — Régression Ridge avec features temporelles.
(Alternative légère à Prophet/SARIMA, sans dépendance externe lourde)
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
ML_RESULTS_PATH = PROJECT_ROOT / "ml" / "results"
ML_MODELS_PATH.mkdir(parents=True, exist_ok=True)
ML_RESULTS_PATH.mkdir(parents=True, exist_ok=True)


def load_traffic_features() -> "pd.DataFrame":
    """Charge la série temporelle de trafic."""
    features_path = ML_DATA_PATH / "traffic_features.parquet"
    if not features_path.exists():
        raise FileNotFoundError(
            f"Features trafic non trouvées : {features_path}\n"
            "Exécutez d'abord : python ml/preprocessing/feature_engineering.py"
        )
    con = duckdb.connect()
    df = con.execute(f"SELECT * FROM read_parquet('{features_path}') ORDER BY date").df()
    con.close()
    logger.info(f"Série temporelle chargée : {len(df)} jours")
    return df


def train_ridge_forecaster(df: "pd.DataFrame") -> dict:
    """
    Entraîne un modèle Ridge sur les features temporelles.

    Stratégie :
    - 80% des jours pour l'entraînement, 20% pour le test (split temporel)
    - Features : day_of_week, month, is_weekend, lag_7d, lag_14d, rolling_7d_mean
    - Cible : total_flights
    """
    try:
        from sklearn.linear_model import Ridge
        from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
        from sklearn.preprocessing import StandardScaler
    except ImportError:
        raise ImportError("sklearn requis : pip install scikit-learn")

    feature_cols = ["day_of_week", "month", "is_weekend", "lag_7d", "lag_14d", "rolling_7d_mean"]

    # Supprimer les lignes avec NaN (dues aux lags)
    df_clean = df.dropna(subset=feature_cols + ["total_flights"]).copy()
    logger.info(f"Jours disponibles après suppression des NaN de lag : {len(df_clean)}")

    if len(df_clean) < 10:
        raise ValueError(
            f"Pas assez de données pour entraîner le modèle ({len(df_clean)} jours). "
            "Téléchargez au moins 3 mois de données OPDI."
        )

    # Split temporel (pas de shuffle — série temporelle)
    split_idx = int(len(df_clean) * 0.8)
    train = df_clean.iloc[:split_idx]
    test  = df_clean.iloc[split_idx:]

    X_train = train[feature_cols].values
    y_train = train["total_flights"].values
    X_test  = test[feature_cols].values
    y_test  = test["total_flights"].values

    # Mise à l'échelle
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s  = scaler.transform(X_test)

    # Entraînement Ridge
    model = Ridge(alpha=1.0)
    model.fit(X_train_s, y_train)

    # Prédictions & métriques
    y_pred = model.predict(X_test_s)
    y_pred_clipped = np.maximum(y_pred, 0).round().astype(int)

    mae  = mean_absolute_error(y_test, y_pred)
    rmse = np.sqrt(mean_squared_error(y_test, y_pred))
    r2   = r2_score(y_test, y_pred)
    mape = np.mean(np.abs((y_test - y_pred) / np.maximum(y_test, 1))) * 100

    logger.info(f"Métriques de test — MAE: {mae:.0f} vols | RMSE: {rmse:.0f} | R²: {r2:.3f} | MAPE: {mape:.1f}%")

    # Sauvegarde
    model_path = ML_MODELS_PATH / "traffic_forecaster.pkl"
    with open(model_path, "wb") as f:
        pickle.dump({"model": model, "scaler": scaler, "features": feature_cols}, f)

    # Export des prédictions sur la période de test
    test_results = test[["date", "total_flights"]].copy()
    test_results["predicted_flights"] = y_pred_clipped
    test_results["error"] = (y_test - y_pred).round(0).astype(int)

    out_path = ML_RESULTS_PATH / "traffic_forecast_test.parquet"
    con = duckdb.connect()
    con.execute(f"COPY (SELECT * FROM test_results) TO '{out_path}' (FORMAT PARQUET)")
    con.close()

    stats = {
        "train_days": len(train),
        "test_days": len(test),
        "features": feature_cols,
        "model": "Ridge(alpha=1.0)",
        "mae_flights": round(mae, 1),
        "rmse_flights": round(rmse, 1),
        "r2_score": round(r2, 4),
        "mape_pct": round(mape, 2),
        "y_test_mean": round(float(y_test.mean()), 0),
    }

    stats_path = ML_RESULTS_PATH / "traffic_forecast_stats.json"
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    logger.info(f"Modèle sauvegardé : {model_path}")
    logger.info(f"Prédictions test : {out_path}")
    logger.info(f"Statistiques : {stats_path}")

    return stats


def run_traffic_forecasting() -> dict:
    """Pipeline complet de prévision de trafic."""
    logger.info("=== Prévision de trafic — Ridge Regression ===")
    df = load_traffic_features()
    stats = train_ridge_forecaster(df)
    logger.info("\n--- Résumé ---")
    for k, v in stats.items():
        logger.info(f"  {k}: {v}")
    return stats


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s — %(message)s")
    stats = run_traffic_forecasting()
    print(f"\n✅ Prévision terminée — R²={stats['r2_score']}, MAE={stats['mae_flights']} vols/jour")
