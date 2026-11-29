# Conception du Data Warehouse — Plateforme BI Aéronautique (OPDI)

**Phase :** 4 — Conception du Data Warehouse  
**Moteur local :** DuckDB (`data/warehouse/airline_warehouse.duckdb`)  
**Cible Cloud :** Snowflake (`warehouse/sql/snowflake_ddl.sql`)  
**Lot de référence validé :** Septembre 2026 (`1 639 154` vols)

---

## 1. Architecture en Étoile (Star Schema)

Le Data Warehouse adopte un modèle dimensionnel en étoile centré sur la table de faits **`fact_flights`** (grain : **1 ligne = 1 vol observé** identifié par `flight_id`), entourée de **4 dimensions conformes** :

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_FLIGHTS : "date_key"
    DIM_AIRPORT ||--o{ FACT_FLIGHTS : "departure_airport_key"
    DIM_AIRPORT ||--o{ FACT_FLIGHTS : "arrival_airport_key"
    DIM_AIRCRAFT ||--o{ FACT_FLIGHTS : "aircraft_key"
    DIM_OPERATOR ||--o{ FACT_FLIGHTS : "operator_key"

    DIM_DATE {
        INTEGER date_key PK
        DATE full_date
        INTEGER day
        INTEGER month
        INTEGER year
        INTEGER quarter
        INTEGER day_of_week
    }
    DIM_AIRPORT {
        INTEGER airport_key PK
        VARCHAR airport_code
        VARCHAR airport_name
        VARCHAR country
        VARCHAR airport_type
        DOUBLE latitude
        DOUBLE longitude
    }
    DIM_AIRCRAFT {
        INTEGER aircraft_key PK
        VARCHAR registration
        VARCHAR typecode
    }
    DIM_OPERATOR {
        INTEGER operator_key PK
        VARCHAR operator_code
    }
    FACT_FLIGHTS {
        BIGINT flight_key PK
        INTEGER date_key FK
        INTEGER departure_airport_key FK
        INTEGER arrival_airport_key FK
        INTEGER aircraft_key FK
        INTEGER operator_key FK
        VARCHAR flight_id
        VARCHAR callsign
        DOUBLE observed_duration_min
        DOUBLE taxi_out_min
        DOUBLE taxi_in_min
        DOUBLE airborne_v1_min
        DOUBLE airborne_v2_min
        DOUBLE max_distance_flown_nm
        DOUBLE max_time_passed_s
        TIMESTAMP takeoff_time
        TIMESTAMP landing_time
        DOUBLE runway_time_in_use_s
        BIGINT takeoff_count
        BIGINT landing_count
        BIGINT total_events
        BOOLEAN is_short_fragment
        BOOLEAN is_long_outlier
    }
```

---

## 2. Volumétrie et intégrité vérifiées (Septembre 2026)

| Table | Rôle | Lignes (réelles) | Intégrité des clés |
| :--- | :--- | :---: | :--- |
| `dim_date` | Calendrier (`dof`) | **30** | `0` orphelin |
| `dim_airport` | Aéroports (OACI + OurAirports) | **984** | `0` code départ/arrivée non trouvé |
| `dim_aircraft` | Flotte (`registration`, `typecode`) | **27 624** | `1 279 064` vols liés (`360 090` sans immatriculation source) |
| `dim_operator` | Compagnies (`icao_operator`) | **755** | `0` compagnie non trouvée |
| `fact_flights` | Table de faits principale | **1 639 154** | `0` durée négative |

---

## 3. Vues analytiques et couche Power BI

Les vues SQL définies dans [duckdb_views.sql](file:///c:/Users/dell/OneDrive/Desktop/Projet_BI/warehouse/sql/duckdb_views.sql) préparent les agrégations récurrentes :
- `v_airport_daily_perf` : mouvements quotidiens par aéroport, temps moyens de roulage (`taxi_out`, `taxi_in`) et d'occupation piste.
- `v_route_summary` : synthèse par paire origine-destination (`adep → ades`).
- `v_operator_summary` : synthèse par compagnie (`icao_operator`).

L'export vers Power BI ([export_powerbi.py](file:///c:/Users/dell/OneDrive/Desktop/Projet_BI/warehouse/export_powerbi.py)) génère 5 fichiers Parquet dans `data/processed/powerbi/`.

---

## 4. Commandes d'exécution (Windows PowerShell)

```powershell
.\.venv\Scripts\python warehouse/build_warehouse.py
.\.venv\Scripts\python warehouse/validate_warehouse.py
.\.venv\Scripts\python warehouse/export_powerbi.py
.\.venv\Scripts\python -m pytest tests/test_warehouse.py -v
```
