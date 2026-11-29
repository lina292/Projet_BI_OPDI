# Spécification des Besoins Métier & Framework KPI (Phase 2)

**Projet :** Plateforme de Business Intelligence pour l'analyse des performances aériennes et l'anticipation des perturbations  
**Source de données :** OPDI v0.0.2 (EUROCONTROL PRC / OpenSky Network) & OurAirports  
**Date :** 2026-11-29  
**Statut :** À valider avant le démarrage de la Phase 3 (Data Engineering & ETL/ELT)

---

## 1. Contexte métier, objectifs et garde-fous analytiques

### 1.1 Positionnement métier
La plateforme s'adresse à une **direction des opérations aériennes / gestionnaire d'aéroport / analyste ATM (Air Traffic Management)**. Elle vise à transformer les traces événementielles et trajectoires issues de l'ADS-B (OPDI v0.0.2) en indicateurs fiables pour :
1. Mesurer l'activité aérienne (vols, aéroports, compagnies, flottes).
2. Suivre la performance des opérations au sol et en vol (roulage, occupation des pistes, croisière).
3. Évaluer l'efficacité horizontale et verticale des trajectoires.
4. Détecter les comportements opérationnels anormaux et les tensions aéroportuaires.

### 1.2 Constats empiriques guidant les formules (issus du lot `20260927_20261007`)
L'audit complémentaire mené sur **5 163 617 événements** (`209 807` vols distincts) de `flight_events_20260927_20261007.parquet` montre que la couverture des événements varie fortement selon le jalon :
- `first_seen` / `last_seen` : **209 807 vols (100,0 %)** — exactement 1 événement de chaque par vol.
- `level-start` / `level-end` : **175 518 vols (83,7 %)**.
- `top-of-climb` / `top-of-descent` : **123 591 / 122 922 vols (~58,8 %)**.
- `entry-runway` / `exit-runway` (H3 rés. 12 + OSM) : **99 110 vols (47,2 %)**.
- `entry-taxiway` / `exit-taxiway` : **29 564 vols (14,1 %)**.
- `take-off` / `landing` (détection de phase OpenAP) : **7 628 / 7 266 vols (~3,5 %)**, avec parfois plusieurs occurrences par vol (moyenne ~2,9 `take-off` et ~2,1 `landing` sur les vols concernés, ex. vols d'entraînement ou oscillations ADS-B).
- Paire stricte `exit-parking_position → take-off` : **596 vols (0,28 %)** ; paire stricte `landing → entry-parking_position` : **272 vols (0,13 %)**.

> **Conséquence majeure :** Les indicateurs sol et vol doivent être formulés avec des **règles d'appariement strictes et transparentes**, en distinguant lorsque nécessaire les **jalons OpenAP stricts** (faible couverture) des **jalons d'infrastructure H3/OSM** (`entry-runway` / `exit-runway`, couverture ~47 %), et sans jamais assimiler une durée observée à un retard commercial.

---

## 2. Questions métier principales (Axes A à E)

| Axe | Code | Question métier principale |
| :--- | :---: | :--- |
| **A. Performances des vols** | `Q-A1` | Combien de vols sont effectués sur une période donnée (jour, semaine, mois) et comment le trafic évolue-t-il ? |
| | `Q-A2` | Quels aéroports et quelles paires origine-destination (`ADEP → ADES`) concentrent le trafic le plus élevé ? |
| | `Q-A3` | Quels opérateurs (`icao_operator`) et types d'aéronefs (`typecode`, `icao_aircraft_class`) ont la plus forte activité ? |
| | `Q-A4` | Quelles sont les plages horaires et jours de pointe (départs vs arrivées) ? |
| **B. Performances des aéroports** | `Q-B1` | Quel est le débit total (départs, arrivées, ratio D/A) de chaque aéroport ? |
| | `Q-B2` | Comment les pistes (`osm_ref` / `RUNWAY`) sont-elles utilisées (répartition du trafic et temps d'occupation) ? |
| | `Q-B3` | Quels temps d'utilisation des parkings, aires de trafic (`apron`) et postes de dégivrage observe-t-on ? |
| **C. Performances opérationnelles** | `Q-C1` | Quelle est la durée observée des vols (bloc-à-bloc observé) et de la phase aérienne ? |
| | `Q-C2` | Quelles sont les durées moyennes/médianes de `taxi-out` et de `taxi-in` selon les aéroports ? |
| | `Q-C3` | Quels événements opérationnels sont les plus fréquents et comment se répartissent les durées entre phases ? |
| **D. Efficacité des vols** | `Q-D1` | Quelle est la distance moyenne parcourue (`Distance flown (NM)`) et le temps écoulé (`Time Passed (s)`) par vol et par route ? |
| | `Q-D2` | Comment les opérateurs et types d'avions se comparent-ils en durée, vitesse sol moyenne et distance sur une même route ? |
| | `Q-D3` | Quelle est l'ampleur de l'inefficacité verticale (paliers intermédiaires `level-start → level-end` en montée/descente) ? |
| **E. Perturbations & anomalies** | `Q-E1` | Quels vols présentent des durées totales, de roulage ou de phase aérienne statistiquement anormales ? |
| | `Q-E2` | Quels aéroports présentent des comportements inhabituels (hausse du temps d'occupation piste, congestion au roulage, variabilité élevée) ? |
| | `Q-E3` | Quelles séquences ou fréquences d'événements anormaux observe-t-on (multi-décollages, excès de paliers, trajectoires fragmentées) ? |
| | `Q-E4` | L'historique opérationnel permet-il de prévoir la charge de trafic aéroportuaire et d'anticiper des zones de tension ? |

---

## 3. Catalogue détaillé des KPI calculables avec OPDI v0.0.2

### Règles transverses de nettoyage et d'unification (pré-calcul)
Avant tout calcul de KPI :
- **RG-01 (Unification de schéma 2022–2026) :** Convertir `FLIGHT.id`, `EVENT.id`, `EVENT.flight_id`, `MEASUREMENT.id`, `MEASUREMENT.event_id` en type homogène (`VARCHAR` ou `BIGINT` selon moteur, avec extraction `split_part(event_id, '_', 2)` pour `measurements` 2022–2024) ; parser `dof`, `first_seen`, `last_seen`, `event_time` en `TIMESTAMP_NTZ` UTC.
- **RG-02 (Standardisation chaînes) :** Appliquer `TRIM()` sur `flt_id` et `info.osn_flight_id` ; convertir les chaînes vides `''` (ex. `adep_p`, `ades_p`, `info`) en `NULL`.
- **RG-03 (Filtrage des trajectoires aberrantes) :** Calculer `observed_duration_min = DATEDIFF('second', first_seen, last_seen) / 60.0`. Marquer :
  - `is_short_fragment = TRUE` si `observed_duration_min < 5` (ou `< 1` min pour fragments critiques).
  - `is_long_outlier = TRUE` si `observed_duration_min > 720` (12 h, couverture Europe ; ou `> 1440` min = 24 h).
  - **Règle :** Les KPI de durée moyenne/médiane excluent `is_short_fragment` et `is_long_outlier` (tout en conservant un KPI dédié de comptage de ces anomalies).
- **RG-04 (Unicité des jalons par vol) :** Lorsqu'un vol possède plusieurs événements `take-off` ou `landing`, utiliser le **premier** `take-off` (`MIN(event_time)`) pour les bornes de départ et le **dernier** `landing` (`MAX(event_time)`) pour l'arrivée (ou filtrer sur les vols à 1 seul `take-off` et 1 seul `landing` pour les études de phase strictes).
- **RG-05 (Extraction JSON `EVENT.info`) :** Extraire `osm_airport`, `osm_aeroway`, `osm_ref`, `opdi_time_in_use_s` (casté en `DOUBLE`/`INTEGER`, avec vérification `>= 0`).

---

### Axe A — KPI de trafic et performances des vols

| ID | Nom du KPI | Questions | Formule exacte | Tables & Colonnes sources | Nettoyage & Calcul | Agrégation & Visuel | Limites |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **`KPI-T01`** | **Nombre total de vols observés** | `Q-A1` | $\text{COUNT}(\text{DISTINCT } \text{FLIGHT.id})$ | `FLIGHT (id, dof)` | Exclure doublons sur `id` ; option de filtre hors `is_short_fragment` | Jour, Mois, Année ; *Card + Courbe temporelle* | Inclut les survols sans `adep`/`ades` et les fragments ADS-B |
| **`KPI-T02`** | **Volume de vols par aéroport (Départs / Arrivées)** | `Q-A2`, `Q-B1` | $\text{Départs} = \sum \mathbb{I}(\text{adep} = A)$ ; $\text{Arrivées} = \sum \mathbb{I}(\text{ades} = A)$ ; $\text{Total} = \text{Départs} + \text{Arrivées}$ | `FLIGHT (id, adep, ades)`, `AIRPORT (ident, name, iso_country)` | Jointure `adep = AIRPORT.ident` et `ades = AIRPORT.ident` ; ignorer `NULL` | Aéroport, Pays, Jour ; *Bar chart + Carte géographique* | ~47–51 % des vols ont `adep` ou `ades` `NULL` (couverture sol OSN) |
| **`KPI-T03`** | **Volume de vols par opérateur** | `Q-A3` | $\text{COUNT}(\text{DISTINCT } \text{FLIGHT.id})$ groupé par `icao_operator` | `FLIGHT (id, icao_operator)` | Regrouper `NULL` sous `'UNKNOWN'` ; afficher part avec opérateur identifié | Opérateur, Mois ; *Top-N Bar chart + Treemap* | `icao_operator` absent sur ~42–57 % des trajectoires |
| **`KPI-T04`** | **Trafic par route (`ADEP → ADES`)** | `Q-A2` | $\text{COUNT}(\text{DISTINCT } \text{FLIGHT.id})$ groupé par `(adep, ades)` | `FLIGHT (id, adep, ades)` | Filtrer `adep IS NOT NULL AND ades IS NOT NULL` | Route, Mois ; *Tableau Top Routes + Sankey/Carte* | Ne couvre que **~30,2 %** des vols (ceux ayant à la fois `adep` et `ades`) |
| **`KPI-T05`** | **Variation temporelle du trafic (%)** | `Q-A1` | $\frac{\text{Vols}_{t} - \text{Vols}_{t-1}}{\text{Vols}_{t-1}} \times 100$ | `FLIGHT (id, dof)` | Comparaison MoM (*Month-over-Month*) ou YoY | Jour, Semaine, Mois ; *KPI Card + Combo Chart* | Sensible aux variations de couverture des récepteurs OSN dans le temps |
| **`KPI-T06`** | **Trafic par type et classe d'aéronef** | `Q-A3` | $\text{COUNT}(\text{DISTINCT } \text{FLIGHT.id})$ groupé par `(typecode, icao_aircraft_class)` | `FLIGHT (id, typecode, icao_aircraft_class)` | Normaliser `NULL` → `'UNKNOWN'` ; attention orthographe `typecode` | Type avion, Classe ICAO ; *Donut + Bar chart* | ~8–22 % de `typecode` manquants selon l'année |

---

### Axe B — KPI de performances des aéroports et infrastructures

| ID | Nom du KPI | Questions | Formule exacte | Tables & Colonnes sources | Nettoyage & Calcul | Agrégation & Visuel | Limites |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **`KPI-A01`** | **Débit horaire aéroportuaire (Throughput)** | `Q-A4`, `Q-B1` | $\text{Mouvements}(A, h) = \text{Départs}(A, h) + \text{Arrivées}(A, h)$ | `FLIGHT (adep, ades, first_seen, last_seen)` | Heure départ = `DATE_TRUNC('hour', first_seen)` ; Heure arrivée = `DATE_TRUNC('hour', last_seen)` | Aéroport × Heure UTC ; *Heatmap Jour/Heure* | Basé sur `first_seen`/`last_seen` (pas d'horaire bloc officiel) |
| **`KPI-A02`** | **Ratio Déséquilibre Départs / Arrivées** | `Q-B1` | $\frac{\text{Départs}(A)}{\text{Arrivées}(A)}$ (ou $\frac{\text{Départs} - \text{Arrivées}}{\text{Départs} + \text{Arrivées}}$) | `FLIGHT (adep, ades)` | Protéger division par zéro (`NULLIF(Arrivées, 0)`) | Aéroport, Jour ; *Scatter / KPI* | Un déséquilibre local peut refléter une asymétrie de couverture ADS-B au sol |
| **`KPI-A03`** | **Utilisation des pistes (Mouvements par piste)** | `Q-B2` | $\text{COUNT}(\text{EVENT.id})$ pour `type IN ('entry-runway')` groupé par `(osm_airport, osm_ref)` | `EVENT (id, type, info)`, `RUNWAY (airport_ident, le_ident, he_ident, length_ft, surface)` | Extraire `osm_airport`, `osm_ref` depuis `info` JSON ; dédupliquer entrées consécutives d'un même vol sur la même piste | Aéroport × Piste ; *Bar chart empilé + Détail piste* | Couvre ~47 % des vols ; dépend de la géométrie OSM |
| **`KPI-A04`** | **Temps moyen d'occupation de piste (ROT)** | `Q-B2` | $\text{AVG}(\text{opdi\_time\_in\_use\_s})$ (et Médiane) sur `type = 'exit-runway'` (ou `'entry-runway'`) | `EVENT (type, info)` | Extraire `info.opdi_time_in_use_s` ; exclure valeurs nulles, `< 0` ou `> 600 s` (aberrantes) | Aéroport, Piste, Heure ; *Box-plot / Bar chart* | Granularité des vecteurs OSN = 5 s (précision à $\pm 5\text{ s}$) |
| **`KPI-A05`** | **Temps moyen d'occupation Parking / Apron / Dégivrage** | `Q-B3` | $\text{AVG}(\text{opdi\_time\_in\_use\_s})$ pour `osm_aeroway IN ('parking_position', 'apron', 'deicing_pad')` | `EVENT (type, info)` | Extraire `info.osm_aeroway`, `info.osm_airport`, `info.opdi_time_in_use_s > 0` | Aéroport × Type zone ; *Bar chart* | Couverture faible (`parking` ~3,5 % des vols ; `deicing_pad` très rare) |

---

### Axe C — KPI de performances opérationnelles (Phases de vol)

| ID | Nom du KPI | Questions | Formule exacte | Tables & Colonnes sources | Nettoyage & Calcul | Agrégation & Visuel | Limites |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **`KPI-O01`** | **Durée observée du vol (Bloc-à-bloc observé)** | `Q-C1` | $\frac{\text{last\_seen} - \text{first\_seen}}{60}$ (minutes) | `FLIGHT (id, first_seen, last_seen, adep, ades)` | Exclure `is_short_fragment` (`< 5 min`) et `is_long_outlier` (`> 720 min`) ; calculer Moyenne et **Médiane (P50)** | Global, Route, Opérateur ; *Histogramme + Card* | Mesure le temps d'observation ADS-B, **pas** le temps bloc officiel ni le retard |
| **`KPI-O02`** | **Durée du Taxi-Out (2 variantes)** | `Q-C2` | **V1 (Stricte OpenAP) :** $t_{\text{take-off}} - t_{\text{exit-parking}}$<br>**V2 (Étendue H3) :** $t_{\text{entry-runway}} - t_{\text{first\_seen}}$ (ou $t_{\text{exit-parking}}$) | `EVENT (flight_id, type, event_time)` | Prendre `MIN(event_time)` par type/vol ; vérifier $0 \le \Delta t \le 120\text{ min}$ | Aéroport départ, Heure ; *Bar chart + Comparatif aéroports* | V1 couvre ~0,3 % des vols ; V2 dépend du moment où le transpondeur s'allume |
| **`KPI-O03`** | **Durée du Taxi-In (2 variantes)** | `Q-C2` | **V1 (Stricte OpenAP) :** $t_{\text{entry-parking}} - t_{\text{landing}}$<br>**V2 (Étendue H3) :** $t_{\text{last\_seen}} - t_{\text{exit-runway}}$ | `EVENT (flight_id, type, event_time)` | Prendre `MAX(event_time)` par type/vol ; vérifier $0 \le \Delta t \le 120\text{ min}$ | Aéroport arrivée, Heure ; *Bar chart + Comparatif aéroports* | V1 couvre ~0,13 % des vols ; V2 dépend de l'extinction du transpondeur |
| **`KPI-O04`** | **Durée de la phase aérienne** | `Q-C1` | **V1 (OpenAP) :** $t_{\text{landing}} - t_{\text{take-off}}$<br>**V2 (H3 Piste) :** $t_{\text{exit-runway, arr}} - t_{\text{entry-runway, dep}}$ | `EVENT (flight_id, type, event_time)` | Vérifier $5\text{ min} \le \Delta t \le 720\text{ min}$ et un seul couple départ/arrivée cohérent | Route, Opérateur, Type avion ; *Distribution + Tableau* | V1 couvre ~1,2 % des vols ; V2 utilisable si pistes départ et arrivée distinctes |
| **`KPI-O05`** | **Durées des sous-phases aériennes (Montée, Croisière, Descente)** | `Q-C3` | Montée : $t_{\text{top-of-climb}} - t_{\text{take-off / first-fl50}}$<br>Croisière : $t_{\text{top-of-descent}} - t_{\text{top-of-climb}}$<br>Descente : $t_{\text{landing / last-fl50}} - t_{\text{top-of-descent}}$ | `EVENT (flight_id, type, event_time)` | Utiliser `first-xing-fl50` / `last-xing-fl50` comme repli à haute couverture (~63 %) quand `take-off`/`landing` manquent | Type avion, Route ; *Stacked bar des phases* | Repli sur `FL50` n'inclut pas le segment $< 5\,000\text{ ft}$ |
| **`KPI-O06`** | **Fréquence des événements opérationnels** | `Q-C3` | $\text{COUNT}(\text{EVENT.id})$ et $\frac{\text{COUNT}(\text{EVENT.id})}{\text{Nb vols}}$ par `EVENT.type` | `EVENT (id, flight_id, type, event_time)` | Regrouper sur les 30 types réels normalisés | Type d'événement, Jour ; *Treemap + Courbe* | Reflète à la fois l'activité réelle et la granularité de détection |

---

### Axe D — KPI d'efficacité des vols

| ID | Nom du KPI | Questions | Formule exacte | Tables & Colonnes sources | Nettoyage & Calcul | Agrégation & Visuel | Limites |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **`KPI-E01`** | **Distance totale et moyenne parcourue (NM)** | `Q-D1` | $\text{Distance}_{\text{vol}} = \max(\text{value})$ pour `MEASUREMENT.type = 'Distance flown (NM)'` ; Moyenne = $\text{AVG}(\text{Distance}_{\text{vol}})$ | `MEASUREMENT (event_id, type, value)`, `EVENT (id, flight_id)`, `FLIGHT (id, adep, ades)` | Prendre le max (valeur cumulative à `last_seen`) ; exclure lots à jointure rompue (`2022-01`) | Global, Route, Opérateur ; *Card + Scatter Distance/Durée* | **Inutilisable sur `2022-01`** (rupture `event_id`) ; valide à 100 % sur `2026-09` |
| **`KPI-E02`** | **Temps cumulé mesuré (s)** | `Q-D1` | $\text{Temps}_{\text{vol}} = \max(\text{value})$ pour `MEASUREMENT.type = 'Time Passed (s)'` | `MEASUREMENT (event_id, type, value)`, `EVENT (id, flight_id)` | Valider cohérence avec `last_seen - first_seen` | Vol, Route ; *Contrôle croisé / Tableau* | Redondant avec `last_seen - first_seen`, utile pour valider l'horloge des événements |
| **`KPI-E03`** | **Vitesse sol moyenne observée (kt)** | `Q-D2` | $\frac{\text{Distance}_{\text{vol}}\ (\text{NM})}{\text{Temps}_{\text{vol}}\ (\text{s}) / 3600}$ | `MEASUREMENT`, `EVENT`, `FLIGHT` | Filtrer $\text{Temps}_{\text{vol}} \ge 300\text{ s}$ et vitesse réaliste $[50 ; 700]\text{ kt}$ | Type avion, Opérateur, Route ; *Box-plot comparatif* | Vitesse sol (inclut l'effet du vent non connu dans OPDI) |
| **`KPI-E04`** | **Distance par route vs distance orthodromique (HFE proxy)** | `Q-D1`, `Q-D2` | $\text{Surplus (\%)} = \frac{\text{Distance}_{\text{vol}} - D_{\text{GCD}}(\text{ADEP}, \text{ADES})}{D_{\text{GCD}}(\text{ADEP}, \text{ADES})} \times 100$ | `MEASUREMENT`, `EVENT`, `FLIGHT (adep, ades)`, `AIRPORT (latitude_deg, longitude_deg)` | Calculer $D_{\text{GCD}}$ (Haversine en NM) entre ARP départ et arrivée ; restreindre aux vols avec `adep`, `ades` et `take-off`/`landing` (ou `first_seen`/`last_seen` aux aéroports) | Route, Opérateur ; *Top routes inefficaces* | Si `first_seen`/`last_seen` est capté en vol, $\text{Distance}_{\text{vol}}$ est sous-estimée par rapport à $D_{\text{GCD}}$ |
| **`KPI-E05`** | **Taux et durée des paliers intermédiaires (VFE proxy)** | `Q-D3` | $\text{Nb paliers/vol} = \frac{\text{COUNT}(\text{type} = \text{'level-start'})}{\text{Nb vols}}$ ; durée palier = appariement séquentiel `level-start → level-end` | `EVENT (flight_id, type, event_time, altitude)` | Exclure la croisière principale si souhaité, ou mesurer les paliers sous `FL245` (montée/descente) | Route, Aéroport, Opérateur ; *KPI + Bar chart* | ~83,7 % de couverture ; certains `level-start` n'ont pas de `level-end` apparié dans le même fichier |

---

### Axe E — KPI de surveillance des perturbations et anomalies (Non supervisés / Proxy)

| ID | Nom du KPI | Questions | Formule exacte | Tables & Colonnes sources | Nettoyage & Calcul | Agrégation & Visuel | Limites |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **`KPI-P01`** | **Taux de vols à durée anormale par route** | `Q-E1` | $\frac{\sum \mathbb{I}\left(\left\| \frac{d_i - \text{Med}_r}{\text{MAD}_r} \right\| > 3\right)}{\text{Nb vols}_r} \times 100$ | `FLIGHT (id, adep, ades, first_seen, last_seen)` | Calculer Médiane $\text{Med}_r$ et $\text{MAD}_r$ par route `(adep, ades)` sur routes $\ge 20$ vols | Route, Jour, Aéroport ; *Alertes + Tableau anomalies* | **Ne mesure pas un retard horaire**, mais une durée significativement plus longue/courte que la normale |
| **`KPI-P02`** | **Taux d'anomalies de roulage / occupation piste** | `Q-E2` | $\frac{\sum \mathbb{I}(t_{\text{rwy}} > P_{95}(\text{aéroport}))}{\text{Nb événements piste}} \times 100$ | `EVENT (type, event_time, info)` | Calculer sur `opdi_time_in_use_s` (`runway`) et `taxi-out` V2 par aéroport | Aéroport × Jour/Heure ; *Classement aéroports + Courbe* | Peut refléter un incident ADS-B (avion arrêté transpondeur allumé) |
| **`KPI-P03`** | **Variabilité opérationnelle (IQR / Écart-type)** | `Q-E2` | $\text{IQR} = P_{75}(\text{durée}) - P_{25}(\text{durée})$ (ou $\sigma$) par route / aéroport | `FLIGHT`, `EVENT` | Exclure `is_long_outlier` et `is_short_fragment` ; minimum 10 observations | Route, Aéroport, Semaine ; *Trendline de stabilité* | Une forte variabilité signale une instabilité mais pas sa cause |
| **`KPI-P04`** | **Taux d'anomalies techniques de trajectoire** | `Q-E3` | $\frac{\text{Vols } (<5\text{ min ou }>12\text{ h ou multi-takeoff})}{\text{Total vols}} \times 100$ | `FLIGHT`, `EVENT` | Flag booléen calculé en couche `CLEANED` | Jour, Opérateur ; *Tableau qualité & anomalies* | Relève souvent d'artefacts transpondeur / découpage OPDI plutôt que de perturbations métier |
| **`KPI-P05`** | **Score composite de tension opérationnelle (Proxy ML)** | `Q-E2`, `Q-E4` | Score normalisé $[0, 1]$ issu d'*Isolation Forest* / agrégation (anomalie durée + paliers sous FL245 + saturation débit horaire) | `FLIGHT`, `EVENT`, `MEASUREMENT` | Entraîné sans fuite temporelle sur features historiques | Aéroport × Jour ; *Jauge de risque + Carte* | **Indicateur proxy non supervisé** : signale une situation atypique, jamais un retard certifié |

---

## 4. Distinction stricte : Calculable avec OPDI vs Données externes requises

| KPI / Besoin métier courant en aviation | Statut avec OPDI v0.0.2 | Raison technique précise | Donnée / Source externe requise pour le calculer |
| :--- | :---: | :--- | :--- |
| Volumes de trafic, top aéroports/opérateurs, flux horaires | **Calculable** | `FLIGHT` (`id`, `dof`, `adep`, `ades`, `icao_operator`, `first_seen`, `last_seen`) | — |
| Utilisation des pistes & temps d'occupation piste/taxiway | **Calculable** | `EVENT.info` JSON (`osm_airport`, `osm_ref`, `opdi_time_in_use_s`) + `RUNWAY` | — |
| Durées observées (bloc, taxi H3, phase aérienne, paliers) | **Calculable** | Horodatages `FLIGHT` et `EVENT` (avec gestion des taux de couverture) | — |
| Distance parcourue & vitesse sol observée | **Calculable (sur lots intègres ex. 2026)** | `MEASUREMENT` (`Distance flown (NM)`, `Time Passed (s)`) | — |
| Détection d'anomalies & prévision de trafic | **Calculable** | Séries temporelles & features opérationnelles historiques | — |
| **Retard au départ / à l'arrivée (en minutes)** | **NON CALCULABLE** | Aucun horaire prévu (`STD`, `STA`, `ETD`, `ETA`, `CTOT`) dans OPDI | Plans de vol / horaires commerciaux (OAG, Eurocontrol Network Manager, AviationStack) |
| **Ponctualité OTP-15 (% vols à < 15 min de retard)** | **NON CALCULABLE** | Dépend directement du retard réel vs prévu | EUROCONTROL ANS Performance (Punctuality) ou horaires compagnies |
| **Taux d'annulation & déroutements confirmés** | **NON CALCULABLE** | L'ADS-B n'enregistre que les vols ayant émis un signal | Listes de vols planifiés vs opérés (OAG / aéroports) |
| **Causes de retard (ATFM, météo, technique, rotation)** | **NON CALCULABLE** | Aucun code de cause (IATA delay codes) ni météo | EUROCONTROL ATFM Delay data + METAR/TAF (NOAA / Iowa ASOS) |
| **Émissions réelles de $\text{CO}_2$ et carburant brûlé** | **NON CALCULABLE directement** | Absentes de `measurements_*.parquet` v0.0.2 | Modèle physique externe (OpenAP / BADA) + masses/moteurs |

---

## 5. Spécification des dimensions et mesures pour le futur Data Warehouse

Pour répondre à l'ensemble des KPI calculables tout en respectant l'architecture Star Schema (Phase 4), le Data Warehouse (`BUSINESS_READY`) sera structuré autour de **4 tables de faits** et **8 dimensions** adaptées aux champs réels :

### 5.1 Tables de Faits et leur grain

| Table de faits cible | Grain exact | Clés étrangères | Mesures principales |
| :--- | :--- | :--- | :--- |
| **`FACT_FLIGHTS`** | **1 ligne = 1 vol unique (`flight_id`)** | `date_sk`, `time_dep_sk`, `dep_airport_sk`, `arr_airport_sk`, `route_sk`, `aircraft_sk`, `operator_sk` | `observed_duration_min`, `airborne_duration_min`, `taxi_out_min`, `taxi_in_min`, `distance_flown_nm`, `time_passed_s`, `avg_ground_speed_kt`, `level_segment_count`, `avg_cruise_alt_ft`, `is_anomaly_flag` |
| **`FACT_FLIGHT_EVENTS`** | **1 ligne = 1 événement 4D (`event_id`)** | `flight_sk`, `date_sk`, `time_sk`, `event_type_sk`, `airport_sk` *(via `info.osm_airport`)*, `runway_sk` *(via `info.osm_ref`)* | `latitude`, `longitude`, `altitude_ft`, `opdi_time_in_use_s`, `event_sequence_num` |
| **`FACT_FLIGHT_MEASUREMENTS`** | **1 ligne = 1 mesure associée à 1 événement (`measurement_id`)** *(optionnel si pivoté dans `FACT_FLIGHTS`/`FACT_FLIGHT_EVENTS`)* | `event_sk`, `flight_sk`, `date_sk` | `measurement_type`, `measurement_value` (`Distance flown (NM)`, `Time Passed (s)`) |
| **`FACT_AIRPORT_DAILY_PERF`** | **1 ligne = 1 aéroport × 1 jour (`airport_sk`, `date_sk`)** | `airport_sk`, `date_sk` | `departures_count`, `arrivals_count`, `total_movements`, `avg_taxi_out_min`, `avg_taxi_in_min`, `avg_runway_occupancy_s`, `anomaly_count`, `congestion_risk_score` |

### 5.2 Tables de Dimensions et attributs réels

| Dimension | Clé métier | Attributs réels issus d'OPDI / OurAirports |
| :--- | :--- | :--- |
| **`DIM_DATE`** | `date_day` (`dof`) | `date_sk`, `year`, `quarter`, `month`, `month_name`, `day_of_week`, `is_weekend`, `season` |
| **`DIM_TIME`** | `time_minute` (`HH:MM`) | `time_sk`, `hour_24`, `minute`, `time_period` (Nuit, Pointe Matin, Journée, Pointe Soir) |
| **`DIM_AIRPORT`** | `ident` (`adep`/`ades`/`osm_airport`) | `airport_sk`, `icao_code`, `iata_code`, `name`, `airport_type`, `latitude_deg`, `longitude_deg`, `elevation_ft`, `continent`, `iso_country`, `iso_region`, `municipality` |
| **`DIM_RUNWAY`** | `(airport_ident, le_ident, he_ident)` | `runway_sk`, `airport_sk`, `runway_ref`, `length_ft`, `width_ft`, `surface`, `lighted`, `closed`, `le_heading_degt`, `he_heading_degt` |
| **`DIM_AIRCRAFT`** | `icao24` (+ `registration`, `typecode`) | `aircraft_sk`, `icao24`, `registration`, `typecode`, `model`, `icao_aircraft_class` |
| **`DIM_OPERATOR`** | `icao_operator` | `operator_sk`, `icao_operator` (avec `'UNKNOWN'` pour `NULL`) |
| **`DIM_ROUTE`** | `(adep, ades)` | `route_sk`, `adep_ident`, `ades_ident`, `great_circle_distance_nm`, `is_complete_route_flag` |
| **`DIM_EVENT_TYPE`** | `event_type` | `event_type_sk`, `event_type_code` (30 valeurs réelles), `event_category` (`BOUNDARY`, `FLIGHT_PHASE`, `FL_CROSSING`, `AIRPORT_INFRA`), `has_osm_info_flag` |

---

## 6. Synthèse pour validation avant Phase 3

- **Total de KPI définis et vérifiables sur OPDI :** **27 KPI** répartis sur les 5 axes (`6` Trafic, `5` Aéroports, `6` Opérationnels, `5` Efficacité, `5` Anomalies/Perturbations — incluant les variantes V1/V2).
- **Indicateurs explicitement exclus (sans source externe) :** Retards horaires, ponctualité OTP-15, annulations, météo, $\text{CO}_2$ / carburant.
- **Décision demandée :** Validation de ce périmètre fonctionnel et des formules avant de lancer la **Phase 3 — Data Engineering & ETL/ELT** (création de la structure du projet, ingestion incrémentale de l'échantillon réel `2026-09` + support des schémas `2022–2024`, contrôles qualité et nettoyage).
