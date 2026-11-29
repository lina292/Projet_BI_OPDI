"""
DAG Phase 6 — Ingestion & Normalisation OPDI
Orchestration : extraction → normalisation → nettoyage des données OPDI.
Airflow 2.8+ (compatible Airflow standalone sur Windows avec Python 3.12)
"""

from __future__ import annotations

import sys
import os
from datetime import datetime, timedelta
from pathlib import Path

# Ajout du répertoire racine du projet au PYTHONPATH
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.bash import BashOperator
from airflow.utils.dates import days_ago

# ---------------------------------------------------------------------------
# Paramètres par défaut
# ---------------------------------------------------------------------------
DEFAULT_ARGS = {
    "owner": "opdi_bi_team",
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "execution_timeout": timedelta(hours=2),
}

# ---------------------------------------------------------------------------
# Fonctions des tâches
# ---------------------------------------------------------------------------


def task_generate_urls(**context):
    """Génère et logue les URLs OPDI pour l'année/mois cible."""
    from ingestion.download import generate_opdi_urls

    target_year = context["params"].get("target_year", 2026)
    target_month = context["params"].get("target_month", 9)

    urls = generate_opdi_urls(year=target_year, month=target_month)
    context["ti"].xcom_push(key="opdi_urls", value=urls)
    print(f"[INFO] {len(urls)} URLs générées pour {target_year}-{target_month:02d}")
    return urls


def task_download_flight_list(**context):
    """Télécharge le fichier flight_list mensuel."""
    from ingestion.extract import download_opdi_file
    from configuration.settings import Settings

    cfg = Settings()
    target_year = context["params"].get("target_year", 2026)
    target_month = context["params"].get("target_month", 9)

    filename = f"flight_list_{target_year}{target_month:02d}.parquet"
    url = f"{cfg.OPDI_BASE_URL}/flight_list/{filename}"
    dest = cfg.RAW_DATA_PATH / filename

    if dest.exists():
        print(f"[SKIP] {filename} déjà présent")
        return str(dest)

    result = download_opdi_file(url=url, destination=dest)
    print(f"[OK] Téléchargé : {result}")
    return str(result)


def task_normalize_schema(**context):
    """Normalise le schéma de tous les fichiers Parquet téléchargés."""
    from ingestion.schema_normalizer import normalize_all_raw_files
    from configuration.settings import Settings

    cfg = Settings()
    stats = normalize_all_raw_files(
        raw_dir=cfg.RAW_DATA_PATH,
        staging_dir=cfg.STAGING_PATH / "normalized",
    )
    print(f"[OK] Normalisation : {stats}")
    context["ti"].xcom_push(key="normalize_stats", value=stats)
    return stats


def task_validate_schema(**context):
    """Valide le schéma normalisé (10 règles)."""
    from ingestion.validation import validate_all_files
    from configuration.settings import Settings

    cfg = Settings()
    results = validate_all_files(staging_dir=cfg.STAGING_PATH / "normalized")
    failures = [r for r in results if not r.get("passed", False)]
    if failures:
        raise ValueError(f"Validation échouée : {failures}")
    print(f"[OK] Toutes les validations passent ({len(results)} fichiers)")
    return results


def task_clean_data(**context):
    """Applique les règles de nettoyage RG-01 à RG-05."""
    from transformations.cleaning.cleaner import clean_all_staging_files
    from configuration.settings import Settings

    cfg = Settings()
    stats = clean_all_staging_files(
        normalized_dir=cfg.STAGING_PATH / "normalized",
        cleaned_dir=cfg.STAGING_PATH / "cleaned",
    )
    print(f"[OK] Nettoyage terminé : {stats}")
    return stats


# ---------------------------------------------------------------------------
# Définition du DAG
# ---------------------------------------------------------------------------
with DAG(
    dag_id="opdi_ingestion_pipeline",
    description="Pipeline d'ingestion OPDI : téléchargement, normalisation, validation, nettoyage",
    schedule_interval="@monthly",
    start_date=days_ago(1),
    catchup=False,
    default_args=DEFAULT_ARGS,
    params={
        "target_year": 2026,
        "target_month": 9,
    },
    tags=["opdi", "ingestion", "etl", "phase-6"],
    doc_md="""
# DAG — Ingestion OPDI

## Objectif
Télécharger et préparer les données OPDI (Open Performance Data Initiative)
de l'Open Sky Network / EUROCONTROL pour l'analyse BI.

## Pipeline
1. **generate_urls** : Génère les URLs OPDI pour le mois cible
2. **download_flight_list** : Télécharge le fichier flight_list mensuel
3. **normalize_schema** : Normalise les colonnes (flt_id→callsign, type→event_type…)
4. **validate_schema** : Vérifie les 10 règles de validation de schéma
5. **clean_data** : Applique les règles RG-01 à RG-05

## Fréquence
Mensuelle (les fichiers OPDI flight_list sont publiés par mois).

## Paramètres
- `target_year` (int) : Année cible (défaut : 2026)
- `target_month` (int) : Mois cible (défaut : 9)
    """,
) as dag:

    t1_generate_urls = PythonOperator(
        task_id="generate_urls",
        python_callable=task_generate_urls,
        doc_md="Génère les URLs OPDI pour le lot mensuel cible.",
    )

    t2_download = PythonOperator(
        task_id="download_flight_list",
        python_callable=task_download_flight_list,
        doc_md="Télécharge le fichier flight_list Parquet depuis OPDI.",
    )

    t3_normalize = PythonOperator(
        task_id="normalize_schema",
        python_callable=task_normalize_schema,
        doc_md="Normalise le schéma (gestion de la dérive de schéma 2022/2026).",
    )

    t4_validate = PythonOperator(
        task_id="validate_schema",
        python_callable=task_validate_schema,
        doc_md="Vérifie les colonnes, types et contraintes de base.",
    )

    t5_clean = PythonOperator(
        task_id="clean_data",
        python_callable=task_clean_data,
        doc_md="Applique les règles de nettoyage RG-01 (durée) à RG-05 (NULL critique).",
    )

    # Dépendances linéaires
    t1_generate_urls >> t2_download >> t3_normalize >> t4_validate >> t5_clean
