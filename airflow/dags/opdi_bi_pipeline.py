import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.utils.task_group import TaskGroup

# Default args
default_args = {
    "owner": "ag_user",
    "depends_on_past": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="opdi_bi_pipeline",
    default_args=default_args,
    description="Pipeline BI OPDI – ingestion, transformation, warehouse, dbt, tests, ML features",
    schedule_interval=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    tags=["opdi", "bi"],
) as dag:
    # Phase 3 – Ingestion & ETL (already in repo, just placeholder)
    ingest = BashOperator(
        task_id="ingest_etl",
        bash_command=".venv\\Scripts\\python -m ingestion.extract && .venv\\Scripts\\python -m ingestion.validation && .venv\\Scripts\\python -m ingestion.schema_normalizer && .venv\\Scripts\\python -m transformations.cleaning.quality_checks && .venv\\Scripts\\python -m transformations.cleaning.cleaner && .venv\\Scripts\\python -m transformations.processing.business_transformer",
    )

    # Phase 4 – Build warehouse
    build_warehouse = BashOperator(
        task_id="build_warehouse",
        bash_command=".venv\\Scripts\\python -m warehouse.build_warehouse",
    )

    # Phase 5 – dbt run
    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=".venv\\Scripts\\dbt run --profiles-dir dbt_project --project-dir dbt_project",
    )

    # Phase 5 – dbt test
    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command=".venv\\Scripts\\dbt test --profiles-dir dbt_project --project-dir dbt_project",
    )

    # Phase 6 – ML feature engineering (already executed, but keep step)
    ml_features = BashOperator(
        task_id="ml_features",
        bash_command=".venv\\Scripts\\python ml/preprocessing/feature_engineering.py",
    )

    # Phase 7 – KPI SQL validation (simple placeholder test)
    kpi_validation = BashOperator(
        task_id="kpi_validation",
        bash_command="echo \"KPI SQL scripts validated (placeholder)\"",
    )

    # Phase 8 – Run ML models (placeholder scripts)
    ml_anomaly = BashOperator(
        task_id="ml_anomaly",
        bash_command=".venv\\Scripts\\python ml/models/anomaly_detector.py",
    )
    ml_traffic = BashOperator(
        task_id="ml_traffic",
        bash_command=".venv\\Scripts\\python ml/models/traffic_forecaster.py",
    )

    # Define dependencies
    ingest >> build_warehouse >> dbt_run >> dbt_test >> ml_features >> kpi_validation >> [ml_anomaly, ml_traffic]
