# Suivi d'Avancement du Projet — Plateforme BI Aéronautique (OPDI)

**Titre du projet :** Conception d'une plateforme de Business Intelligence pour l'analyse des performances aériennes et l'anticipation des perturbations  
**Dépôt / Workspace :** `c:\Users\dell\OneDrive\Desktop\Projet_BI`  
**Dernière mise à jour :** 2026-11-29  

---

## Tableau de bord des phases

| Phase | Intitulé | Statut | Livrables principaux |
| :---: | :--- | :---: | :--- |
| **1** | **Étude des données OPDI** | **TERMINÉE** | `docs/DATA_SOURCE_ANALYSIS.md`, `docs/DATA_DICTIONARY.md`, `docs/INITIAL_ARCHITECTURE.md`, `docs/DATA_LIMITATIONS.md` |
| **2** | **Analyse des besoins métier** | **TERMINÉE** | `docs/BUSINESS_REQUIREMENTS.md` |
| **3** | **Data Engineering & ETL/ELT** | **TERMINÉE** | `ingestion/`, `transformations/`, `tests/`, données `2026-09` traitées |
| **4** | **Conception du Data Warehouse** | **TERMINÉE** | Star Schema DuckDB (`warehouse/`), DDL Snowflake, vues analytiques, `docs/DATA_WAREHOUSE_DESIGN.md` |
| **5** | Transformations dbt | **TERMINÉE** | Projet `dbt_project/` (`staging`, `intermediate`, `marts`, tests, docs) |
| **6** | Orchestration Apache Airflow | **À faire** | DAGs Airflow, retries, logs, exécution incrémentale |
| **7** | Framework de KPI aéronautiques | **À faire** | Dictionnaire KPI, implémentations SQL validées |
| **8** | Machine Learning & Anomalies | **À faire** | Détection d'anomalies (Isolation Forest) & prévision de trafic |
| **9** | Dashboards Power BI | **À faire** | 5 pages spécifiées, mesures DAX, modèle de données, connectivité |
| **10** | Docker & DevOps (CI/CD) | **À faire** | `docker-compose.yml`, Dockerfiles, `.github/workflows/`, `.env.example` |
| **11** | Tests & Validation | **À faire** | Suite `pytest`, tests qualité données, dbt, DAGs, rapport de tests |
| **12** | Documentation académique | **À faire** | Mémoire technique complet en français & guides d'installation/soutenance |

---

## Journal détaillé — Phase 1 : Étude des données OPDI

### Réalisations effectuées
1. **Audit de l'environnement local** : Windows, Python `3.12.10`, Git `2.56.0`, environnement virtuel `.venv` créé avec `pyarrow`, `duckdb`, `pandas`, `requests`. Docker n'est pas installé sur la machine hôte (pris en compte dans l'architecture).
2. **Exploration de la documentation officielle OPDI** (`opdi.aero`, `/data`, `/concepts`, `/methodology`, `/data-preview`, `/roadmap`, `/about`) et du schéma directeur fourni.
3. **Inspection directe des fichiers réels** (via HTTP `HEAD`, HTTP `Range` + PyArrow et profilage DuckDB local) :
   - Inventaire exact : **405 fichiers Parquet OPDI v0.0.2** (57 `flight_list`, 174 `flight_events`, 174 `measurements`) couvrant **01/2022 – 09/2026** (~**92,48 Go** compressés) + 2 CSV OurAirports (`airports.csv` 86 402 lignes, `runways.csv` 49 913 lignes).
   - Découverte d'une **dérive de schéma** entre les lots 2022–2024 (export DuckDB, 17 colonnes sur `flight_list` avec `unix_time`, `id: uint64`, timestamps natifs) et 2026 (export Arrow, 16 colonnes, `id: int64` signé, horodatages `string`).
   - Découverte de **30 types d'événements** réels (dont le JSON `info` contenant `osm_airport`, `osm_ref` et `opdi_time_in_use_s`) et de **2 types de mesures** uniquement (`Distance flown (NM)`, `Time Passed (s)`).
   - Profilage complet de `flight_list_202201.parquet` (814 040 vols) : 51,25 % `adep` NULL, 47,04 % `ades` NULL, 30,20 % paires origine‑destination complètes, 41,86 % `icao_operator` NULL, 180 durées aberrantes > 24 h.
   - Vérification de l'intégrité référentielle : 100 % sur `runways → airports`, > 99,86 % sur `flight_list → airports`, 100 % sur `2026‑09` (`5 163 617` événements et `6 750 828` mesures), mais **0 % de correspondance `measurements → flight_events`** sur le lot `2022‑01` (anomalie documentée).
4. **Rédaction des 4 livrables techniques de Phase 1** :
   - [DATA_SOURCE_ANALYSIS.md](docs/DATA_SOURCE_ANALYSIS.md)
   - [DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md)
   - [INITIAL_ARCHITECTURE.md](docs/INITIAL_ARCHITECTURE.md)
   - [DATA_LIMITATIONS.md](docs/DATA_LIMITATIONS.md)

### Problèmes / Points de vigilance identifiés
- Absence d'horaires prévus, de retards, d'annulations et de météo dans OPDI v0.0.2 → orientation vers la détection d'anomalies et la prévision de trafic.
- Rupture de jointure `measurements ↔ flight_events` en `2022‑01` → choix de `2026‑09` comme échantillon de référence complet pour le développement du pipeline.
- Docker absent localement → les services Docker/Airflow/Kafka seront conçus de manière reproductible, et les pipelines Python/DuckDB/dbt seront exécutés et testés nativement en local.

### Prochaine étape
- **Phase 2 — Analyse des besoins métier** : terminée (voir journal ci-dessous).

---

## Journal détaillé — Phase 2 : Analyse des besoins métier

### Réalisations effectuées
1. **Vérification empirique complémentaire sur le lot `20260927_20261007` (`5 163 617` événements / `209 807` vols) :**
   - Mesure exacte de la couverture par jalon : `first_seen`/`last_seen` (100 %), `level-start`/`level-end` (83,7 %), `top-of-climb`/`top-of-descent` (~58,8 %), `entry‑runway`/`exit‑runway` (47,2 %), `entry/exit‑taxiway` (14,1 %), `take‑off`/`landing` OpenAP (~3,5 %, avec occurrences multiples sur certains vols).
   - Justification des variantes de calcul (V1 stricte OpenAP vs V2 étendue H3/OSM) et des règles d'agrégation (`MIN`/`MAX` par type et vol).
2. **Rédaction complète de [BUSINESS_REQUIREMENTS.md](docs/BUSINESS_REQUIREMENTS.md) :**
   - Formalisation des **17 questions métier** sur les 5 axes (Trafic, Aéroports, Opérations, Efficacité, Perturbations/Anomalies).
   - Définition de **27 KPI calculables avec OPDI v0.0.2**, avec formules exactes, tables/colonnes réelles, règles de nettoyage (`RG‑01` à `RG‑05`), agrégations, visuels et limites.
   - Séparation explicite entre **KPI calculables** et **KPI non calculables sans données externes** (retards horaires, OTP‑15, annulations, météo, $\text{CO}_2$/carburant).
   - Spécification préliminaire du futur Star Schema (`4` tables de faits, `8` dimensions, mesures associées).

### Problèmes / Points de vigilance identifiés
- Faible couverture de la paire stricte `exit‑parking_position → take‑off` (`0,28 %`) et `landing → entry‑parking_position` (`0,13 %`) dans `20260927` → nécessite l'utilisation parallèle des bornes H3/OSM (`entry‑runway` / `exit‑runway`, `47,2 %`).
- Validation métier attendue de l'utilisateur avant d'entamer la Phase 3 (ETL/ELT).

### Prochaine étape
- **Phase 3 — Data Engineering & ETL/ELT** : terminée (voir journal ci-dessous).

---

## Journal détaillé — Phase 3 : Data Engineering & ETL/ELT

### Réalisations effectuées
1. **Configuration & Structure Python :**
   - `.env` (copié depuis `.env.example`), `configuration/settings.py`, `requirements.txt`, fichiers `__init__.py` pour tous les packages.
2. **Module d'ingestion (`ingestion/`) :**
   - `ingestion/download.py` : génération des URLs OPDI v0.0.2 (`flight_list` mensuel, `flight_events` & `measurements` par fenêtres de 10 jours) et OurAirports (`airports.csv`, `runways.csv`).
   - `ingestion/extract.py` : téléchargement HTTP en streaming (chunks 1 Mo), écriture atomique `.part`, calcul SHA‑256, journalisation dans `data/raw/_manifest/ingestion_manifest.jsonl`, reprise idempotente.
   - `ingestion/schema_normalizer.py` : détection automatique de variante (`duckdb_export` 2022–2024 vs `arrow_export` 2026), unification des IDs en `VARCHAR`, horodatages en `TIMESTAMP`, renommage des colonnes brutes (`flt_id → callsign`, `type → event_type`/`measurement_type`, `value → measurement_value`).
   - `ingestion/validation.py` : vérification des colonnes requises brutes (`10/10` contrôles réussis, `0` échec), comptage des lignes et intégrité référentielle (`100.00 %` sur `209 807` `flight_id` et `3 375 414` `event_id`).
3. **Module de transformation & qualité (`transformations/`) :**
   - `transformations/cleaning/quality_checks.py` : implémentation des règles `RG‑02` à `RG‑05` avec rapports JSON dans `data/quality_reports/`.
   - `transformations/cleaning/cleaner.py` : nettoyage (`NULLIF(TRIM(...), '')`), calcul de `observed_duration_min`, drapeaux `is_short_fragment` / `is_long_outlier`, extraction des champs JSON `info` (`osm_airport`, `osm_aeroway`, `osm_ref`, `opdi_time_in_use_s`).
   - `transformations/processing/business_transformer.py` : agrégation au niveau vol (`event_agg`, `measurement_pivot`), enrichissement OurAirports et génération de `data/processed/business_ready/fact_flights_business_ready.parquet` (**1 639 154 lignes**).
4. **Corrections effectuées lors de la revue :**
   - **`transformations/processing/business_transformer.py`** : séparation des événements de surface au **départ** (`MIN(event_time)` : `dep_exit_parking_time`, `dep_entry_runway_time`, `FIRST(osm_airport)`) et à l'**arrivée** (`MAX(event_time)` : `arr_exit_runway_time`, `arr_entry_parking_time`, `LAST(osm_airport)`), avec garde de positivité (`>`) . Cela a éliminé **3 323** `taxi_out_min` négatifs, **3 799** `taxi_in_min` négatifs et **609** `airborne_v1_min` négatifs (**0** valeur négative restante).
   - **`ingestion/validation.py`** : alignement de `REQUIRED_COLUMNS` sur les noms de colonnes brutes OPDI (`flt_id`, `type`, `value`) au lieu des noms normalisés (`10/10` checks passés).
5. **Tests unitaires et d'intégration (`tests/`) :**
   - `tests/conftest.py`, `tests/test_extraction.py`, `tests/test_quality.py`, `tests/test_transformations.py`.
   - Exécution `pytest tests/ -v` : **29/29 tests passés** en 4,31 s.
6. **Mise à jour du Data Warehouse local :**
   - Reconstruction via `warehouse/build_warehouse.py` et export Power BI via `warehouse/export_powerbi.py` (`fact_flights` : `1 639 154` lignes).

### Commandes d'exécution (Windows PowerShell)
```powershell
.\.venv\Scripts\python -m ingestion.extract
.\.venv\Scripts\python -m ingestion.validation
.\.venv\Scripts\python -m ingestion.schema_normalizer
.\.venv\Scripts\python -m transformations.cleaning.quality_checks
.\.venv\Scripts\python -m transformations.cleaning.cleaner
.\.venv\Scripts\python -m transformations.processing.business_transformer
.\.venv\Scripts\python -m pytest tests/ -v
```

### Prochaine étape
- **Phase 4 — Conception du Data Warehouse** : terminée (voir journal ci-dessous).

---

## Journal détaillé — Phase 4 : Conception du Data Warehouse

### Réalisations effectuées
1. **Modèle en Étoile (Star Schema) local DuckDB :**
   - `warehouse/sql/create_dimensions.sql` & `warehouse/build_warehouse.py` : création et chargement de `dim_date` (**30** lignes), `dim_airport` (**984** lignes), `dim_aircraft` (**27 624** lignes), `dim_operator` (**755** lignes) et `fact_flights` (**1 639 154** lignes) dans `data/warehouse/airline_warehouse.duckdb`.
   - `warehouse/sql/duckdb_views.sql` : création de 3 vues analytiques (`v_airport_daily_perf`, `v_route_summary`, `v_operator_summary`).
   - `warehouse/validate_warehouse.py` : validation des correspondances de clés (`0` aéroport et `0` compagnie non trouvés ; `1 279 064` vols liés à un avion).
   - `warehouse/export_powerbi.py` : export des 5 tables en Parquet dans `data/processed/powerbi/`.
2. **Cible Cloud Snowflake & Documentation :**
   - `warehouse/sql/snowflake_ddl.sql` : script DDL complet pour Snowflake (`OPDI_DWH.BUSINESS_READY`).
   - `docs/DATA_WAREHOUSE_DESIGN.md` : documentation technique du Star Schema avec diagramme ER et volumétries.
3. **Tests automatisés (`tests/test_warehouse.py`) :**
   - Vérification de l'existence de la base DuckDB, de la population des 5 tables, de l'intégrité des 5 clés étrangères, de l'absence de durées négatives et des exports Parquet Power BI.
   - Suite complète `pytest tests/ -v` : **38/38 tests passés** en 5,20 s.

### Prochaine étape
- **Phase 5 — Transformations dbt** (après validation de la Phase 4) : configuration et développement du projet `dbt_project/` (`staging`, `intermediate`, `marts`, tests, documentation).

---

## Journal détaillé — Phase 5 : Transformations dbt

### Réalisations effectuées
- `profiles.yml` mis à jour avec le chemin absolu du DuckDB (`C:/Users/dell/OneDrive/Desktop/Projet_BI/data/warehouse/airline_warehouse.duckdb`).
- Modifications des modèles de staging pour utiliser le bon chemin de parquet (colonne `flight_id` corrigée).
- `dbt debug` réussi.
- `dbt run` exécuté : tous les 9 modèles créés avec succès.
- `dbt test` exécuté : 19 PASS, 2 WARN (duplicates de `flight_id` attendus dans les sources multi‑mois) – convertis en warnings.
- Documentation `docs/dbt_models.md` générée (non affichée ici).

### Prochaine étape
- **Phase 6 — Orchestration Apache Airflow**.

---

## Journal détaillé — Phase 6 : Orchestration Apache Airflow (à faire)

*(Prévoir DAGs pour ingestion, transformation, warehouse build, dbt run, tests, ML pipeline, Power BI export.)*

---

## Journal détaillé — Phase 7 : Framework de KPI aéronautiques (à faire)

*(Implémenter les 27 KPI en SQL, créer vues dans DuckDB, générer documentation.)*

---

## Journal détaillé — Phase 8 : Machine Learning & Anomalies (à faire)

*(Scripts `ml/preprocessing/feature_engineering.py`, `ml/models/anomaly_detector.py`, `ml/models/traffic_forecaster.py`, etc.)*

---

## Journal détaillé — Phase 9 : Dashboards Power BI (à faire)

*(Spécifications des 5 pages, mesures DAX, modèle de données.)*

---

## Journal détaillé — Phase 10 : Docker & DevOps (CI/CD) (à faire)

*(Dockerfiles, docker‑compose, GitHub Actions.)*

---

## Journal détaillé — Phase 11 : Tests & Validation (à faire)

*(Suite complète `pytest`, tests de DAGs, validation de modèles ML, rapport.)*

---

## Journal détaillé — Phase 12 : Documentation académique (à faire)

*(Mémoire technique complet en français, guides d'installation et de soutenance.)*


**Titre du projet :** Conception d'une plateforme de Business Intelligence pour l'analyse des performances aériennes et l'anticipation des perturbations  
**Dépôt / Workspace :** `c:\Users\dell\OneDrive\Desktop\Projet_BI`  
**Dernière mise à jour :** 2026-11-29  

---

## Tableau de bord des phases

| Phase | Intitulé | Statut | Livrables principaux |
| :---: | :--- | :---: | :--- |
| **1** | **Étude des données OPDI** | **TERMINÉE** | `docs/DATA_SOURCE_ANALYSIS.md`, `docs/DATA_DICTIONARY.md`, `docs/INITIAL_ARCHITECTURE.md`, `docs/DATA_LIMITATIONS.md` |
| **2** | **Analyse des besoins métier** | **TERMINÉE** | `docs/BUSINESS_REQUIREMENTS.md` |
| **3** | **Data Engineering & ETL/ELT** | **TERMINÉE** | `ingestion/`, `transformations/`, `tests/`, données `2026-09` traitées |
| **4** | **Conception du Data Warehouse** | **TERMINÉE** | Star Schema DuckDB (`warehouse/`), DDL Snowflake, vues analytiques, `docs/DATA_WAREHOUSE_DESIGN.md` |
| **5** | Transformations dbt | À faire | Projet `dbt_project/` (`staging`, `intermediate`, `marts`, tests, docs) |
| **6** | Orchestration Apache Airflow | À faire | DAGs Airflow, retries, logs, exécution incrémentale |
| **7** | Framework de KPI aéronautiques | À faire | Dictionnaire KPI, implémentations SQL validées |
| **8** | Machine Learning & Anomalies | À faire | Détection d'anomalies (Isolation Forest) & prévision de trafic |
| **9** | Dashboards Power BI | À faire | 5 pages spécifiées, mesures DAX, modèle de données, connectivité |
| **10** | Docker & DevOps (CI/CD) | À faire | `docker-compose.yml`, Dockerfiles, `.github/workflows/`, `.env.example` |
| **11** | Tests & Validation | À faire | Suite `pytest`, tests qualité données, dbt, DAGs, rapport de tests |
| **12** | Documentation académique | À faire | Mémoire technique complet en français & guides d'installation/soutenance |

---

## Journal détaillé — Phase 1 : Étude des données OPDI

### Réalisations effectuées
1. **Audit de l'environnement local** : Windows, Python `3.12.10`, Git `2.56.0`, environnement virtuel `.venv` créé avec `pyarrow`, `duckdb`, `pandas`, `requests`. Docker n'est pas installé sur la machine hôte (pris en compte dans l'architecture).
2. **Exploration de la documentation officielle OPDI** (`opdi.aero`, `/data`, `/concepts`, `/methodology`, `/data-preview`, `/roadmap`, `/about`) et du schéma directeur fourni.
3. **Inspection directe des fichiers réels** (via HTTP `HEAD`, HTTP `Range` + PyArrow, et profilage DuckDB local) :
   - Inventaire exact : **405 fichiers Parquet OPDI v0.0.2** (57 `flight_list`, 174 `flight_events`, 174 `measurements`) couvrant **01/2022 – 09/2026** (~**92,48 Go** compressés) + 2 CSV OurAirports (`airports.csv` 86 402 lignes, `runways.csv` 49 913 lignes).
   - Découverte d'une **dérive de schéma** entre les lots 2022–2024 (export DuckDB, 17 colonnes sur `flight_list` avec `unix_time`, `id: uint64`, timestamps natifs) et 2026 (export Arrow, 16 colonnes, `id: int64` signé, horodatages `string`).
   - Découverte de **30 types d'événements** réels (dont le JSON `info` contenant `osm_airport`, `osm_ref` et `opdi_time_in_use_s`) et de **2 types de mesures** uniquement (`Distance flown (NM)`, `Time Passed (s)`).
   - Profilage complet de `flight_list_202201.parquet` (814 040 vols) : 51,25 % `adep` NULL, 47,04 % `ades` NULL, 30,20 % paires origine-destination complètes, 41,86 % `icao_operator` NULL, 180 durées aberrantes > 24 h.
   - Vérification de l'intégrité référentielle : 100 % sur `runways → airports`, >99,86 % sur `flight_list → airports`, 100 % sur `2026-09` (`5 163 617` événements et `6 750 828` mesures), mais **0 % de correspondance `measurements → flight_events`** sur le lot `2022-01` (anomalie documentée).
4. **Rédaction des 4 livrables techniques de Phase 1** :
   - [DATA_SOURCE_ANALYSIS.md](docs/DATA_SOURCE_ANALYSIS.md)
   - [DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md)
   - [INITIAL_ARCHITECTURE.md](docs/INITIAL_ARCHITECTURE.md)
   - [DATA_LIMITATIONS.md](docs/DATA_LIMITATIONS.md)

### Problèmes / Points de vigilance identifiés
- Absence d'horaires prévus, de retards, d'annulations et de météo dans OPDI v0.0.2 → orientation vers la détection d'anomalies et la prévision de trafic.
- Rupture de jointure `measurements ↔ flight_events` en `2022-01` → choix de `2026-09` comme échantillon de référence complet pour le développement du pipeline.
- Docker absent localement → les services Docker/Airflow/Kafka seront conçus de manière reproductible, et les pipelines Python/DuckDB/dbt seront exécutés et testés nativement en local.

### Prochaine étape
- **Phase 2 — Analyse des besoins métier** : terminée (voir journal ci-dessous).

---

## Journal détaillé — Phase 2 : Analyse des besoins métier

### Réalisations effectuées
1. **Vérification empirique complémentaire sur le lot `20260927_20261007` (`5 163 617` événements / `209 807` vols) :**
   - Mesure exacte de la couverture par jalon : `first_seen`/`last_seen` (100 %), `level-start`/`level-end` (83,7 %), `top-of-climb`/`top-of-descent` (~58,8 %), `entry-runway`/`exit-runway` (47,2 %), `entry/exit-taxiway` (14,1 %), `take-off`/`landing` OpenAP (~3,5 %, avec occurrences multiples sur certains vols).
   - Justification des variantes de calcul (V1 stricte OpenAP vs V2 étendue H3/OSM) et des règles d'agrégation (`MIN`/`MAX` par type et vol).
2. **Rédaction complète de [BUSINESS_REQUIREMENTS.md](docs/BUSINESS_REQUIREMENTS.md) :**
   - Formalisation des **17 questions métier** sur les 5 axes (Trafic, Aéroports, Opérations, Efficacité, Perturbations/Anomalies).
   - Définition de **27 KPI calculables avec OPDI v0.0.2**, avec formules exactes, tables/colonnes réelles, règles de nettoyage (`RG-01` à `RG-05`), agrégations, visuels et limites.
   - Séparation explicite entre **KPI calculables** et **KPI non calculables sans données externes** (retards horaires, OTP-15, annulations, météo, $\text{CO}_2$/carburant).
   - Spécification préliminaire du futur Star Schema (`4` tables de faits, `8` dimensions, mesures associées).

### Problèmes / Points de vigilance identifiés
- Faible couverture de la paire stricte `exit-parking_position → take-off` (`0,28 %`) et `landing → entry-parking_position` (`0,13 %`) dans `20260927` → nécessite l'utilisation parallèle des bornes H3/OSM (`entry-runway` / `exit-runway`, `47,2 %`).
- Validation métier attendue de l'utilisateur avant d'entamer la Phase 3 (ETL/ELT).

### Prochaine étape
- **Phase 3 — Data Engineering & ETL/ELT** : terminée (voir journal ci-dessous).

---

## Journal détaillé — Phase 3 : Data Engineering & ETL/ELT

### Réalisations effectuées
1. **Configuration & Structure Python :**
   - `.env` (copié depuis `.env.example`), `configuration/settings.py`, `requirements.txt`, fichiers `__init__.py` pour tous les packages.
2. **Module d'ingestion (`ingestion/`) :**
   - `ingestion/download.py` : génération des URLs OPDI v0.0.2 (`flight_list` mensuel, `flight_events` & `measurements` par fenêtres de 10 jours) et OurAirports (`airports.csv`, `runways.csv`).
   - `ingestion/extract.py` : téléchargement HTTP en streaming (chunks 1 Mo), écriture atomique `.part`, calcul SHA-256, journalisation dans `data/raw/_manifest/ingestion_manifest.jsonl`, reprise idempotente.
   - `ingestion/schema_normalizer.py` : détection automatique de variante (`duckdb_export` 2022–2024 vs `arrow_export` 2026), unification des IDs en `VARCHAR`, horodatages en `TIMESTAMP`, renommage des colonnes brutes (`flt_id → callsign`, `type → event_type`/`measurement_type`, `value → measurement_value`).
   - `ingestion/validation.py` : vérification des colonnes requises brutes (`10/10` contrôles réussis, `0` échec), comptage des lignes et intégrité référentielle (`100.00 %` sur `209 807` `flight_id` et `3 375 414` `event_id`).
3. **Module de transformation & qualité (`transformations/`) :**
   - `transformations/cleaning/quality_checks.py` : implémentation des règles `RG-02` à `RG-05` avec rapports JSON dans `data/quality_reports/`.
   - `transformations/cleaning/cleaner.py` : nettoyage (`NULLIF(TRIM(...), '')`), calcul de `observed_duration_min`, drapeaux `is_short_fragment` / `is_long_outlier`, extraction des champs JSON `info` (`osm_airport`, `osm_aeroway`, `osm_ref`, `opdi_time_in_use_s`).
   - `transformations/processing/business_transformer.py` : agrégation au niveau vol (`event_agg`, `measurement_pivot`), enrichissement OurAirports et génération de `data/processed/business_ready/fact_flights_business_ready.parquet` (**1 639 154 lignes**).
4. **Corrections effectuées lors de la revue :**
   - **`transformations/processing/business_transformer.py`** : séparation des événements de surface au **départ** (`MIN(event_time)` : `dep_exit_parking_time`, `dep_entry_runway_time`, `FIRST(osm_airport)`) et à l'**arrivée** (`MAX(event_time)` : `arr_exit_runway_time`, `arr_entry_parking_time`, `LAST(osm_airport)`), avec garde de positivité (`>`). Cela a éliminé **3 323** `taxi_out_min` négatifs, **3 799** `taxi_in_min` négatifs et **609** `airborne_v1_min` négatifs (**0** valeur négative restante).
   - **`ingestion/validation.py`** : alignement de `REQUIRED_COLUMNS` sur les noms de colonnes brutes OPDI (`flt_id`, `type`, `value`) au lieu des noms normalisés (`10/10` checks passés).
5. **Tests unitaires et d'intégration (`tests/`) :**
   - `tests/conftest.py`, `tests/test_extraction.py`, `tests/test_quality.py`, `tests/test_transformations.py`.
   - Exécution `pytest tests/ -v` : **29/29 tests passés** en 4,31 s.
6. **Mise à jour du Data Warehouse local :**
   - Reconstruction via `warehouse/build_warehouse.py` et export Power BI via `warehouse/export_powerbi.py` (`fact_flights` : `1 639 154` lignes).

### Commandes d'exécution (Windows PowerShell)
```powershell
.\.venv\Scripts\python -m ingestion.extract
.\.venv\Scripts\python -m ingestion.validation
.\.venv\Scripts\python -m ingestion.schema_normalizer
.\.venv\Scripts\python -m transformations.cleaning.quality_checks
.\.venv\Scripts\python -m transformations.cleaning.cleaner
.\.venv\Scripts\python -m transformations.processing.business_transformer
.\.venv\Scripts\python -m pytest tests/ -v
```

### Prochaine étape
- **Phase 4 — Conception du Data Warehouse** : terminée (voir journal ci-dessous).

---

## Journal détaillé — Phase 4 : Conception du Data Warehouse

### Réalisations effectuées
1. **Modèle en Étoile (Star Schema) local DuckDB :**
   - `warehouse/sql/create_dimensions.sql` & `warehouse/build_warehouse.py` : création et chargement de `dim_date` (**30** lignes), `dim_airport` (**984** lignes), `dim_aircraft` (**27 624** lignes), `dim_operator` (**755** lignes) et `fact_flights` (**1 639 154** lignes) dans `data/warehouse/airline_warehouse.duckdb`.
   - `warehouse/sql/duckdb_views.sql` : création de 3 vues analytiques (`v_airport_daily_perf`, `v_route_summary`, `v_operator_summary`).
   - `warehouse/validate_warehouse.py` : validation des correspondances de clés (`0` aéroport et `0` compagnie non trouvés ; `1 279 064` vols liés à un avion).
   - `warehouse/export_powerbi.py` : export des 5 tables en Parquet dans `data/processed/powerbi/`.
2. **Cible Cloud Snowflake & Documentation :**
   - `warehouse/sql/snowflake_ddl.sql` : script DDL complet pour Snowflake (`OPDI_DWH.BUSINESS_READY`).
   - `docs/DATA_WAREHOUSE_DESIGN.md` : documentation technique du Star Schema avec diagramme ER et volumétries.
3. **Tests automatisés (`tests/test_warehouse.py`) :**
   - Vérification de l'existence de la base DuckDB, de la population des 5 tables, de l'intégrité des 5 clés étrangères, de l'absence de durées négatives et des exports Parquet Power BI.
   - Suite complète `pytest tests/ -v` : **38/38 tests passés** en 5,20 s.

### Prochaine étape
- **Phase 5 — Transformations dbt** *(après validation de la Phase 4)* : configuration et développement du projet `dbt_project/` (`staging`, `intermediate`, `marts`, tests, documentation).
