# OPDI – Aviation Intelligence
## Plateforme de Business Intelligence pour l'analyse des performances aériennes et l'anticipation des perturbations opérationnelles

---

## 1. Présentation du projet

**OPDI – Aviation Intelligence** est une plateforme de Business Intelligence (BI) dédiée à l'analyse des performances aériennes, à l'étude des opérations aéroportuaires et à l'anticipation des perturbations opérationnelles.

Le projet s'appuie principalement sur les données ouvertes **OPDI v0.0.2**, issues du réseau OpenSky Network. Il exploite les trajectoires aériennes observées afin d'étudier les vols, les aéroports, les opérateurs et les comportements opérationnels.

La solution repose sur une architecture complète intégrant :

- Un processus ETL pour l'extraction, le nettoyage et la transformation des données.
- Un Data Warehouse organisé selon un modèle en étoile.
- Des transformations analytiques avec dbt.
- L'automatisation des traitements avec Apache Airflow.
- Des indicateurs clés de performance (KPI).
- Des modèles de Machine Learning pour la détection d'anomalies et l'analyse du trafic.
- Des tableaux de bord interactifs avec Power BI.
- Une plateforme web permettant de consulter les analyses et les résultats.

## 2. Objectifs du projet

Les principaux objectifs sont :

- Collecter et intégrer les données aéronautiques OPDI.
- Nettoyer et normaliser les données pour garantir leur qualité.
- Concevoir un Data Warehouse organisé autour d'un modèle en étoile.
- Mettre en place des transformations analytiques avec dbt.
- Automatiser les traitements avec Apache Airflow.
- Calculer des indicateurs clés de performance aéronautique.
- Détecter les comportements opérationnels inhabituels.
- Analyser et prévoir l'évolution du trafic aérien.
- Développer des tableaux de bord décisionnels avec Power BI.
- Mettre à disposition une plateforme web centralisant les analyses BI et ML.

## 3. Sources des données

### 3.1 OPDI v0.0.2 – OpenSky Network

La source principale est le jeu de données OPDI v0.0.2, basé sur les observations ADS-B.

Les données exploitées comprennent notamment :

- Les informations relatives aux vols.
- Les événements associés aux trajectoires.
- Les mesures de distance parcourue et de temps écoulé.

### 3.2 OurAirports

Des données de référence provenant d'OurAirports sont utilisées pour enrichir les informations relatives aux aéroports et aux infrastructures aéronautiques.

**Période étudiée :** janvier 2022 à septembre 2026.

## 4. Architecture globale du projet

L'architecture du projet suit une chaîne de traitement allant des sources de données jusqu'à la restitution des résultats.

| Couche | Technologies | Rôle |
|---|---|---|
| Sources de données | OPDI, OpenSky Network, OurAirports | Collecte des données aéronautiques |
| ETL | Python, Pandas, PyArrow | Extraction, nettoyage et transformation |
| Data Warehouse | DuckDB, SQL | Stockage analytique et modélisation dimensionnelle |
| Transformation analytique | dbt | Création des modèles analytiques et contrôles |
| Orchestration | Apache Airflow | Automatisation des traitements |
| Machine Learning | Scikit-learn, NumPy | Détection d'anomalies et analyse du trafic |
| Visualisation BI | Power BI | Tableaux de bord et indicateurs |
| Backend | Python, FastAPI | API REST et services applicatifs |
| Frontend | React, Vite | Interface web interactive |

### Architecture du flux de données

1. Collecte des données aéronautiques.
2. Nettoyage et normalisation.
3. Transformation et préparation des données.
4. Chargement dans le Data Warehouse.
5. Modélisation analytique avec dbt.
6. Automatisation avec Apache Airflow.
7. Analyse et calcul des KPI.
8. Exploitation des modèles de Machine Learning.
9. Visualisation dans Power BI et la plateforme web.

## 5. Organisation du projet

Le dépôt est organisé en plusieurs modules :

| Dossier | Description |
|---|---|
| `ingestion/` | Extraction, téléchargement et normalisation des données |
| `transformations/` | Nettoyage, contrôles qualité et préparation des données |
| `warehouse/` | Construction, validation et export du Data Warehouse |
| `dbt_project/` | Modèles de transformation analytique avec dbt |
| `airflow/` | DAGs et orchestration des traitements |
| `ml/` | Préparation des données, modèles et évaluation Machine Learning |
| `powerbi/` | Scripts liés à la préparation et à l'inspection des données Power BI |
| `power_bi/` | Rapport Power BI Desktop |
| `backend/` | API REST FastAPI, authentification et services applicatifs |
| `frontend/` | Application web React + Vite |
| `tests/` | Tests automatisés du pipeline et du Data Warehouse |
| `configuration/` | Fichiers de configuration |
| `docs/` | Documentation fonctionnelle et technique |
| `data/` | Données sources, intermédiaires et résultats des traitements |

## 6. Pipeline ETL et traitement des données

Le pipeline de traitement comprend les étapes suivantes :

### 6.1 Ingestion

Récupération des données OPDI et des données de référence OurAirports.

### 6.2 Normalisation

Harmonisation des schémas, des formats et des structures des fichiers.

### 6.3 Nettoyage

- Traitement des valeurs manquantes.
- Identification des incohérences.
- Contrôle des valeurs aberrantes.
- Vérification de la cohérence des données.

### 6.4 Transformation

Préparation des données pour les analyses métier et les traitements analytiques.

### 6.5 Chargement

Chargement des données transformées dans le Data Warehouse DuckDB.

### 6.6 Automatisation

Orchestration des différentes étapes du pipeline avec Apache Airflow.

## 7. Data Warehouse et modélisation dimensionnelle

Le Data Warehouse repose sur **DuckDB** et adopte une architecture dimensionnelle de type modèle en étoile.

Il comprend notamment :

### Table de faits

- `fact_flights` : table centrale contenant les informations relatives aux vols.

### Tables de dimensions

- `dim_date` : dimension temporelle.
- `dim_airport` : dimension des aéroports.
- `dim_aircraft` : dimension des aéronefs.
- `dim_operator` : dimension des opérateurs aériens.

Les modèles dbt permettent de réaliser des transformations supplémentaires, de structurer les données analytiques et de faciliter leur exploitation.

## 8. Modélisation analytique avec dbt

Le projet utilise dbt pour organiser les transformations analytiques et améliorer la qualité des données.

Les principales opérations comprennent :

- La création de modèles analytiques.
- La structuration des données métier.
- La validation des relations entre les tables.
- Les contrôles d'unicité et d'intégrité.
- Les tests de qualité des données.

## 9. Indicateurs clés de performance (KPI)

Le projet définit 27 KPI aéronautiques répartis en cinq axes d'analyse.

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

## 10. Machine Learning et anticipation des perturbations

Le projet intègre deux modèles de Machine Learning complémentaires pour analyser les opérations aériennes et étudier l'évolution du trafic.

### 10.1 Détection d'anomalies – Isolation Forest

Un modèle Isolation Forest est utilisé pour identifier les vols présentant des comportements opérationnels inhabituels.

Il exploite sept variables :

- Temps de taxi-out et taxi-in.
- Durée de vol et durée totale observée.
- Nombre de segments de vol en palier.
- Temps d'occupation des pistes.
- Distance parcourue.

Le modèle utilise un prétraitement avec RobustScaler et produit un score d'anomalie permettant de distinguer les comportements normaux des comportements inhabituels.

### 10.2 Prévision du trafic – Ridge Regression

Un modèle de régression Ridge est utilisé pour prévoir le nombre quotidien de vols.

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

### 10.3 Exploitation des résultats

Les deux modèles permettent :

- D'identifier les comportements opérationnels atypiques.
- D'étudier les tendances du trafic aérien.
- De repérer des signaux potentiels de congestion.
- D'apporter des éléments d'aide à l'analyse opérationnelle.

Les résultats constituent des indicateurs d'analyse et d'anticipation opérationnelle, et non des prédictions de retards officiels.

## 11. Visualisation et analyse avec Power BI

Power BI est utilisé pour exploiter les données du Data Warehouse et présenter les indicateurs sous forme de tableaux de bord interactifs.

Le rapport Power BI comprend cinq pages d'analyse :

### 11.1 Vue générale

Présentation des principaux indicateurs de l'activité aérienne et de l'évolution globale du trafic.

### 11.2 Aéroports

Analyse des performances et des mouvements des aéroports, avec une comparaison des volumes et des indicateurs opérationnels.

### 11.3 Opérateurs et avions

Analyse du trafic selon les opérateurs aériens et les types d'aéronefs.

### 11.4 Événements aéronautiques

Étude des événements associés aux trajectoires et des indicateurs liés aux opérations aériennes.

### 11.5 Machine Learning

Présentation des résultats de la détection d'anomalies et de l'analyse et de la prévision du trafic aérien.

Le rapport Power BI Desktop est disponible dans le dossier :

`power_bi/`

## 12. Plateforme web – OPDI Aviation Intelligence

Une application web a été développée afin de centraliser l'accès aux analyses aéronautiques et de proposer une interface interactive aux utilisateurs.

### 12.1 Technologies utilisées

**Frontend :**
- React.
- Vite.
- JavaScript.
- CSS.

**Backend :**
- Python.
- FastAPI.
- API REST.

**Sécurité :**
- Authentification JWT.
- Gestion des rôles et des autorisations (RBAC).

**Services analytiques :**
- Exploitation des données du Data Warehouse.
- Accès aux indicateurs BI.
- Services liés au Machine Learning.
- Services d'analyse et d'intelligence artificielle, selon les fonctionnalités disponibles.

### 12.2 Fonctionnalités de la plateforme

La plateforme propose notamment :

- Une interface de consultation des analyses aéronautiques.
- Des tableaux de bord consacrés aux performances des vols.
- Des analyses des aéroports, des opérateurs et des avions.
- Une consultation des événements aéronautiques.
- Un espace consacré aux résultats du Machine Learning.
- Un système d'authentification et de gestion des accès.

### 12.3 Architecture client-serveur

L'application repose sur une architecture séparant le frontend et le backend.

Le frontend React communique avec le backend FastAPI à travers des API REST.

Le backend assure le traitement des requêtes, l'accès aux données analytiques et l'exécution des services applicatifs.

## 13. Limites des données

Les données OPDI présentent certaines limites à prendre en compte dans l'interprétation des résultats :

- Les horaires prévisionnels des vols ne sont pas disponibles.
- Les retards officiels et leurs causes ne sont pas fournis.
- Les annulations et les déroutements confirmés ne sont pas disponibles.
- Les données météorologiques ne sont pas intégrées.
- La couverture ADS-B peut être incomplète.
- Certaines trajectoires peuvent contenir des fragments ou des durées anormales.
- Certains lots historiques présentent des problèmes de cohérence entre événements et mesures.

Par conséquent, le projet ne calcule pas les retards réels par rapport aux horaires programmés.

Les anomalies et les signaux de congestion sont étudiés comme des indicateurs opérationnels, et non comme des retards officiellement confirmés.

Pour plus de détails, consulter :

`docs/DATA_LIMITATIONS.md`

## 14. Tests et validation

Le projet dispose de tests automatisés avec Pytest couvrant notamment :

- L'extraction des données.
- La qualité et la validation des données.
- La normalisation des schémas.
- L'intégrité des jointures.
- La transformation des données métier.
- La structure et l'intégrité du Data Warehouse.
- La validation des exports destinés à Power BI.

Les résultats des tests doivent être vérifiés à partir de la dernière exécution.

Pour exécuter les tests :

```bash
python -m pytest tests/ -v
```

## 15. Installation et exécution

### 15.1 Prérequis

- Python 3.12 ou une version compatible.
- Git.
- Node.js et npm pour le frontend.
- Les dépendances Python du projet.
- Les dépendances Node.js du frontend.

### 15.2 Cloner le dépôt

```bash
git clone https://github.com/lina292/Projet_BI_OPDI.git
cd Projet_BI
```

Adapter le nom du dossier si nécessaire après le clonage.

### 15.3 Créer un environnement virtuel Python

```bash
python -m venv .venv
```

### 15.4 Activer l'environnement virtuel

Sous Windows PowerShell :

```powershell
.\.venv\Scripts\Activate.ps1
```

### 15.5 Installer les dépendances Python

```bash
pip install -r requirements.txt
```

### 15.6 Lancer le backend

Les commandes exactes dépendent de l'organisation du module backend et de sa configuration.

Exemple courant avec Uvicorn, à adapter au point d'entrée réel :

```bash
uvicorn main:app --reload
```

### 15.7 Installer les dépendances du frontend

```bash
cd frontend
npm install
```

### 15.8 Lancer le frontend

```bash
npm run dev
```

### 15.9 Exécuter les tests

Depuis la racine du projet :

```bash
python -m pytest tests/ -v
```

**Remarque :** les données volumineuses, les fichiers intermédiaires et certains fichiers générés ne sont pas nécessairement inclus dans le dépôt Git. Leur disponibilité est requise pour exécuter les traitements qui en dépendent.

## 16. Documentation

La documentation technique et fonctionnelle est disponible dans le dossier `docs/` :

| Fichier | Description |
|---|---|
| `BUSINESS_REQUIREMENTS.md` | Besoins métier |
| `DATA_DICTIONARY.md` | Dictionnaire des données |
| `DATA_LIMITATIONS.md` | Limites et contraintes des données |
| `DATA_SOURCE_ANALYSIS.md` | Analyse de la source de données |
| `DATA_WAREHOUSE_DESIGN.md` | Conception du Data Warehouse |
| `INITIAL_ARCHITECTURE.md` | Architecture initiale du projet |
| `WEB_PLATFORM_GUIDE.md` | Guide de lancement et de configuration de la plateforme web |

## 17. Technologies utilisées

| Technologie | Utilisation |
|---|---|
| Python | Développement des traitements de données et services backend |
| Pandas | Manipulation et analyse des données |
| PyArrow | Lecture et traitement des fichiers Parquet |
| DuckDB | Stockage analytique et Data Warehouse |
| SQL | Requêtes et calcul des indicateurs |
| dbt | Transformations analytiques |
| Apache Airflow | Orchestration des traitements |
| Scikit-learn | Modèles de Machine Learning |
| NumPy | Calculs numériques |
| FastAPI | Développement du backend et des API REST |
| React | Développement de l'interface web |
| Vite | Outil de développement frontend |
| Power BI | Visualisation et analyse décisionnelle |
| Pytest | Tests et validation |
| Git / GitHub | Gestion du code source et collaboration |

## 18. État et perspectives du projet

Le projet regroupe plusieurs composantes complémentaires :

- Un pipeline d'ingestion et de transformation des données aéronautiques.
- Un Data Warehouse dimensionnel avec DuckDB.
- Des transformations analytiques avec dbt.
- Une orchestration des traitements avec Apache Airflow.
- 27 KPI destinés à l'analyse des performances aériennes.
- Deux modèles de Machine Learning pour la détection d'anomalies et l'analyse du trafic.
- Un rapport Power BI organisé autour de cinq pages d'analyse.
- Une plateforme web développée avec React et FastAPI.

Les perspectives d'évolution comprennent notamment l'enrichissement des sources de données, l'amélioration des modèles prédictifs et le développement de nouvelles fonctionnalités d'aide à la décision.

---

## 19. Informations sur le projet

**Intitulé :** Conception d'une plateforme de Business Intelligence pour l'analyse des performances aériennes et l'anticipation des perturbations opérationnelles.

**Nom de la plateforme :** OPDI – Aviation Intelligence.

**Source principale :** OPDI v0.0.2 – OpenSky Network.

**Domaine :** Business Intelligence, Data Engineering, Data Warehouse, Machine Learning et développement web.