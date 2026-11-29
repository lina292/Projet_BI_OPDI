# Guide de configuration Airflow — Projet BI Aéronautique OPDI
# Exécution locale sur Windows sans Docker

## Prérequis
- Python 3.12.10 avec venv .venv activé
- Projet BI dans c:\Users\dell\OneDrive\Desktop\Projet_BI

## Installation Airflow standalone (Windows)

```powershell
# Depuis la racine du projet
cd "c:\Users\dell\OneDrive\Desktop\Projet_BI"

# Installer Airflow avec les extras DuckDB (peut prendre 5-10 min)
$env:AIRFLOW_HOME = "$(Get-Location)\airflow"
$env:AIRFLOW__CORE__DAGS_FOLDER = "$(Get-Location)\airflow\dags"
.\.venv\Scripts\pip install "apache-airflow==2.8.4" --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-2.8.4/constraints-3.12.txt"

# Initialiser la base de données Airflow
.\.venv\Scripts\airflow db init

# Créer un utilisateur admin
.\.venv\Scripts\airflow users create --username admin --firstname Admin --lastname User --role Admin --email admin@opdi.local --password admin

# Lancer Airflow standalone (UI + scheduler)
$env:AIRFLOW_HOME = "$(Get-Location)\airflow"
.\.venv\Scripts\airflow standalone
```

## Accès à l'UI
- URL : http://localhost:8080
- Login : admin / admin

## DAGs disponibles
| DAG | Description | Fréquence |
|-----|-------------|-----------|
| `opdi_ingestion_pipeline` | Téléchargement + normalisation + nettoyage | Mensuelle |
| `opdi_transform_pipeline` | Transformation métier + DWH + dbt + export BI | Mensuelle |

## Exécution manuelle (sans UI)
```powershell
$env:AIRFLOW_HOME = "$(Get-Location)\airflow"
# Déclencher l'ingestion pour 2026-09
.\.venv\Scripts\airflow dags trigger opdi_ingestion_pipeline --conf '{"target_year":2026,"target_month":9}'
# Puis la transformation
.\.venv\Scripts\airflow dags trigger opdi_transform_pipeline
```
