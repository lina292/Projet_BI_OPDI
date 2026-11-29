# Analyse des Sources de Données OPDI (Phase 1)

**Projet :** Plateforme de Business Intelligence pour l'analyse des performances aériennes et l'anticipation des perturbations  
**Source étudiée :** Open Performance Data Initiative (OPDI) — EUROCONTROL PRC / OpenSky Network (OSN) & OurAirports  
**Date d'audit :** 2026-11-29  

---

## 1. Contexte de l'audit et méthodologie d'inspection

Conformément à la méthodologie du projet, aucune colonne ni relation n'a été supposée a priori. L'étude s'appuie sur :
1. **L'inspection des pages officielles OPDI** (`https://www.opdi.aero/`, `/data`, `/concepts`, `/methodology`, `/data-preview`, `/roadmap`, `/about`).
2. **L'inspection programmatique directe des fichiers Parquet et CSV réels** via PyArrow, DuckDB et requêtes HTTP `Range` partielles (sans charger l'intégralité des fichiers en mémoire) ainsi que le profilage complet d'un échantillon local représentatif (`flight_list_202201.parquet`, `airports.csv`, `runways.csv`) et le contrôle de jointure complet sur la tranche `20260927_20261007` + `flight_list_202609.parquet`.

---

## 2. Inventaire complet des datasets disponibles

Le portail officiel OPDI (`v0.0.2`, mis à jour en octobre 2026) couvre la période **janvier 2022 – septembre 2026** (zone géographique élargie Europe : bounding box ADS-B OpenSky Network `SW=[-25.86653, 26.74617]` à `NE=[49.65699, 70.25976]`, granularité des vecteurs d'état source = 5 secondes).

| Entité / Dataset | Source officielle | Format | Granularité de partition | Nb fichiers (01/2022–09/2026) | Période couverte | Fréquence de mise à jour |
| :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| **`FLIGHT` (`flight_list`)** | OPDI (OSN / PRC) | Apache Parquet | Mensuelle (`flight_list_{YYYYMM}.parquet`) | **57** | 01/2022 – 09/2026 | ~Bimestrielle (Roadmap OPDI) |
| **`EVENT` (`flight_events`)** | OPDI (OSN / PRC) | Apache Parquet | Décadaire / 10 jours (`flight_events_{YYYYMMDD}_{YYYYMMDD+10}.parquet`) | **174** | 01/01/2022 – 30/09/2026 | ~Bimestrielle |
| **`MEASUREMENT` (`measurements`)** | OPDI (OSN / PRC) | Apache Parquet | Décadaire / 10 jours (`measurements_{YYYYMMDD}_{YYYYMMDD+10}.parquet`) | **174** | 01/01/2022 – 30/09/2026 | ~Bimestrielle |
| **`AIRPORT` (`airports.csv`)** | OurAirports (lié par OPDI) | CSV (UTF-8) | Fichier unique mondial | **1** | Référentiel courant | Continue (communautaire) |
| **`RUNWAY` (`runways.csv`)** | OurAirports (lié par OPDI) | CSV (UTF-8) | Fichier unique mondial | **1** | Référentiel courant | Continue (communautaire) |
| **`TRAJECTORY` (State Vectors)** | OpenSky Network (OSN) | API / Trino externe | Non inclus dans les fichiers OPDI v0.0.2 | Externe | Historique OSN | Requiert accès OSN dédié |

**URL de base de téléchargement automatisé OPDI v0.0.2 :**
- `https://www.eurocontrol.int/performance/data/download/OPDI/v002/flight_list/flight_list_{YYYYMM}.parquet`
- `https://www.eurocontrol.int/performance/data/download/OPDI/v002/flight_events/flight_events_{YYYYMMDD}_{YYYYMMDD_next10}.parquet`
- `https://www.eurocontrol.int/performance/data/download/OPDI/v002/measurements/measurements_{YYYYMMDD}_{YYYYMMDD_next10}.parquet`
- `https://davidmegginson.github.io/ourairports-data/airports.csv`
- `https://davidmegginson.github.io/ourairports-data/runways.csv`

*(Note : chaque intervalle de 10 jours dans `flight_events` et `measurements` couvre les dates de `YYYYMMDD` inclus jusqu'à `YYYYMMDD_next10` exclu.)*

---

## 3. Évaluation du volume réel des données

Le portail OPDI annonce globalement **+79 millions de vols**, **+1,9 milliard d'événements** et **+3,8 milliards de mesures**.  
Un échantillonnage de 10 fichiers par table répartis entre 2022 et 2026 (via requêtes HTTP `HEAD`) ainsi que l'inspection exacte des métadonnées Parquet donnent les volumes suivants :

| Dataset | Nb fichiers | Taille min / fichier | Taille max / fichier | Taille moyenne / fichier | Volume total estimé (Parquet compressé) | Lignes observées sur fichiers inspectés |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`flight_list`** | 57 | 19,3 Mo | 52,7 Mo | 38,1 Mo | **~2,12 Go** | `202201` : 814 040 \| `202407` : 1 500 819 \| `202609` : 1 639 154 |
| **`flight_events`** | 174 | 180,9 Mo | 522,7 Mo | 296,3 Mo | **~50,35 Go** | `20220101` : 6 553 303 \| `20240709` : 12 752 546 \| `20260917` : 13 799 871 \| `20260927` : 5 163 617 |
| **`measurements`** | 174 | 137,9 Mo | 414,8 Mo | 235,4 Mo | **~40,00 Go** | `20220101` : 7 859 738 \| `20240709` : 17 292 420 \| `20260917` : 18 394 282 \| `20260927` : 6 750 828 |
| **`airports.csv`** | 1 | 12,17 Mo | 12,17 Mo | 12,17 Mo | **12,17 Mo** | 86 402 aéroports (dont 12 652 en Europe, 995 moy./grands en Europe) |
| **`runways.csv`** | 1 | 3,90 Mo | 3,90 Mo | 3,90 Mo | **3,90 Mo** | 49 913 pistes (couvrant 42 461 aéroports) |
| **TOTAL** | **407** | — | — | — | **~92,48 Go** | **> 5,8 milliards de lignes** (décompressé estimé : ~450–600 Go) |

---

## 4. Découvertes critiques sur les schémas réels et la qualité des données

L'inspection directe des fichiers Parquet entre 2022, 2024 et 2026 a révélé **quatre faits majeurs** invisibles dans la documentation web :

### 4.1 Dérive de schéma (*Schema Drift*) entre les lots 2022–2024 et 2026
Les fichiers `2022` et `2024` inspectés pour `flight_list` et `flight_events` ont été régénérés avec **DuckDB (v1.4.4 / v1.5.1)** (date HTTP `Last-Modified` en avril 2026), tandis que les fichiers `2026` (et `measurements_202407`) ont été écrits par **parquet-cpp-arrow 18.1.0** :
- **`flight_list`** : `202201` / `202407` contiennent **17 colonnes** (`id: uint64`, `dof/first_seen/last_seen: timestamp[us]`, colonne additionnelle `unix_time: int64`, `version='v2.0.0'`). `202609` contient **16 colonnes** (`unix_time` supprimée, `id: int64` signé avec valeurs négatives, `dof/first_seen/last_seen: string`, `version='v0.0.2'`).
- **`flight_events`** : `202201` / `202407` ont `id: uint64`, `flight_id: uint64`, `event_time: timestamp[us]`. `202609` a `id: int64`, `flight_id: int64`, `event_time: string`.
- **`measurements`** : `202201` a `id: uint64`, `event_id: string` (`'YYYYMMDD_<id>'`). `202407` a `id: string` (`'YYYYMMDD__d_<id>'`), `event_id: string`. `202609` a `id: int64`, `event_id: int64` (entier signé sans préfixe date).
- **Correction orthographique par rapport au diagramme ER du site** : le nom réel de la colonne dans tous les fichiers Parquet est **`typecode`** (et non `typdecode`), et tous les noms de colonnes sont en **minuscules** (`adep`, `ades`, `dof`).

### 4.2 Écarts par rapport à la documentation conceptuelle OPDI
- **Types d'événements réellement présents :** Alors que la documentation méthodologique liste 14 types principaux (+6 aéroports = 20), **30 types distincts** ont été observés dans `flight_events_20220101_20220111` (RG0, 1 001 472 lignes), incluant notamment `first_seen`, `last_seen`, `entry-apron`, `exit-apron`, `entry-threshold`, `exit-threshold`, `entry-deicing_pad`, `exit-deicing_pad`, `entry-hangar`, `exit-hangar`.
- **Champ `info` JSON très riche sur les événements au sol :** Les événements `entry-*` / `exit-*` (piste, taxiway, parking, apron, threshold) contiennent un JSON structuré : `{"osm_id": ..., "osm_aeroway": "runway", "osm_ref": "10R/28L", "osm_airport": "EIDW", "opdi_time_in_use_s": 10, "osn_icao24": "478742", "osn_flight_id": "NOZ6CM  "}`. La métrique `opdi_time_in_use_s` permet directement de mesurer les temps d'occupation de piste, de roulage sur taxiway ou de stationnement.
- **Mesures réellement présentes :** Seules **2 mesures** existent dans OPDI v0.0.2 : `Distance flown (NM)` et `Time Passed (s)` (avec un `P` majuscule). Les **émissions de CO₂**, la **consommation de carburant** et les **événements de holding** mentionnés sur `/concepts` ne sont **pas** encore présents dans les fichiers Parquet v0.0.2.

### 4.3 Profil de qualité mesuré sur `flight_list_202201.parquet` (814 040 vols complets)

| Indicateur mesuré | Valeur exacte | Part (%) | Diagnostic & cause probable |
| :--- | :---: | :---: | :--- |
| Lignes totales / `id` distincts | 814 040 / 814 040 | 100,00 % unique | Aucun doublon sur la clé primaire `id` |
| `flt_id` manquant ou vide | 102 510 | 12,59 % | Vols sans indicatif d'appel diffusé ; espaces en fin de chaîne (`'RYR2249 '`) |
| `adep` manquant (`NULL`) | 417 167 | **51,25 %** | Trajectoires captées en vol (> 4 000 ft) ou hors couverture sol OSN |
| `ades` manquant (`NULL`) | 382 946 | **47,04 %** | Idem à l'arrivée |
| `adep` ET `ades` tous deux renseignés | 245 818 | **30,20 %** | Seuls ~30 % des vols ont une paire origine-destination complète |
| Ni `adep` ni `ades` renseignés | 231 891 | **28,49 %** | Survols purs ou segments courts haute altitude |
| `icao_operator` manquant | 340 768 | **41,86 %** | Aviation générale, militaire ou opérateur non décodé |
| `registration` / `typecode` / `model` manquants | 8,11 % / 8,23 % / 31,35 % | — | Dépend de la base de métadonnées aéronefs OSN |
| Durées négatives (`last_seen < first_seen`) | 0 | 0,00 % | Cohérence chronologique respectée |
| Durées extrêmes `> 12 h` / `> 24 h` | 413 / 180 | 0,05 % / 0,02 % | Max = 44 639,83 min (~31 jours) dû au regroupement `icao24+callsign` sans coupure > 30 min |
| Durées très courtes `< 1 min` / `< 5 min` | 9 779 / 15 959 | 1,20 % / 1,96 % | Fragments ADS-B ou tests au sol |

*(Sur un échantillon de 50 000 lignes de `flight_list_202609.parquet`, les taux de nulls restent comparables : `adep` 46,32 %, `ades` 41,49 %, `icao_operator` 56,57 %, `registration` 22,00 %.)*

### 4.4 Intégrité référentielle vérifiée

| Relation testée | Périmètre vérifié | Taux de correspondance | Constat |
| :--- | :--- | :---: | :--- |
| `RUNWAY.airport_ref → AIRPORT.id` | 49 913 / 49 913 pistes | **100,00 %** | Intégrité parfaite |
| `FLIGHT.adep / ades → AIRPORT.ident` | `flight_list_202201` (complet) | **99,89 %** (ADEP) / **99,86 %** (ADES) | Seuls 442 ADEP et 593 ADES (7 codes distincts comme `EGXP`, `LROV`, `UUBM`) absents du CSV 2026 |
| `EVENT.flight_id → FLIGHT.id` (2022-01) | 10 000 événements (`RG0`) vs `202201` | **100,00 %** | Jointure intègre |
| `EVENT.flight_id → FLIGHT.id` (2026-09) | 5 163 617 événements (`20260927`) vs `202609` | **100,00 %** | Jointure intègre |
| `MEASUREMENT.event_id → EVENT.id` (**2022-01**) | 7 859 738 mesures vs 6 553 303 événements | **0,00 % (0 match !)** | **Rupture de clé** sur le lot 2022-01 (désynchronisation entre `event_id` `'20220101_...'` et `flight_events.id` régénérés sous DuckDB en avril 2026) |
| `MEASUREMENT.event_id → EVENT.id` (**2026-09**) | 6 750 828 mesures vs 5 163 617 événements (`20260927`) | **100,00 %** | **Jointure parfaite** sur le lot récent 2026-09 |

---

## 5. Capacités d'analyse réelles et recommandation d'échantillon

### Ce que l'on peut réellement analyser avec OPDI v0.0.2
1. **Analyse du trafic aérien** : volumes quotidiens/mensuels, saisonnalité, top aéroports (`EHAM`, `EDDF`, `LFPG`, `LEMD`, `LTFM`, `EGLL` en tête sur `202201`), top opérateurs (`RYR`, `THY`, `DLH`, `AFR`...), types d'avions et classes ICAO.
2. **Analyse des phases opérationnelles au sol et en vol** : durées réelles de `taxi-out` (`first_seen` / `exit-parking_position` → `take-off`), `taxi-in` (`landing` → `entry-parking_position` / `last_seen`), phase aérienne (`take-off` → `landing`), durée bloc observée (`last_seen - first_seen`).
3. **Utilisation des infrastructures aéroportuaires** : fréquentation et temps d'occupation des pistes (`opdi_time_in_use_s` sur `entry-runway`/`exit-runway`), taxiways, parkings et postes de dégivrage (`entry-deicing_pad`) via le champ JSON `info` enrichi par `runways.csv`.
4. **Efficacité horizontale et verticale** : distances parcourues (`Distance flown (NM)`), temps écoulés (`Time Passed (s)`), nombre et durée des paliers intermédiaires (`level-start` / `level-end`, indicateurs d'inefficacité verticale en montée/descente), altitudes de croisière et franchissements de niveaux de vol (`FL50`, `FL70`, `FL100`, `FL245`).
5. **Détection d'anomalies opérationnelles et prévision de trafic** : repérage statistique ou non supervisé des durées anormales, roulages excessifs, congestion de piste, fragmentation de trajectoires ou ruptures de trafic aéroportuaire.

### Échantillon réel représentatif recommandé pour la Phase 3+
Compte tenu de la rupture `measurements ↔ flight_events` constatée sur `2022-01` et de l'intégrité à 100 % vérifiée sur `2026-09`, il est recommandé de bâtir et valider la v1 complète du pipeline sur **l'échantillon réel représentatif de septembre 2026** :
- `flight_list_202609.parquet` (47,44 Mo — 1 639 154 vols)
- `flight_events_20260927_20261007.parquet` (176,88 Mo — 5 163 617 événements)
- `measurements_20260927_20261007.parquet` (129,43 Mo — 6 750 828 mesures)
- `airports.csv` (12,17 Mo) & `runways.csv` (3,90 Mo)

Le pipeline d'ingestion et de nettoyage devra néanmoins supporter nativement **les deux variantes de schéma (2022–2024 et 2026)** afin de rester évolutif sur l'ensemble de l'historique `2022–2026`.
