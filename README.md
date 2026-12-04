# Plateforme de Business Intelligence Aéronautique – OPDI

## 1. Présentation du projet

Ce projet consiste à concevoir et développer une plateforme de Business Intelligence (BI) dédiée à l'analyse des performances aériennes et à l'anticipation des perturbations opérationnelles.

Il s'appuie sur les données ouvertes **OPDI v0.0.2**, issues du réseau OpenSky Network, afin d'exploiter les trajectoires aériennes observées et d'étudier les opérations des vols et des aéroports.

La plateforme met en place une chaîne de traitement permettant de collecter, nettoyer, transformer, stocker et analyser les données aéronautiques. Elle produit des indicateurs de performance, des analyses statistiques et des résultats issus de modèles de Machine Learning.

## 2. Objectifs du projet

Les principaux objectifs sont :

- Collecter et intégrer les données aéronautiques OPDI.
- Nettoyer et normaliser les données pour garantir leur qualité.
- Concevoir un Data Warehouse organisé autour d'un modèle en étoile.
- Mettre en place des transformations analytiques avec dbt.
- Automatiser les traitements avec Apache Airflow.
- Calculer des indicateurs clés de performance (KPI).
- Détecter les anomalies opérationnelles.
- Prévoir l'évolution du trafic aérien.
- Préparer les données pour leur exploitation dans Power BI.

## 3. Sources des données

### OPDI v0.0.2 – OpenSky Network

La source principale est le jeu de données OPDI v0.0.2, basé sur les observations ADS-B.

Les données exploitées comprennent notamment :

- Les informations relatives aux vols.
- Les événements associés aux trajectoires.
- Les mesures de distance parcourue et de temps écoulé.

Des données de référence provenant d'OurAirports sont également utilisées pour enrichir les informations relatives aux aéroports.

**Période étudiée :** janvier 2022 à septembre 2026.

## 4. Architecture du projet

Le projet est organisé en plusieurs modules :

| Dossier | Description |
|---|---|
| `ingestion/` | Extraction, téléchargement et normalisation des données |
| `transformations/` | Nettoyage, contrôles qualité et préparation des données |
| `warehouse/` | Construction, validation et export du Data Warehouse |
| `dbt_project/` | Modèles de transformation analytique avec dbt |
| `airflow/` | DAGs et orchestration des traitements |
| `ml/` | Préparation des données, modèles et évaluation Machine Learning |
| `powerbi/` | Scripts liés à la préparation et à l'inspection des données Power BI |
| `power_bi/` | Rapport Power BI Desktop (`.pbix`) |
| `backend/` | API REST FastAPI, authentification JWT/RBAC, services DuckDB/ML/Power BI/IA |
| `frontend/` | Application web React + Vite (`src/`, build `dist/`, configuration Nginx/Docker) |
| `tests/` | Tests automatisés du pipeline, du Data Warehouse et de la plateforme web |
| `configuration/` | Fichiers de configuration |
| `docs/` | Documentation fonctionnelle et technique |
| `data/` | Données sources, intermédiaires et résultats des traitements |

## 5. Technologies utilisées

| Technologie | Utilisation |
|---|---|
| Python | Développement des traitements de données |
| Pandas | Manipulation et analyse des données |
| PyArrow | Lecture et traitement des fichiers Parquet |
| DuckDB | Stockage analytique et Data Warehouse |
| SQL | Requêtes et calcul des indicateurs |
| dbt | Transformations analytiques |
| Apache Airflow | Orchestration des traitements |
| Scikit-learn | Modèles de Machine Learning |
| NumPy | Calculs numériques |
| Pytest | Tests et validation |
| Power BI | Visualisation et analyse décisionnelle |

## 6. Pipeline de traitement des données

Le pipeline suit les principales étapes suivantes :

1. **Ingestion :** récupération des données OPDI et des données de référence.
2. **Normalisation :** harmonisation des schémas et des formats.
3. **Nettoyage :** traitement des valeurs manquantes, des incohérences et des anomalies.
4. **Transformation :** préparation des données pour l'analyse métier.
5. **Data Warehouse :** organisation des données dans un modèle en étoile avec DuckDB.
6. **Modélisation analytique :** création de modèles et de tables analytiques avec dbt.
7. **Orchestration :** automatisation des traitements avec Apache Airflow.
8. **Analyse :** calcul des KPI et exploitation des modèles de Machine Learning.
9. **Restitution :** préparation des données destinées à la visualisation dans Power BI.

## 7. Data Warehouse et modélisation dimensionnelle

Le Data Warehouse repose sur DuckDB et adopte une architecture dimensionnelle de type modèle en étoile.

Il comprend notamment :

- `fact_flights` : table centrale contenant les informations relatives aux vols.
- `dim_date` : dimension temporelle.
- `dim_airport` : dimension des aéroports.
- `dim_aircraft` : dimension des aéronefs.
- `dim_operator` : dimension des opérateurs aériens.

Les modèles dbt permettent de réaliser des transformations supplémentaires et de construire des tables analytiques destinées aux analyses métier.

## 8. Indicateurs clés de performance (KPI)

Le projet définit **27 KPI aéronautiques**, répartis en cinq axes d'analyse.

### Axe 1 – Trafic aérien
- Nombre total de vols observés.
- Évolution quotidienne, mensuelle et hebdomadaire du trafic.
- Classement des aéroports selon le volume de mouvements.
- Répartition du trafic par type d'aéroport.

### Axe 2 – Performance des aéroports
- Temps moyen et médian de taxi-out.
- Temps moyen et médian de taxi-in.
- Temps moyen d'occupation des pistes.
- Évolution du taxi-out dans les principaux aéroports.

### Axe 3 – Opérations et routes
- Routes les plus fréquentées.
- Distance moyenne parcourue.
- Durée moyenne des vols.
- Variabilité des durées de vol selon les routes.

### Axe 4 – Efficacité opérationnelle
- Couverture des événements clés.
- Taux de couverture du taxi-out.
- Distribution des temps de roulage.
- Identification des vols présentant un taxi-out prolongé.

### Axe 5 – Anomalies et perturbations
- Identification des trajectoires anormalement longues.
- Analyse des fragments de vols courts.
- Détection statistique des anomalies de taxi-out.
- Analyse des données manquantes et de la couverture des mesures.

Les requêtes SQL sont disponibles dans :

`warehouse/sql/kpi_implementations.sql`

## 9. Machine Learning et anticipation des perturbations

Le projet intègre deux modèles de Machine Learning complémentaires pour analyser les opérations aériennes et étudier l'évolution du trafic.

### 9.1 Détection d'anomalies – Isolation Forest

Un modèle **Isolation Forest** est utilisé pour identifier les vols présentant des comportements opérationnels inhabituels.

Il exploite sept variables :

- Temps de taxi-out et taxi-in.
- Durée de vol et durée totale observée.
- Nombre de segments de vol en palier.
- Temps d'occupation des pistes.
- Distance parcourue.

Le modèle utilise un prétraitement avec RobustScaler et produit un score d'anomalie permettant de classer les vols comme normaux ou anormaux.

### 9.2 Prévision du trafic – Ridge Regression

Un modèle de **régression Ridge** est utilisé pour prévoir le nombre quotidien de vols.

Il exploite plusieurs variables temporelles :

- Jour de la semaine et mois.
- Indicateur de week-end.
- Volumes observés 7 et 14 jours auparavant.
- Moyenne mobile sur 7 jours.

Les données sont séparées chronologiquement en deux ensembles : 80 % pour l'entraînement et 20 % pour le test.

Les performances sont évaluées à l'aide des métriques suivantes :

- MAE : erreur absolue moyenne.
- RMSE : racine de l'erreur quadratique moyenne.
- R² : coefficient de détermination.
- MAPE : erreur absolue moyenne en pourcentage.

### 9.3 Exploitation des résultats

Les deux modèles permettent :

- D'identifier les comportements opérationnels atypiques.
- D'étudier les tendances du trafic aérien.
- De repérer des signaux potentiels de congestion.

Les résultats constituent des indicateurs d'analyse et d'anticipation opérationnelle, et non des prédictions de retards officiels.

## 10. Limites des données

Les données OPDI présentent certaines limites à prendre en compte dans l'interprétation des résultats :

- Les horaires prévisionnels des vols ne sont pas disponibles.
- Les retards officiels et leurs causes ne sont pas fournis.
- Les annulations et les déroutements confirmés ne sont pas disponibles.
- Les données météorologiques ne sont pas intégrées.
- La couverture ADS-B peut être incomplète.
- Certaines trajectoires peuvent contenir des fragments ou des durées anormales.
- Certains lots historiques présentent des problèmes de cohérence entre événements et mesures.

Par conséquent, le projet ne calcule pas les retards réels par rapport aux horaires programmés. Les anomalies et les signaux de congestion sont étudiés comme des indicateurs opérationnels, et non comme des retards officiellement confirmés.

Pour plus de détails, consulter :

`docs/DATA_LIMITATIONS.md`

## 11. Tests et validation

Le projet dispose de tests automatisés avec Pytest couvrant notamment :

- L'extraction des données.
- La qualité et la validation des données.
- La normalisation des schémas.
- L'intégrité des jointures.
- La transformation des données métier.
- La structure et l'intégrité du Data Warehouse.
- La validation des exports destinés à Power BI.

**Dernière exécution vérifiée : 38 tests réussis, 0 échec.**

Pour exécuter les tests :

```bash
python -m pytest tests/ -v
```

## 12. Installation et exécution

### Prérequis

- Python 3.12 ou une version compatible.
- Git.
- Les dépendances Python du projet.

### Cloner le dépôt

```bash
git clone <URL_DU_DEPOT>
cd Projet_BI
```

### Créer un environnement virtuel

```bash
python -m venv .venv
```

### Activer l'environnement virtuel

Sous Windows PowerShell :

```powershell
.\.venv\Scripts\Activate.ps1
```

### Installer les dépendances

```bash
pip install -r requirements.txt
```

### Exécuter les tests

```bash
python -m pytest tests/ -v
```

**Remarque :** les données volumineuses et certains fichiers générés ne sont pas inclus dans le dépôt Git. Leur disponibilité est nécessaire pour exécuter les traitements qui en dépendent.

## 13. Documentation

La documentation technique et fonctionnelle est disponible dans le dossier `docs/` :

- `BUSINESS_REQUIREMENTS.md` : besoins métier.
- `DATA_DICTIONARY.md` : dictionnaire des données.
- `DATA_LIMITATIONS.md` : limites et contraintes des données.
- `DATA_SOURCE_ANALYSIS.md` : analyse de la source de données.
- `DATA_WAREHOUSE_DESIGN.md` : conception du Data Warehouse.
- `INITIAL_ARCHITECTURE.md` : architecture initiale du projet.
- `WEB_PLATFORM_GUIDE.md` : guide complet de lancement et de configuration de la plateforme web **OPDI – Aviation Intelligence** (`backend/` FastAPI + `frontend/` React).

## 14. État du projet

Le projet comprend des modules d'ingestion, de transformation, de modélisation analytique, de Data Warehouse et de tests automatisés.

Les développements comprennent également des traitements d'orchestration, deux modèles de Machine Learning et la préparation des données destinées à Power BI.

La validation automatisée réalisée a permis d'obtenir 38 tests réussis sans échec.

---

**Intitulé du projet :** Conception d'une plateforme de Business Intelligence pour l'analyse des performances aériennes et l'anticipation des perturbations opérationnelles.

**Source principale :** OPDI v0.0.2 – OpenSky Network.