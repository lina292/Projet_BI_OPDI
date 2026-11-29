"""
ml/evaluation/evaluate.py
Rapport d'évaluation complet des modèles ML (anomalie + prévision trafic).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import duckdb

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ML_RESULTS_PATH = PROJECT_ROOT / "ml" / "results"
ML_REPORT_PATH = PROJECT_ROOT / "ml" / "results" / "evaluation_report.md"


def load_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def evaluate_anomaly_detection() -> dict:
    """Charge et résume les résultats de détection d'anomalies."""
    stats_path = ML_RESULTS_PATH / "anomaly_detection_stats.json"
    if not stats_path.exists():
        return {"status": "non exécuté — lancez ml/models/anomaly_detector.py"}
    return load_json(stats_path)


def evaluate_traffic_forecast() -> dict:
    """Charge et résume les résultats de prévision de trafic."""
    stats_path = ML_RESULTS_PATH / "traffic_forecast_stats.json"
    if not stats_path.exists():
        return {"status": "non exécuté — lancez ml/models/traffic_forecaster.py"}
    return load_json(stats_path)


def analyze_top_anomalies() -> str:
    """Analyse les caractéristiques des vols classés anomalies."""
    anomalies_path = ML_RESULTS_PATH / "anomalies_detected.parquet"
    if not anomalies_path.exists():
        return "Fichier anomalies_detected.parquet non trouvé."

    con = duckdb.connect()
    summary = con.execute(f"""
    SELECT
        COUNT(*)                                         AS n_anomalies,
        ROUND(AVG(taxi_out_min), 1)                      AS avg_taxi_out,
        ROUND(AVG(taxi_in_min), 1)                       AS avg_taxi_in,
        ROUND(AVG(airborne_v2_min), 1)                   AS avg_airborne_v2,
        ROUND(AVG(observed_duration_min), 1)             AS avg_observed_duration,
        ROUND(AVG(anomaly_score), 4)                     AS avg_anomaly_score,
        MIN(anomaly_score)                               AS min_score,
        MAX(anomaly_score)                               AS max_score,
        COUNT(*) FILTER (WHERE taxi_out_min > 60)        AS vols_taxi_out_1h_plus,
        COUNT(*) FILTER (WHERE airborne_v2_min > 600)    AS vols_vol_10h_plus
    FROM read_parquet('{anomalies_path}')
    """).fetchone()
    con.close()

    return (
        f"- Vols anomalies : {summary[0]:,}\n"
        f"- Taxi-out moyen : {summary[1]} min | Taxi-in : {summary[2]} min\n"
        f"- Airborne V2 moyen : {summary[3]} min\n"
        f"- Durée observée moyenne : {summary[4]} min\n"
        f"- Score anomalie moyen : {summary[5]} (min: {summary[7]:.4f}, max: {summary[8]:.4f})\n"
        f"- Vols taxi-out > 1h : {summary[8]}\n"
        f"- Vols vol > 10h : {summary[9]}"
    )


def generate_report() -> Path:
    """Génère un rapport Markdown complet."""
    anomaly_stats = evaluate_anomaly_detection()
    forecast_stats = evaluate_traffic_forecast()
    top_anomalies_txt = analyze_top_anomalies()

    report = f"""# Rapport d'évaluation ML — Projet BI Aéronautique OPDI

Généré automatiquement par `ml/evaluation/evaluate.py`

---

## 1. Détection d'anomalies — Isolation Forest

### Paramètres du modèle
- **Algorithme** : Isolation Forest (scikit-learn)
- **Nombre d'arbres** : {anomaly_stats.get('n_estimators', 'N/A')}
- **Taux de contamination** : {anomaly_stats.get('contamination_param', 'N/A')} (5% supposé)
- **Features utilisées** : {', '.join(anomaly_stats.get('features_used', []))}

### Résultats
| Métrique | Valeur |
|---------|--------|
| Vols analysés | {anomaly_stats.get('total_flights_analyzed', 'N/A'):,} |
| Anomalies détectées | {anomaly_stats.get('anomalies_detected', 'N/A'):,} |
| Taux d'anomalie | {anomaly_stats.get('anomaly_rate_pct', 'N/A')}% |
| Score moyen | {anomaly_stats.get('anomaly_score_mean', 'N/A')} |

### Profil des anomalies détectées
{top_anomalies_txt}

### Interprétation
L'Isolation Forest identifie les vols présentant des valeurs inhabituelles sur une ou plusieurs
dimensions opérationnelles (taxi-out, taxi-in, durée de vol, occupation de piste).
Un score d'anomalie très négatif signale un vol fortement atypique par rapport au comportement
médian de la flotte sur la période 2026-09.

> **Limite** : OPDI v0.0.2 ne contient pas d'horaires prévisionnels. Les "anomalies" détectées
> sont des outliers statistiques sur les temps mesurés, pas des retards par rapport à des plans
> de vol. Ces résultats doivent être interprétés comme des signaux d'investigation, pas des
> confirmations de perturbations.

---

## 2. Prévision de trafic — Ridge Regression

### Paramètres du modèle
- **Algorithme** : Ridge Regression (alpha=1.0, scikit-learn)
- **Features** : {', '.join(forecast_stats.get('features', []))}
- **Split** : 80% entraînement / 20% test (split temporel)

### Métriques de test
| Métrique | Valeur | Interprétation |
|---------|--------|---------------|
| MAE | {forecast_stats.get('mae_flights', 'N/A')} vols/jour | Erreur absolue moyenne |
| RMSE | {forecast_stats.get('rmse_flights', 'N/A')} vols/jour | Pénalise les grandes erreurs |
| R² | {forecast_stats.get('r2_score', 'N/A')} | Part de variance expliquée |
| MAPE | {forecast_stats.get('mape_pct', 'N/A')}% | Erreur relative moyenne |
| Jours d'entraînement | {forecast_stats.get('train_days', 'N/A')} | — |
| Jours de test | {forecast_stats.get('test_days', 'N/A')} | — |

### Interprétation
Le modèle Ridge capture les patterns hebdomadaires (day_of_week, is_weekend) et les tendances
court terme (lag_7d, lag_14d, rolling_7d_mean). Avec un seul mois de données (2026-09),
la période de test est courte ; un R² > 0.5 indiquerait une capacité prédictive correcte sur
cette période.

> **Recommandation** : Télécharger au moins 6-12 mois de données OPDI pour obtenir des métriques
> de validation robustes et capturer les saisonnalités annuelles.

---

## 3. Conclusion et perspectives

| Modèle | Statut | Prochaines étapes |
|--------|--------|-------------------|
| Isolation Forest | ✅ Entraîné | Intégrer dans le pipeline Airflow ; afficher dans Power BI |
| Ridge Regression | ✅ Entraîné | Tester Prophet/SARIMA avec plus de données historiques |
| Clustering routes | 🔄 À faire | K-Means sur distance + durée pour segmenter les routes |
| Classification opérateur | 🔄 À faire | Profil comportemental par compagnie |

"""

    ML_REPORT_PATH.write_text(report, encoding="utf-8")
    logger.info(f"Rapport généré : {ML_REPORT_PATH}")
    return ML_REPORT_PATH


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s — %(message)s")
    path = generate_report()
    print(f"✅ Rapport disponible : {path}")
