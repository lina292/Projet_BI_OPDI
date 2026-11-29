# Dictionnaire de Données & Modèle Relationnel Réel OPDI (Phase 1)

**Source :** OPDI v0.0.2 (`flight_list`, `flight_events`, `measurements`) & OurAirports (`airports.csv`, `runways.csv`)  
**Vérification :** Basé sur l'inspection directe des fichiers Parquet (`202201`, `202407`, `202609`) et CSV réels.

---

## 1. Diagramme Entité-Association réel (ER Diagram)

```mermaid
erDiagram
    FLIGHT {
        bigint_or_uint64 id PK "Identifiant unique de trajectoire (hash 64-bit)"
        string icao24 "Adresse transpondeur ICAO 24 bits (hex)"
        string flt_id "Indicatif d'appel / callsign (ex: RYR2249)"
        timestamp_or_str dof "Date du vol (UTC)"
        string adep FK "Code ident aéroport départ estimé (51% NULL)"
        string ades FK "Code ident aéroport arrivée estimé (47% NULL)"
        string adep_p "Aéroports départ candidats (grille H3 30NM)"
        string ades_p "Aéroports arrivée candidats (grille H3 30NM)"
        string registration "Immatriculation avion"
        string model "Modèle commercial avion"
        string typecode "Code type ICAO (ex: B738, A320)"
        string icao_aircraft_class "Classe ICAO (ex: L2J)"
        string icao_operator "Code opérateur ICAO 3 lettres (ex: RYR, DLH)"
        timestamp_or_str first_seen "Premier vecteur d'état observé (UTC)"
        timestamp_or_str last_seen "Dernier vecteur d'état observé (UTC)"
        string version "Version algo (v2.0.0 ou v0.0.2)"
        bigint unix_time "Present uniquement 2022-2024 (absent 2026)"
    }

    EVENT {
        bigint_or_uint64 id PK "Identifiant unique d'événement"
        bigint_or_uint64 flight_id FK "Référence vers FLIGHT.id"
        string type "Type d'événement (30 types observés)"
        timestamp_or_str event_time "Horodatage UTC de l'événement"
        double longitude "Longitude WGS84 (degrés)"
        double latitude "Latitude WGS84 (degrés)"
        double altitude "Altitude barométrique (pieds, 4.4% NULL)"
        string source "Source trajectoire (OSN)"
        string version "Version algo (v0.0.2)"
        string info "JSON contextuel OpenStreetMap/OPDI ou vide"
    }

    MEASUREMENT {
        bigint_or_str id PK "Identifiant mesure (uint64 / str / int64 selon année)"
        bigint_or_str event_id FK "Référence vers EVENT.id (préfixé YYYYMMDD_ en 2022-2024)"
        string type "Distance flown (NM) ou Time Passed (s)"
        double value "Valeur numérique de la mesure"
        string version "Version algo (v0.0.2)"
    }

    AIRPORT {
        bigint id PK "ID interne OurAirports"
        string ident UK "Code identifiant principal (souvent ICAO)"
        string type "large_airport, medium_airport, heliport..."
        string name "Nom officiel de l'aéroport"
        double latitude_deg "Latitude ARP (WGS84)"
        double longitude_deg "Longitude ARP (WGS84)"
        bigint elevation_ft "Altitude terrain (pieds)"
        string continent "Code continent (EU, NA...)"
        string iso_country "Code pays ISO-2 (FR, DE, MA...)"
        string iso_region "Code région ISO"
        string municipality "Ville / municipalité"
        string scheduled_service "yes / no"
        string icao_code "Code ICAO (ajouté OurAirports)"
        string iata_code "Code IATA 3 lettres"
        string gps_code "Code GPS"
        string local_code "Code local"
    }

    RUNWAY {
        bigint id PK "ID interne piste OurAirports"
        bigint airport_ref FK "Référence vers AIRPORT.id"
        string airport_ident FK "Référence vers AIRPORT.ident"
        bigint length_ft "Longueur piste (pieds)"
        bigint width_ft "Largeur piste (pieds)"
        string surface "Revêtement (ASP, CON, GRS...)"
        bigint lighted "Balisage lumineux (0/1)"
        bigint closed "Piste fermée (0/1)"
        string le_ident "Identifiant seuil bas (ex: 09L)"
        double le_latitude_deg "Latitude seuil bas"
        double le_longitude_deg "Longitude seuil bas"
        double le_heading_degT "Cap vrai seuil bas (degrés)"
        string he_ident "Identifiant seuil haut (ex: 27R)"
        double he_latitude_deg "Latitude seuil haut"
        double he_longitude_deg "Longitude seuil haut"
        double he_heading_degT "Cap vrai seuil haut (degrés)"
    }

    FLIGHT ||--o{ EVENT : "génère (flight_id)"
    EVENT ||--o{ MEASUREMENT : "possède (event_id, intègre sur 2026)"
    AIRPORT ||--o{ FLIGHT : "départ (adep) / arrivée (ades)"
    AIRPORT ||--o{ RUNWAY : "dispose de (airport_ref)"
```

---

## 2. Dictionnaire détaillé des tables

### 2.1 Table `FLIGHT` (`flight_list_*.parquet`)
Grain : **1 ligne = 1 trajectoire identifiée par mois** (regroupement par `icao24` + `callsign`, découpée si coupure > 30 min ou > 10 min sous 1 km d'altitude).

| Colonne réelle | Type (2022–2024 DuckDB) | Type (2026 Arrow) | Nulls observés (`202201` complet) | Nulls observés (`202609` éch. 50k) | Description & remarques |
| :--- | :--- | :--- | :---: | :---: | :--- |
| `id` | `uint64` | `int64` (signé) | 0,00 % | 0,00 % | Clé primaire (hash 64-bit). Peut être négative en 2026 (`int64`). Normaliser en `VARCHAR` ou `BIGINT` signé/non-signé unifié. |
| `icao24` | `string` | `string` | 0,00 % | 0,00 % | Adresse hexadécimale 24 bits du transpondeur (ex. `4244dd`). |
| `flt_id` | `string` | `string` | 12,59 % (incl. vides) | 7,80 % | Indicatif de vol (*callsign*, ex. `'RYR2249 '`). **Contient des espaces de remplissage à droite (`TRIM` requis).** |
| `dof` | `timestamp[us]` | `string` | 0,00 % | 0,00 % | Date du vol (`YYYY-MM-DD 00:00:00`). |
| `adep` | `string` | `string` | **51,25 %** | 46,32 % | Code `ident` (OurAirports) de l'aéroport de départ le plus probable (algorithme H3 30 NM sous 4 000 ft). |
| `ades` | `string` | `string` | **47,04 %** | 41,49 % | Code `ident` (OurAirports) de l'aéroport d'arrivée le plus probable. |
| `adep_p` | `string` | `string` | 28,43 % (`NULL`) + `''` | 23,90 % (`NULL`) + `''` | Autres aéroports candidats au départ. Contient à la fois `NULL` et chaîne vide `''`. |
| `ades_p` | `string` | `string` | 28,43 % (`NULL`) + `''` | 23,90 % (`NULL`) + `''` | Autres aéroports candidats à l'arrivée. |
| `registration` | `string` | `string` | 8,11 % | 22,00 % | Immatriculation de l'aéronef (ex. `EI-GSI`). |
| `model` | `string` | `string` | 31,35 % | 45,16 % | Désignation modèle avion (ex. `Airbus A321-271NX`, `787 9`). |
| `typecode` | `string` | `string` | 8,23 % | 22,30 % | Code type ICAO (ex. `B738`, `A320`). *Orthographié `typecode`, et non `typdecode`.* |
| `icao_aircraft_class` | `string` | `string` | 11,86 % | 34,38 % | Classe ICAO (ex. `L2J`, `L1P`, `H2T`, `GRND`). |
| `icao_operator` | `string` | `string` | **41,86 %** | 56,57 % | Code compagnie ICAO à 3 lettres (ex. `RYR`, `THY`, `DLH`). |
| `first_seen` | `timestamp[us]` | `string` | 0,00 % | 0,00 % | Premier horodatage UTC observé pour la trajectoire. |
| `last_seen` | `timestamp[us]` | `string` | 0,00 % | 0,00 % | Dernier horodatage UTC observé pour la trajectoire. |
| `version` | `string` | `string` | 0,00 % | 0,00 % | `'v2.0.0'` en 2022–2024 vs `'v0.0.2'` en 2026. |
| `unix_time` | `int64` | *(absente)* | 0,00 % | *(N/A)* | Timestamp Unix (secondes) de `first_seen`. **Absente dans les fichiers 2026.** |

### 2.2 Table `EVENT` (`flight_events_*.parquet`)
Grain : **1 ligne = 1 événement opérationnel 4D (latitude, longitude, altitude, horodatage)** rattaché à un vol.

| Colonne réelle | Type (2022–2024) | Type (2026) | Nulls observés (éch. 50k) | Description & remarques |
| :--- | :--- | :--- | :---: | :--- |
| `id` | `uint64` | `int64` | 0,00 % | Identifiant unique d'événement. |
| `flight_id` | `uint64` | `int64` | 0,00 % | Clé étrangère vers `FLIGHT.id`. |
| `type` | `string` | `string` | 0,00 % | Catégorie de jalon (30 valeurs distinctes observées, tableau §2.3). |
| `event_time` | `timestamp[us]` | `string` | 0,00 % | Horodatage UTC de l'événement. |
| `longitude` | `double` | `double` | 0,00 % | Longitude WGS84 (degrés décimaux). |
| `latitude` | `double` | `double` | 0,00 % | Latitude WGS84 (degrés décimaux). |
| `altitude` | `double` | `double` | 4,42 % | Altitude barométrique en pieds (souvent `NULL` pour certains événements au sol). |
| `source` | `string` | `string` | 0,00 % | `'OSN'` (OpenSky Network). |
| `version` | `string` | `string` | 0,00 % | `'v0.0.2'`. |
| `info` | `string` | `string` | 0,00 % (chaîne `''` si vide) | Chaîne vide `''` pour les événements en vol ; JSON structuré pour les événements aéroportuaires. |

#### Structure réelle du JSON `EVENT.info` (événements aéroportuaires) :
```json
{
  "osm_id": 4841009,
  "osm_aeroway": "runway",
  "osm_ref": "10R/28L",
  "osm_airport": "EIDW",
  "opdi_time_in_use_s": 10,
  "osn_icao24": "478742",
  "osn_flight_id": "NOZ6CM  "
}
```
Valeurs observées pour `osm_aeroway` : `runway`, `taxiway`, `parking_position`, `apron`, `threshold`, `deicing_pad`, `hangar`.

### 2.3 Catalogue des 30 types d'événements réellement observés (`flight_events_20220101_20220111`, RG0)

| Catégorie | Types d'événements observés | Présent dans doc web `/methodology` |
| :--- | :--- | :---: |
| **Bornes de trajectoire** | `first_seen`, `last_seen` | Non listé dans le tableau |
| **Phases de vol (OpenAP)** | `take-off`, `top-of-climb`, `top-of-descent`, `landing`, `level-start`, `level-end` | Oui |
| **Franchissements FL** | `first-xing-fl50`, `last-xing-fl50`, `first-xing-fl70`, `last-xing-fl70`, `first-xing-fl100`, `last-xing-fl100`, `first-xing-fl245`, `last-xing-fl245` | Oui |
| **Infrastructures aéroport (H3 rés. 12 + OSM)** | `entry-runway`, `exit-runway`, `entry-taxiway`, `exit-taxiway`, `entry-parking_position`, `exit-parking_position` | Oui (`v0.0.2`) |
| **Infrastructures aéroport additionnelles** | `entry-apron`, `exit-apron`, `entry-threshold`, `exit-threshold`, `entry-deicing_pad`, `exit-deicing_pad`, `entry-hangar`, `exit-hangar` | Non listé dans le tableau |

### 2.4 Table `MEASUREMENT` (`measurements_*.parquet`)
Grain : **1 ligne = 1 métrique cumulée associée à 1 événement**.

| Colonne réelle | Type (2022) | Type (2024) | Type (2026) | Description & remarques |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `uint64` | `string` (`20240701__d_...`) | `int64` | Identifiant unique de la mesure. |
| `event_id` | `string` (`20220101_...`) | `string` (`20240701_...`) | `int64` | Clé étrangère vers `EVENT.id`. **Rupture de jointure en 2022-01 ; 100 % intègre en 2026-09.** |
| `type` | `string` | `string` | `string` | Exactement 2 valeurs : `'Distance flown (NM)'` et `'Time Passed (s)'`. |
| `value` | `double` | `double` | `double` | Valeur numérique cumulative depuis `first_seen` (`>= 0`). |
| `version` | `string` | `string` | `string` | `'v0.0.2'`. |

### 2.5 Tables de référence `AIRPORT` (`airports.csv`) & `RUNWAY` (`runways.csv`)
- **`AIRPORT`** (86 402 lignes, 19 colonnes) : `id`, `ident`, `type`, `name`, `latitude_deg`, `longitude_deg`, `elevation_ft`, `continent`, `iso_country`, `iso_region`, `municipality`, `scheduled_service`, `icao_code` *(présente dans le CSV réel bien qu'absente de l'ER OPDI)*, `iata_code`, `gps_code`, `local_code`, `home_link`, `wikipedia_link`, `keywords`.
- **`RUNWAY`** (49 913 lignes, 20 colonnes) : `id`, `airport_ref`, `airport_ident`, `length_ft`, `width_ft`, `surface`, `lighted`, `closed`, `le_ident`, `le_latitude_deg`, `le_longitude_deg`, `le_elevation_ft`, `le_heading_degT`, `le_displaced_threshold_ft`, `he_ident`, `he_latitude_deg`, `he_longitude_deg`, `he_elevation_ft`, `he_heading_degT`, `he_displaced_threshold_ft`.

---

## 3. Mapping Source-vers-Cible préliminaire (RAW → CLEANED → BUSINESS READY)

| Table Source | Zone `RAW` (Snowflake / DuckDB) | Zone `CLEANED` (Silver / dbt `staging`) | Cible `BUSINESS_READY` (Gold / Star Schema prévisionnel) |
| :--- | :--- | :--- | :--- |
| `flight_list_*.parquet` | `RAW.OPDI_FLIGHT_LIST` (+ `source_file`, `ingested_at`) | `CLEANED.STG_FLIGHTS` (`id` unifié en `VARCHAR`, `TRIM(flt_id)`, `NULLIF(..., '')`, timestamps normalisés UTC, flag `is_duration_outlier`) | `FACT_FLIGHTS`, `DIM_AIRCRAFT`, `DIM_OPERATOR`, `DIM_ROUTE`, `DIM_DATE`, `DIM_TIME` |
| `flight_events_*.parquet` | `RAW.OPDI_FLIGHT_EVENTS` (+ métadonnées) | `CLEANED.STG_FLIGHT_EVENTS` (parsing JSON `info` → `osm_airport`, `osm_aeroway`, `osm_ref`, `opdi_time_in_use_s`) | `FACT_FLIGHT_EVENTS`, `DIM_EVENT_TYPE`, `DIM_RUNWAY` |
| `measurements_*.parquet` | `RAW.OPDI_MEASUREMENTS` (+ métadonnées) | `CLEANED.STG_MEASUREMENTS` (normalisation `event_id`, contrôle intégrité vers `STG_FLIGHT_EVENTS`) | `FACT_FLIGHT_MEASUREMENTS` (et mesures agrégées dans `FACT_FLIGHTS`) |
| `airports.csv` | `RAW.OURAIRPORTS_AIRPORTS` | `CLEANED.STG_AIRPORTS` (typage strict, filtre optionnel continent/type) | `DIM_AIRPORT` |
| `runways.csv` | `RAW.OURAIRPORTS_RUNWAYS` | `CLEANED.STG_RUNWAYS` (typage booléens `lighted`/`closed`, conversions pieds→mètres) | `DIM_RUNWAY` |
