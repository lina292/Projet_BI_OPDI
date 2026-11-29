# Rapport des Limites des Données OPDI & Stratégie d'Analyse des Perturbations (Phase 1)

**Objectif du document :** Répondre sans ambiguïté à la question centrale de la Phase 1 :  
> *« Quelles analyses peut-on réellement faire avec les données OPDI, et quelles données nous manquent pour anticiper les perturbations ? »*

---

## 1. Synthèse exécutive

OPDI v0.0.2 constitue une source ouverte exceptionnelle pour **mesurer la performance opérationnelle observée** (trafic, phases sol/air, occupation des pistes, efficacité verticale et horizontale sur l'espace aérien européen).  
En revanche, OPDI est issu exclusivement de **vecteurs d'état ADS-B observés (OpenSky Network)** : il décrit **ce qui s'est réellement passé dans les airs et au sol**, mais **ne contient aucune donnée de planification commerciale ni de cause externe**.

---

## 2. Données absentes critiques dans OPDI v0.0.2

| Donnée attendue pour l'analyse des retards/perturbations | Présence dans OPDI v0.0.2 | Impact analytique et règle métier stricte |
| :--- | :---: | :--- |
| **Horaires prévus (`STD`, `STA`, `ETD`, `ETA`, `CTOT`)** | **ABSENTE** | **Impossible de calculer un retard réel de départ ou d'arrivée.** Un retard est par définition `Horaire Réel - Horaire Prévu`. La durée observée (`last_seen - first_seen`) ne doit **jamais** être présentée comme un retard. |
| **Labels de perturbation / causes de retard (codes IATA, ATFM)** | **ABSENTE** | Impossible d'entraîner un modèle de **classification supervisée de retards** sans source externe ou fabrication illégitime de labels. |
| **Annulations et déroutements confirmés** | **ABSENTE** | Un vol manquant dans l'ADS-B peut être soit annulé, soit hors couverture transpondeur/récepteur. |
| **Conditions météorologiques (METAR, TAF, vent, orages, RVR)** | **ABSENTE** | Mentionné uniquement comme perspective future (`fastmeteo`) sur la Roadmap OPDI. Empêche d'attribuer directement une congestion ou un déroutement à la météo à partir d'OPDI seul. |
| **Émissions de CO₂ et consommation de carburant** | **ABSENTE** | Citée à titre conceptuel sur `/concepts`, mais absente des fichiers `measurements_*.parquet` réels (qui ne contiennent que `Distance flown (NM)` et `Time Passed (s)`). |
| **Événements d'attente en vol (*Holdings*) et franchissements FIR** | **ABSENTE** | Prévus sur la Roadmap future OPDI ; non extraits dans `v0.0.2`. |

---

## 3. Limites techniques et biais inhérents aux données réelles observées

### 3.1 Couverture ADS-B incomplète (surtout au sol et hors Europe)
- **~47 % à 51 % d'aéroports `adep`/`ades` manquants** dans `flight_list` (`51,25 %` ADEP NULL et `47,04 %` ADES NULL sur `202201` ; `46,32 %` / `41,49 %` sur échantillon `202609`) : seuls **30,20 %** des vols de `202201` disposent à la fois d'un départ et d'une arrivée identifiés.
- Les événements au sol (`entry-parking_position`, `entry-taxiway`, `entry-runway`) dépendent à la fois de la **couverture ADS-B basse altitude/sol d'OpenSky** et de la **complétude d'OpenStreetMap** sur chaque plateforme. Les comparaisons entre aéroports doivent donc tenir compte du taux de couverture local.

### 3.2 Artefacts d'identification de trajectoires et d'aéroports
- **Regroupement `icao24 + callsign` :** L'algorithme OPDI scinde les trajectoires en cas de coupure > 30 min (ou > 10 min sous 1 km). Lorsque le transpondeur reste actif ou que l'indicatif reste inchangé (ou `NULL`), certaines trajectoires atteignent des durées irréalistes (`413` vols > 12 h et `180` vols > 24 h en janvier 2022, jusqu'à **31 jours** !). Inversement, `9 779` trajectoires (1,20 %) durent moins de 1 minute (fragments ADS-B).
- **Affectation probabiliste `adep` / `ades` :** Dans v0.0.2, `adep`/`ades` sont estimés par intersection avec une grille H3 de **30 NM** sous 4 000 ft. Dans des zones denses (Londres, Paris, Île-de-France, Rhin-Ruhr), un appareil passant bas près d'un aéroport voisin peut générer des ambiguïtés (d'où `adep_p`/`ades_p`).

### 3.3 Dérive de schéma et rupture de jointure historique (`2022` vs `2026`)
- **Dérive de schéma (`2022–2024` vs `2026`) :** Changement de type des identifiants (`uint64` → `int64` signé), changement de type des horodatages (`timestamp[us]` → `string`), et suppression de la colonne `unix_time`.
- **Rupture d'intégrité `measurements ↔ flight_events` en `2022-01` :** Sur l'échantillon `20220101_20220111`, `0 %` des 7 859 738 mesures rejoignent `flight_events_20220101_20220111` (suite à une probable régénération DuckDB d'avril 2026 ayant modifié les hash `id` de `flight_events`), alors que sur `20260927_20261007`, **100,00 %** des 6 750 828 mesures rejoignent `flight_events`. Ce point impose de valider systématiquement l'intégrité référentielle à l'ingestion et de baser les analyses jointes `EVENT ↔ MEASUREMENT` sur les lots cohérents (`2026`).

---

## 4. Conséquences pour l'anticipation des perturbations et le Machine Learning

Puisque OPDI ne fournit **ni horaires prévus, ni retards confirmés, ni labels d'annulation, ni météo**, le module analytique et Machine Learning (Phase 8) ne doit **pas** prétendre prédire des « retards en minutes par rapport à l'horaire ». Il doit adopter une approche scientifique honnête structurée en trois axes complémentaires :

1. **Détection d'anomalies opérationnelles (Apprentissage non supervisé & statistique) :**
   - *Isolation Forest* / *Z-score robuste (MAD)* sur les durées de phase par route et type d'avion : détecter les **taxi-out anormalement longs**, **taxi-in congestionnés**, **occupations de piste inhabituelles (`opdi_time_in_use_s`)** et **durées de vol anormales** par rapport à la référence historique de la même route (`ADEP → ADES`).
   - Détection de **paliers en croisière/descente anormaux** (`level-start` / `level-end` fréquents ou prolongés, symptôme typique de congestion de secteur ou de mise en attente).
2. **Prévision de trafic et détection de saturation aéroportuaire (Séries temporelles) :**
   - Prévoir les volumes horaires/journaliers de départs et d'arrivées par aéroport et anticiper les créneaux de tension de capacité (débit horaire vs médiane historique).
3. **Indicateurs proxy transparents de perturbation opérationnelle :**
   - Un indice composite d'anomalie aéroportuaire (ex. hausse simultanée du taxi-out médian, de la variabilité des temps de roulage et du taux de paliers en approche) peut servir d'**alerte précoce de congestion/perturbation**, documenté explicitement comme **indicateur proxy non supervisé** (et non comme retard certifié).

---

## 5. Sources complémentaires identifiées (pour enrichissement futur)

Si le périmètre académique ou les phases ultérieures le permettent, les limites d'OPDI peuvent être comblées par trois sources ouvertes compatibles :
1. **EUROCONTROL ANS Performance (`ansperformance.eu/data/`) :** Statistiques officielles de ponctualité, retards ATFM aéroports/en-route et causes de retards agrégées par aéroport/jour.
2. **Données météorologiques historiques (NOAA ISD / Iowa State ASOS METAR) :** Vent, visibilité, plafond nuageux et phénomènes convectifs par code ICAO d'aéroport et horodatage.
3. **OpenSky Network (`opensky-network.org`) / Flight Plans :** Enrichissement ponctuel de trajectoires 5 secondes si nécessaire.
