"""
DAG Phase 6 — Transformation & Construction du Data Warehouse
Orchestration : transformation métier → construction du Star Schema DuckDB → export Power BI.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.bash import BashOperator
from airflow.utils.dates import days_ago

DEFAULT_ARGS = {
    "owner": "opdi_bi_team",
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=10),
    "execution_timeout": timedelta(hours=4),
}


def task_business_transform(**context):
    """Calcule les KPI de base (taxi_out, taxi_in, airborne) sur les données nettoyées."""
    from transformations.processing.business_transformer import run_business_transform
    from configuration.settings import Settings

    cfg = Settings()
    result = run_business_transform(
        cleaned_dir=cfg.STAGING_PATH / "cleaned",
        output_dir=cfg.PROCESSED_PATH / "business_ready",
    )
    print(f"[OK] Transformation métier : {result}")
    return result


def task_build_warehouse(**context):
    """Construit le Star Schema DuckDB (dimensions + faits)."""
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "warehouse/build_warehouse.py"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=600,
    )
    if result.returncode != 0:
        raise RuntimeError(f"build_warehouse.py failed:\n{result.stderr}")
    print(result.stdout)
    return "Warehouse built"


def task_run_dbt(**context):
    """Exécute les modèles dbt (staging → intermediate → marts)."""
    import subprocess

    dbt_exe = str(PROJECT_ROOT / ".venv" / "Scripts" / "dbt")
    result = subprocess.run(
        [dbt_exe, "run",
         "--profiles-dir", "dbt_project",
         "--project-dir", "dbt_project"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=600,
    )
    if result.returncode != 0:
        raise RuntimeError(f"dbt run failed:\n{result.stderr}\n{result.stdout}")
    print(result.stdout)
    return "dbt models OK"


def task_dbt_test(**context):
    """Lance les tests dbt (19 PASS attendus, 2 WARN tolérés)."""
    import subprocess

    dbt_exe = str(PROJECT_ROOT / ".venv" / "Scripts" / "dbt")
    result = subprocess.run(
        [dbt_exe, "test",
         "--profiles-dir", "dbt_project",
         "--project-dir", "dbt_project"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=300,
    )
    # Exit code 0 = OK/WARN ; code 1 = ERROR
    if result.returncode not in (0,):
        raise RuntimeError(f"dbt test ERROR:\n{result.stdout}")
    print(result.stdout[-2000:])
    return "dbt tests OK"


def task_validate_warehouse(**context):
    """Valide l'intégrité du Data Warehouse DuckDB."""
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "warehouse/validate_warehouse.py"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError(f"validate_warehouse.py failed:\n{result.stderr}")
    print(result.stdout)
    return "Warehouse valid"


def task_export_powerbi(**context):
    """Exporte les 5 fichiers Parquet pour Power BI."""
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "warehouse/export_powerbi.py"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError(f"export_powerbi.py failed:\n{result.stderr}")
    print(result.stdout)
    return "Power BI export done"


with DAG(
    dag_id="opdi_transform_pipeline",
    description="Transformation métier, construction DWH DuckDB, dbt, validation et export Power BI",
    schedule_interval="@monthly",
    start_date=days_ago(1),
    catchup=False,
    default_args=DEFAULT_ARGS,
    tags=["opdi", "transform", "dbt", "warehouse", "phase-6"],
    doc_md="""
# DAG — Transformation & Data Warehouse OPDI

## Objectif
Transformer les données nettoyées en KPI métier, construire le Star Schema DuckDB,
exécuter les modèles dbt, et exporter vers Power BI.

## Pipeline
1. **business_transform** : Calcul taxi_out, taxi_in, airborne (0 durées négatives)
2. **build_warehouse** : Star Schema DuckDB (dim_date, dim_airport, dim_aircraft, dim_operator, fact_flights)
3. **run_dbt** : 9 modèles dbt (4 staging + 2 intermediate + 3 marts)
4. **dbt_test** : 21 tests (19 PASS, 2 WARN tolérés sur unicité inter-lots)
5. **validate_warehouse** : Vérification FK et cohérence des dimensions
6. **export_powerbi** : Export 5 fichiers Parquet vers `data/processed/powerbi/`

## Dépendance
Doit être précédé du DAG `opdi_ingestion_pipeline`.
    """,
) as dag:

    t1_transform = PythonOperator(
        task_id="business_transform",
        python_callable=task_business_transform,
    )

    t2_warehouse = PythonOperator(
        task_id="build_warehouse",
        python_callable=task_build_warehouse,
    )

    t3_dbt_run = PythonOperator(
        task_id="run_dbt",
        python_callable=task_run_dbt,
    )

    t4_dbt_test = PythonOperator(
        task_id="dbt_test",
        python_callable=task_dbt_test,
    )

    t5_validate = PythonOperator(
        task_id="validate_warehouse",
        python_callable=task_validate_warehouse,
    )

    t6_export = PythonOperator(
        task_id="export_powerbi",
        python_callable=task_export_powerbi,
    )

    t1_transform >> t2_warehouse >> t3_dbt_run >> t4_dbt_test >> t5_validate >> t6_export
