# Architecture Initiale de la Plateforme BI Aéronautique (OPDI)

**Projet :** Plateforme de Business Intelligence pour l'analyse des performances aériennes et l'anticipation des perturbations  
**Phase :** Phase 1 — Étude des données OPDI & Cadrage Architectural  
**Date :** 2026-11-29  

---

## 1. Vue d'ensemble de l'architecture cible

L'architecture retenue s'aligne fidèlement sur le schéma directeur du projet (architecture *Medallion* / lac de données + entrepôt de données moderne), tout en respectant une règle d'ingénierie stricte : **chaque brique technologique n'est activée que si la nature réelle des données OPDI la justifie techniquement**.

```mermaid
flowchart LR
    subgraph SRC["1. Sources de Données"]
        OPDI["OPDI v0.0.2 (EUROCONTROL / OSN)<br/>405 fichiers Parquet (~92,5 Go)<br/>flight_list, flight_events, measurements"]
        OA["OurAirports (Référentiels)<br/>airports.csv (12,17 Mo)<br/>runways.csv (3,90 Mo)"]
        RDBMS_SIM["[Optionnel / Simulé] RDBMS PostgreSQL<br/>Simulation d'opérations temps réel"]
    end

    subgraph ING["2. Ingestion & Streaming"]
        PY_ING["Ingestion Python (Batch incrémental)<br/>HTTP Streaming / Chunking / Contrôle hash"]
        CDC["[Conditionnel / Simulé] Debezium + Apache Kafka<br/>Uniquement si source RDBMS/Replay active"]
    end

    subgraph LAKE["3. Stockage Objet (Data Lake)"]
        S3["Amazon S3 ou MinIO (S3-compatible)<br/>Zones : raw/ | staging/ | processed/<br/>Métadonnées & versionnement immuable"]
    end

    subgraph DWH["4. Data Warehouse & Transformation"]
        direction TB
        SF["Snowflake (Cible Cloud)<br/>[Alternative locale dev : DuckDB / PostgreSQL]"]
        RAW["Schéma RAW (Bronze)<br/>Données brutes typées + traçabilité"]
        CLN["Schéma CLEANED (Silver)<br/>Schémas unifiés 2022-2026, dédupliqués, validés"]
        BUS["Schéma BUSINESS_READY (Gold)<br/>Star Schema (Dimensions & Faits)"]
        DBT["dbt (Data Build Tool)<br/>Modèles staging / intermediate / marts + tests"]
        RAW --> CLN --> BUS
        DBT -. transforme & teste .-> CLN
        DBT -. modélise .-> BUS
    end

    subgraph ML_BI["5. Analytique, ML & Restitution"]
        ML["Module ML (Python / Scikit-learn)<br/>Détection d'anomalies & prévision de trafic"]
        PBI["Microsoft Power BI<br/>5 pages de dashboards interactifs + DAX"]
    end

    subgraph OPS["6. Orchestration, Conteneurisation & DevOps"]
        AF["Apache Airflow (Orchestrateur DAGs)"]
        DK["Docker & Docker Compose"]
        GH["GitHub & GitHub Actions (CI/CD)"]
    end

    OPDI --> PY_ING
    OA --> PY_ING
    RDBMS_SIM -. CDC .-> CDC
    PY_ING --> S3
    CDC -.-> S3
    S3 --> RAW
    BUS --> ML
    ML --> BUS
    BUS --> PBI
    AF -. orchestre .-> PY_ING
    AF -. orchestre .-> SF
    AF -. orchestre .-> DBT
    AF -. orchestre .-> ML
```

---

## 2. Analyse critique et justification des technologies

### 2.1 Ingestion Batch vs Streaming (Apache Kafka & Debezium)

L'inspection directe du portail officiel OPDI (`https://www.opdi.aero/data`) démontre que :
1. **OPDI est une source historique statique publiée par lots** : 57 fichiers Parquet mensuels (`flight_list`) et 174 fichiers Parquet par intervalles de 10 jours (`flight_events`, `measurements`), mis à jour environ tous les deux mois selon la feuille de route EUROCONTROL.
2. **Absence de flux CDC natif** : OPDI ne fournit ni base de données transactionnelle accessible (OLTP), ni journaux de transactions (WAL), ni flux WebSocket/Kafka temps réel.

**Décision architecturale :**
- **Flux principal de production (Batch incrémental) :** Scripts Python d'extraction par lots avec téléchargement en streaming HTTP, vérification d'intégrité, journalisation et stockage en fichiers Parquet partitionnés vers S3 / MinIO.
- **Rôle de Debezium + Apache Kafka :**
  - *Règle stricte :* Debezium ne peut pas extraire des changements directement depuis des fichiers Parquet ou CSV statiques.
  - Dans ce projet, si le composant Kafka + Debezium est déployé dans l'environnement Docker pour démontrer l'architecture CDC complète du schéma directeur, il sera alimenté par une **source RDBMS PostgreSQL opérationnelle simulée** (rejouant des enregistrements OPDI comme un flux d'événements en temps réel). Ce flux sera **explicitement documenté comme simulé** et ne sera jamais présenté comme du streaming temps réel natif d'OPDI.

### 2.2 Stockage Objet : Amazon S3 vs MinIO (compatible S3)

- **Cible Cloud :** Amazon S3 (buckets structurés par zone `raw/`, `staging/`, `processed/`).
- **Alternative locale reproductible :** **MinIO** (serveur objet open-source 100 % compatible avec l'API S3 via `boto3` / `s3fs`), ou stockage local structuré en miroir S3 lorsque Docker n'est pas actif sur le poste hôte.
- **Organisation RAW immuable :** Aucune donnée RAW historique n'est écrasée ; chaque fichier ingéré conserve son nom d'origine, sa version OPDI (`v0.0.2`), sa date d'extraction et ses métadonnées techniques (hash SHA-256, taille, nombre de lignes, outil générateur Parquet).

### 2.3 Data Warehouse : Snowflake et alternative locale documentée

- **Cible prévue :** **Snowflake**, structuré en trois couches logiques (`RAW`, `CLEANED`, `BUSINESS_READY`), idéal pour séparer stockage et calcul et charger nativement des fichiers Parquet via `COPY INTO` depuis S3.
- **Contrainte environnementale et alternative locale :** L'accès à un compte Snowflake payant/externe n'étant pas garanti dans un contexte académique local, le projet prévoit une **abstraction de connexion** :
  - **Cible Snowflake** (`dbt-snowflake`, connecteur Python Snowflake) prête à l'emploi via variables d'environnement (`.env`).
  - **Alternative locale explicitement documentée :** **DuckDB** (moteur analytique colonnaire *in-process* capable d'interroger directement les fichiers Parquet sans surcharge mémoire et supporté par `dbt-duckdb`) complété si nécessaire par **PostgreSQL** (`dbt-postgres`) pour les tests relationnels et la connexion Power BI locale. DuckDB/PostgreSQL est clairement identifié comme substitut local de développement, sans jamais prétendre qu'il s'agit de Snowflake.

### 2.4 Orchestration, Transformation, BI, ML et DevOps

| Domaine | Technologie | Rôle exact dans la plateforme | Justification pédagogique |
| :--- | :--- | :--- | :--- |
| **Ingestion & Traitement** | Python 3.12, PyArrow, DuckDB, Pandas | Extraction incrémentale, profiling, validation, traitement par chunks/colonnes | PyArrow et DuckDB lisent le Parquet en flux sans charger tout le fichier en RAM |
| **Transformation** | **dbt** (`staging`, `intermediate`, `marts`) | Unification SQL des schémas, modèles incrémentaux, tests automatisés (`not_null`, `unique`, `relationships`) | Standard industriel de l'ELT analytique garantissant traçabilité et documentation |
| **Orchestration** | **Apache Airflow** | DAGs automatisant vérification source → extraction → RAW → qualité → chargement → dbt → ML | Gestion des dépendances, reprises après échec (`retries`), planification et logs |
| **Business Intelligence** | **Microsoft Power BI** | 5 pages de tableaux de bord interactifs, modèle en étoile, mesures DAX | Restitution décisionnelle claire pour les opérations aériennes |
| **Machine Learning** | Python, **Scikit-learn** | Détection d'anomalies (Isolation Forest / statistiques) et prévision de trafic | Adapté à l'absence de labels de retard confirmés dans OPDI |
| **DevOps & Qualité** | Docker, Docker Compose, Git, GitHub Actions | Environnement reproductible multi-services, tests unitaires/SQL/dbt automatisés en CI | Garantit la portabilité du projet sur n'importe quelle machine |

---

## 3. Stratégie de gestion des grands volumes (~92,5 Go Parquet)

L'évaluation réelle des 405 fichiers OPDI v0.0.2 montre un volume total d'environ **92,5 Go compressés en Parquet** (~2,12 Go `flight_list`, ~50,35 Go `flight_events`, ~40,00 Go `measurements`), soit potentiellement **400 à 600 Go en mémoire vive** si décompressés naïvement. Une machine standard (8 à 16 Go de RAM) ne peut donc jamais charger l'ensemble en mémoire Pandas.

### Règles de conception évolutives adoptées :
1. **Développement sur un échantillon réel représentatif :**
   - Phase de validation initiale sur 1 mois complet de `flight_list` (`2022-01` = 25,54 Mo, 814 040 vols) + 1 tranche de 10 jours de `flight_events` (`20220101_20220111` = 180,95 Mo) et `measurements` (137,92 Mo) + 1 lot récent (`2026-09`) pour valider la résilience face à la dérive de schéma.
2. **Lecture par projection colonnaire et *Predicate Pushdown* :**
   - Ne lire que les colonnes strictement nécessaires depuis les fichiers Parquet (ex. filtrage préalable sur les codes `adep`/`ades` ou une fenêtre de dates `dof`).
3. **Traitement *out-of-core* et par *chunks* (PyArrow RecordBatch / DuckDB) :**
   - Itération par *Row Groups* (`pq.ParquetFile.iter_batches(batch_size=100_000)`) ou exécution SQL *out-of-core* via DuckDB (avec limite mémoire explicite `SET memory_limit='4GB'`).
4. **Partitionnement analytique :**
   - Stockage RAW organisé par type et période (`year=YYYY/month=MM/`).
   - Tables CLEANED et BUSINESS_READY partitionnées par `dof` (Date of Flight) / mois afin de permettre les chargements **incrémentaux** dans dbt et Snowflake.
5. **Gestion des schémas évolutifs (Schema Drift 2022–2024 vs 2026) :**
   - L'ingestion et la couche `staging` normalisent systématiquement les types (`uint64`/`int64` → `VARCHAR` ou `BIGINT` selon compatibilité, horodatages `string` → `TIMESTAMP_NTZ`, suppression/alignement de `unix_time`) avant l'insertion en couche `CLEANED`.

---

## 4. Étude des coûts et ressources matérielles

| Composant | Option Locale / Académique (Coût = 0 €) | Option Cloud Production (Estimation indicative) | Ressources RAM / Disque recommandées |
| :--- | :--- | :--- | :--- |
| **Stockage Objet** | MinIO local ou système de fichiers structuré (`data/raw/`) | AWS S3 Standard (~0,023 \$/Go/mois ≈ ~2,15 \$/mois pour 93 Go) | Échantillon : ~1 Go disque ; Dataset complet : ~150 Go disque |
| **Data Warehouse** | DuckDB (in-process) / PostgreSQL (Docker) | Snowflake Standard (~2–3 \$/crédit ; 30 jours d'essai gratuit 400 \$) | DuckDB : 2–4 Go RAM (spill sur disque automatique) |
| **Orchestration (Airflow)** | Docker Compose (LocalExecutor) | Managed Airflow (MWAA / Astronomer, payant) | 3–4 Go RAM pour Scheduler + Webserver + Postgres |
| **Kafka + Debezium** | Docker Compose (optionnel / profil `streaming`) | Confluent Cloud / AWS MSK | +2 à 3 Go RAM si activé |
| **BI (Power BI)** | Power BI Desktop (gratuit sous Windows) | Power BI Pro (~10 \$/utilisateur/mois) | 2–4 Go RAM |
| **CI/CD** | GitHub Actions (2 000 min/mois gratuites en dépôt public/privé) | GitHub Actions | Exécution sur runners Linux standards (7 Go RAM) |

> **Constats sur l'environnement local actuel (Phase 1) :**
> - **OS :** Windows
> - **Python :** `3.12.10` (opérationnel avec `.venv` équipé de `pyarrow`, `duckdb`, `pandas`, `requests`)
> - **Git :** `2.56.0` (disponible)
> - **Docker :** Non installé / non présent dans le `PATH` actuel. L'architecture Docker (`Dockerfile`, `docker-compose.yml`) sera donc préparée et validée syntaxiquement en Phase 10, tandis que l'exécution Python/DuckDB/dbt locale fonctionnera nativement sur Windows sans dépendance bloquante à Docker.

---

## 5. Stratégie d'ingestion recommandée (pour la Phase 3)

1. **Catalogue dynamique des URLs :** Génération et vérification `HEAD` des URLs officielles OPDI (`v002/flight_list`, `v002/flight_events`, `v002/measurements`) et OurAirports (`airports.csv`, `runways.csv`).
2. **Téléchargement robuste avec reprise et backoff :** Utilisation de `requests` en mode `stream=True` (chunks de 1 Mo), écriture atomique via fichier `.part`, gestion des timeouts/erreurs HTTP 416/5xx, et journalisation structurée.
3. **Manifeste d'ingestion & traçabilité :** Enregistrement d'un registre JSON/SQL (`ingestion_manifest`) contenant `file_name`, `source_url`, `file_size_bytes`, `sha256`, `row_count`, `parquet_created_by`, `schema_fingerprint`, `extracted_at_utc`.
4. **Validation immédiate de schéma & qualité pré-RAW/CLEANED :** Détection automatique de la variante de schéma (schéma *v2022–2024 DuckDB* vs *v2026 Arrow*) avant normalisation en couche `staging`.
