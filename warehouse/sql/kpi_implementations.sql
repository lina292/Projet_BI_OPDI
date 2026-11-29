-- =============================================================================
-- FRAMEWORK KPI AÉRONAUTIQUES — OPDI v0.0.2
-- Projet BI Aéronautique | Phase 7
-- Base : DuckDB airline_warehouse.duckdb
-- Schéma source : main (Star Schema) + dbt_analytics_marts (vues dbt)
-- =============================================================================
-- Note : ces requêtes s'exécutent sur DuckDB local.
-- Toutes les métriques sont calculées sur les données réelles OPDI 2026-09.
-- Les "retards" OTP ne sont PAS calculables (pas d'horaires prévisionnels dans OPDI).
-- =============================================================================


-- =============================================================================
-- AXE 1 — TRAFIC AÉRIEN
-- =============================================================================

-- KPI-01 : Nombre total de vols observés par jour
-- Source : fact_flights + dim_date
-- Fréquence : Quotidienne
SELECT
    dd.full_date                                     AS date_vol,
    COUNT(*)                                         AS total_vols,
    COUNT(*) FILTER (WHERE NOT ff.is_short_fragment AND NOT ff.is_long_outlier)
                                                     AS vols_valides
FROM fact_flights ff
JOIN dim_date dd ON ff.date_key = dd.date_key
GROUP BY dd.full_date
ORDER BY dd.full_date;


-- KPI-02 : Volume de trafic mensuel (vols valides uniquement)
SELECT
    dd.year                                          AS annee,
    dd.month                                         AS mois,
    dd.month_name                                    AS nom_mois,
    COUNT(*) FILTER (WHERE NOT ff.is_short_fragment AND NOT ff.is_long_outlier)
                                                     AS vols_valides,
    COUNT(*)                                         AS vols_total
FROM fact_flights ff
JOIN dim_date dd ON ff.date_key = dd.date_key
GROUP BY dd.year, dd.month, dd.month_name
ORDER BY dd.year, dd.month;


-- KPI-03 : Top 20 aéroports par volume de mouvements (départs + arrivées)
SELECT
    airport_code,
    airport_name,
    country,
    SUM(total_departures + total_arrivals)           AS total_mouvements,
    SUM(total_departures)                            AS departs,
    SUM(total_arrivals)                              AS arrivees
FROM dbt_analytics_marts.mart_airport_daily_kpis
GROUP BY airport_code, airport_name, country
ORDER BY total_mouvements DESC
LIMIT 20;


-- KPI-04 : Évolution hebdomadaire du trafic (tendance)
SELECT
    dd.year                                          AS annee,
    dd.week_of_year                                  AS semaine,
    MIN(dd.full_date)                                AS debut_semaine,
    COUNT(*) FILTER (WHERE NOT ff.is_short_fragment AND NOT ff.is_long_outlier)
                                                     AS vols_semaine
FROM fact_flights ff
JOIN dim_date dd ON ff.date_key = dd.date_key
GROUP BY dd.year, dd.week_of_year
ORDER BY dd.year, dd.week_of_year;


-- KPI-05 : Répartition par type d'aéroport (large/medium/small)
SELECT
    da.airport_type                                  AS type_aeroport,
    COUNT(DISTINCT ff.flight_id)                     AS vols_depart,
    ROUND(COUNT(DISTINCT ff.flight_id) * 100.0 /
        SUM(COUNT(DISTINCT ff.flight_id)) OVER (), 2) AS pct_total
FROM fact_flights ff
JOIN dim_airport da ON ff.departure_airport_key = da.airport_key
WHERE NOT ff.is_short_fragment AND NOT ff.is_long_outlier
GROUP BY da.airport_type
ORDER BY vols_depart DESC;


-- =============================================================================
-- AXE 2 — PERFORMANCE AÉROPORTS
-- =============================================================================

-- KPI-06 : Taxi-out médian par aéroport de départ (top 20 aéroports actifs)
-- Définition : Temps entre exit-parking_position et entry-runway (MinAAG V2)
SELECT
    airport_code,
    airport_name,
    country,
    avg_taxi_out_min                                 AS taxi_out_moyen_min,
    median_taxi_out_min                              AS taxi_out_median_min,
    flights_with_taxi_out                            AS vols_avec_taxi_out,
    total_departures                                 AS total_departs
FROM dbt_analytics_marts.mart_airport_daily_kpis
WHERE flights_with_taxi_out >= 10  -- Minimum statistique
GROUP BY airport_code, airport_name, country,
         avg_taxi_out_min, median_taxi_out_min,
         flights_with_taxi_out, total_departures
ORDER BY median_taxi_out_min DESC NULLS LAST
LIMIT 20;


-- KPI-07 : Taxi-in médian par aéroport d'arrivée
SELECT
    airport_code,
    airport_name,
    country,
    avg_taxi_in_min                                  AS taxi_in_moyen_min,
    median_taxi_in_min                               AS taxi_in_median_min,
    flights_with_taxi_in                             AS vols_avec_taxi_in
FROM dbt_analytics_marts.mart_airport_daily_kpis
WHERE flights_with_taxi_in >= 10
GROUP BY airport_code, airport_name, country,
         avg_taxi_in_min, median_taxi_in_min,
         flights_with_taxi_in
ORDER BY median_taxi_in_min DESC NULLS LAST
LIMIT 20;


-- KPI-08 : Occupation moyenne de piste par aéroport (runway_time_in_use_s)
SELECT
    da.airport_code,
    da.airport_name,
    da.country,
    COUNT(ff.flight_id)                              AS vols_avec_piste,
    ROUND(AVG(ff.runway_time_in_use_s) / 60.0, 2)   AS occupation_piste_moy_min,
    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP
        (ORDER BY ff.runway_time_in_use_s) / 60.0, 2) AS occupation_piste_med_min
FROM fact_flights ff
JOIN dim_airport da ON ff.departure_airport_key = da.airport_key
WHERE ff.runway_time_in_use_s IS NOT NULL
  AND ff.runway_time_in_use_s > 0
GROUP BY da.airport_code, da.airport_name, da.country
HAVING COUNT(ff.flight_id) >= 5
ORDER BY occupation_piste_moy_min DESC
LIMIT 20;


-- KPI-09 : Évolution journalière du taxi-out pour les 5 plus grands aéroports
WITH top5 AS (
    SELECT airport_code
    FROM dbt_analytics_marts.mart_airport_daily_kpis
    GROUP BY airport_code
    ORDER BY SUM(total_departures) DESC
    LIMIT 5
)
SELECT
    m.dof                                            AS date_vol,
    m.airport_code,
    m.avg_taxi_out_min,
    m.flights_with_taxi_out
FROM dbt_analytics_marts.mart_airport_daily_kpis m
JOIN top5 t ON m.airport_code = t.airport_code
WHERE m.flights_with_taxi_out > 0
ORDER BY m.airport_code, m.dof;


-- KPI-10 : Nombre de segments de niveau (croisière) moyen par vol
SELECT
    da.airport_code                                  AS aeroport_depart,
    COUNT(ff.flight_id)                              AS vols,
    ROUND(AVG(ff.level_segment_count), 2)            AS segments_niveau_moy
FROM fact_flights ff
JOIN dim_airport da ON ff.departure_airport_key = da.airport_key
WHERE ff.level_segment_count IS NOT NULL
  AND NOT ff.is_short_fragment AND NOT ff.is_long_outlier
GROUP BY da.airport_code
HAVING COUNT(ff.flight_id) >= 20
ORDER BY segments_niveau_moy DESC
LIMIT 20;


-- =============================================================================
-- AXE 3 — OPÉRATIONS & ROUTES
-- =============================================================================

-- KPI-11 : Top 20 routes O-D par nombre de vols
SELECT
    departure_airport,
    arrival_airport,
    departure_country,
    arrival_country,
    total_flights,
    avg_airborne_v2_min                              AS duree_vol_moy_min,
    avg_distance_nm                                  AS distance_moy_nm
FROM dbt_analytics_marts.mart_route_kpis
ORDER BY total_flights DESC
LIMIT 20;


-- KPI-12 : Distance moyenne parcourue par route (NM — Distance flown)
SELECT
    departure_airport,
    arrival_airport,
    total_flights,
    ROUND(avg_distance_nm, 1)                        AS distance_moy_nm,
    ROUND(avg_airborne_v2_min, 1)                    AS duree_moy_min,
    -- Vitesse sol approximative
    ROUND(avg_distance_nm / NULLIF(avg_airborne_v2_min / 60.0, 0), 0)
                                                     AS vitesse_sol_approx_kt
FROM dbt_analytics_marts.mart_route_kpis
WHERE avg_distance_nm IS NOT NULL
  AND total_flights >= 5
ORDER BY avg_distance_nm DESC
LIMIT 30;


-- KPI-13 : Durée de vol airborne V2 (FL50-FL50) par plage de distance
SELECT
    CASE
        WHEN avg_distance_nm < 500  THEN 'Court-courrier (< 500 NM)'
        WHEN avg_distance_nm < 1500 THEN 'Moyen-courrier (500-1500 NM)'
        ELSE                             'Long-courrier (> 1500 NM)'
    END                                              AS categorie_distance,
    COUNT(*)                                         AS routes,
    SUM(total_flights)                               AS vols,
    ROUND(AVG(avg_airborne_v2_min), 1)               AS duree_moy_min
FROM dbt_analytics_marts.mart_route_kpis
WHERE avg_distance_nm IS NOT NULL
GROUP BY 1
ORDER BY 2;


-- KPI-14 : Couverture des paires O-D (vols avec ADEP + ADES renseignés)
SELECT
    COUNT(*)                                         AS vols_total,
    COUNT(*) FILTER (WHERE adep IS NOT NULL AND ades IS NOT NULL)
                                                     AS vols_avec_OD,
    ROUND(
        COUNT(*) FILTER (WHERE adep IS NOT NULL AND ades IS NOT NULL) * 100.0
        / COUNT(*), 2)                               AS pct_couverture_OD
FROM fact_flights;


-- KPI-15 : Variabilité de la durée de vol par route (écart-type)
SELECT
    r.departure_airport,
    r.arrival_airport,
    r.total_flights,
    ROUND(r.avg_airborne_v2_min, 1)                  AS duree_moy_min,
    ROUND(r.stddev_airborne_v2_min, 1)               AS ecart_type_min,
    ROUND(r.stddev_airborne_v2_min /
          NULLIF(r.avg_airborne_v2_min, 0) * 100, 1) AS cv_pct
FROM dbt_analytics_marts.mart_route_kpis r
WHERE r.total_flights >= 10
  AND r.stddev_airborne_v2_min IS NOT NULL
ORDER BY r.stddev_airborne_v2_min DESC
LIMIT 20;


-- =============================================================================
-- AXE 4 — EFFICACITÉ OPÉRATIONNELLE
-- =============================================================================

-- KPI-16 : Couverture des événements clés par type
SELECT
    event_type,
    COUNT(DISTINCT flight_id)                        AS vols_avec_event,
    ROUND(COUNT(DISTINCT flight_id) * 100.0 /
        (SELECT COUNT(*) FROM fact_flights WHERE NOT is_short_fragment), 2) AS pct_couverture
FROM dbt_analytics_staging.stg_flight_events
GROUP BY event_type
ORDER BY vols_avec_event DESC;


-- KPI-17 : Taux de couverture du taxi-out (jalon exit-parking → entry-runway)
SELECT
    COUNT(*)                                         AS vols_total_valides,
    COUNT(*) FILTER (WHERE taxi_out_min IS NOT NULL AND taxi_out_min > 0)
                                                     AS vols_avec_taxi_out,
    ROUND(
        COUNT(*) FILTER (WHERE taxi_out_min IS NOT NULL AND taxi_out_min > 0)
        * 100.0 / COUNT(*), 2)                       AS taux_couverture_pct
FROM dbt_analytics_marts.mart_flights
WHERE NOT is_short_fragment AND NOT is_long_outlier;


-- KPI-18 : Distribution du taxi-out (percentiles 25/50/75/90)
SELECT
    ROUND(PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY taxi_out_min), 1) AS p25_min,
    ROUND(PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY taxi_out_min), 1) AS p50_min,
    ROUND(PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY taxi_out_min), 1) AS p75_min,
    ROUND(PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY taxi_out_min), 1) AS p90_min,
    ROUND(AVG(taxi_out_min), 1)                      AS moyenne_min,
    COUNT(*)                                         AS n_vols
FROM dbt_analytics_marts.mart_flights
WHERE taxi_out_min IS NOT NULL AND taxi_out_min > 0;


-- KPI-19 : Vols avec taxi-out > 30 min (signaux de congestion)
SELECT
    da.airport_code,
    da.airport_name,
    dd.full_date,
    COUNT(*) FILTER (WHERE ff.taxi_out_min > 30)     AS vols_taxi_out_long,
    COUNT(*) FILTER (WHERE ff.taxi_out_min IS NOT NULL) AS vols_avec_taxi_out,
    ROUND(
        COUNT(*) FILTER (WHERE ff.taxi_out_min > 30) * 100.0
        / NULLIF(COUNT(*) FILTER (WHERE ff.taxi_out_min IS NOT NULL), 0), 1
    )                                                AS pct_long_taxi_out
FROM fact_flights ff
JOIN dim_airport da ON ff.departure_airport_key = da.airport_key
JOIN dim_date dd ON ff.date_key = dd.date_key
WHERE ff.taxi_out_min IS NOT NULL
GROUP BY da.airport_code, da.airport_name, dd.full_date
HAVING COUNT(*) FILTER (WHERE ff.taxi_out_min > 30) > 0
ORDER BY vols_taxi_out_long DESC
LIMIT 30;


-- KPI-20 : Nombre moyen de segments de niveau en croisière (efficacité trajectoire)
SELECT
    'Tous vols valides'                              AS segment,
    COUNT(*)                                         AS n_vols,
    ROUND(AVG(level_segment_count), 2)               AS segments_niveau_moy,
    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP
          (ORDER BY level_segment_count), 0)         AS segments_niveau_med
FROM dbt_analytics_marts.mart_flights
WHERE level_segment_count IS NOT NULL
  AND NOT is_short_fragment AND NOT is_long_outlier;


-- =============================================================================
-- AXE 5 — ANOMALIES & PERTURBATIONS
-- =============================================================================

-- KPI-21 : Vols avec durée observée anormalement longue (> seuil = 24h)
SELECT
    ff.flight_id,
    da.airport_code                                  AS depart,
    da2.airport_code                                 AS arrivee,
    ff.observed_duration_min,
    ff.is_long_outlier
FROM fact_flights ff
LEFT JOIN dim_airport da  ON ff.departure_airport_key = da.airport_key
LEFT JOIN dim_airport da2 ON ff.arrival_airport_key = da2.airport_key
WHERE ff.is_long_outlier = TRUE
ORDER BY ff.observed_duration_min DESC
LIMIT 50;


-- KPI-22 : Vols fragments courts (< seuil de qualité)
SELECT
    COUNT(*)                                         AS vols_courts,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM fact_flights), 2)
                                                     AS pct_total
FROM fact_flights
WHERE is_short_fragment = TRUE;


-- KPI-23 : Détection d'anomalies taxi-out par écart à la médiane (IQR)
WITH stats AS (
    SELECT
        da.airport_code,
        PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY ff.taxi_out_min) AS q1,
        PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY ff.taxi_out_min) AS q3
    FROM fact_flights ff
    JOIN dim_airport da ON ff.departure_airport_key = da.airport_key
    WHERE ff.taxi_out_min IS NOT NULL AND ff.taxi_out_min > 0
    GROUP BY da.airport_code
)
SELECT
    ff.flight_id,
    da.airport_code,
    ff.taxi_out_min,
    s.q1,
    s.q3,
    s.q3 - s.q1                                     AS iqr,
    s.q3 + 1.5 * (s.q3 - s.q1)                     AS seuil_haut,
    CASE WHEN ff.taxi_out_min > s.q3 + 1.5 * (s.q3 - s.q1) THEN TRUE ELSE FALSE END
                                                     AS anomalie_taxi_out
FROM fact_flights ff
JOIN dim_airport da ON ff.departure_airport_key = da.airport_key
JOIN stats s ON da.airport_code = s.airport_code
WHERE ff.taxi_out_min > s.q3 + 1.5 * (s.q3 - s.q1)
ORDER BY ff.taxi_out_min DESC
LIMIT 100;


-- KPI-24 : Proportion de vols sans paire O-D (manque de données)
SELECT
    'Paire O-D manquante'                            AS categorie,
    COUNT(*) FILTER (WHERE adep IS NULL OR ades IS NULL)
                                                     AS vols,
    ROUND(COUNT(*) FILTER (WHERE adep IS NULL OR ades IS NULL) * 100.0
        / COUNT(*), 2)                               AS pct
FROM fact_flights
UNION ALL
SELECT
    'ADEP seul manquant',
    COUNT(*) FILTER (WHERE adep IS NULL AND ades IS NOT NULL),
    ROUND(COUNT(*) FILTER (WHERE adep IS NULL AND ades IS NOT NULL) * 100.0
        / COUNT(*), 2)
FROM fact_flights
UNION ALL
SELECT
    'ADES seul manquant',
    COUNT(*) FILTER (WHERE adep IS NOT NULL AND ades IS NULL),
    ROUND(COUNT(*) FILTER (WHERE adep IS NOT NULL AND ades IS NULL) * 100.0
        / COUNT(*), 2)
FROM fact_flights;


-- KPI-25 : Couverture des mesures (Distance flown, Time Passed) par vol
SELECT
    COUNT(DISTINCT flight_id)                        AS vols_total,
    COUNT(DISTINCT flight_id) FILTER (WHERE max_distance_flown_nm IS NOT NULL)
                                                     AS vols_avec_distance,
    COUNT(DISTINCT flight_id) FILTER (WHERE max_time_passed_s IS NOT NULL)
                                                     AS vols_avec_time_passed,
    ROUND(COUNT(DISTINCT flight_id) FILTER (WHERE max_distance_flown_nm IS NOT NULL)
        * 100.0 / COUNT(DISTINCT flight_id), 2)      AS pct_distance
FROM dbt_analytics_marts.mart_flights;


-- KPI-26 : Top opérateurs par volume de vols
SELECT
    do_.icao_operator,
    do_.operator_name,
    do_.country                                      AS pays,
    COUNT(ff.flight_id)                              AS vols,
    ROUND(AVG(ff.observed_duration_min), 1)          AS duree_obs_moy_min
FROM fact_flights ff
JOIN dim_operator do_ ON ff.operator_key = do_.operator_key
WHERE NOT ff.is_short_fragment AND NOT ff.is_long_outlier
GROUP BY do_.icao_operator, do_.operator_name, do_.country
ORDER BY vols DESC
LIMIT 20;


-- KPI-27 : Top types d'aéronefs (typecode) par volume de vols
SELECT
    da.typecode,
    da.aircraft_class,
    COUNT(ff.flight_id)                              AS vols,
    ROUND(AVG(ff.observed_duration_min), 1)          AS duree_obs_moy_min,
    ROUND(AVG(ff.max_distance_flown_nm), 0)          AS dist_moy_nm
FROM fact_flights ff
JOIN dim_aircraft da ON ff.aircraft_key = da.aircraft_key
WHERE da.typecode IS NOT NULL
  AND NOT ff.is_short_fragment AND NOT ff.is_long_outlier
GROUP BY da.typecode, da.aircraft_class
ORDER BY vols DESC
LIMIT 20;


-- =============================================================================
-- VUE RÉCAPITULATIVE — Tableau de bord exécutif
-- =============================================================================
SELECT
    'Vols totaux'                AS metrique,
    COUNT(*)::VARCHAR            AS valeur,
    'fact_flights'               AS source
FROM fact_flights
UNION ALL SELECT 'Vols valides',
    COUNT(*) FILTER (WHERE NOT is_short_fragment AND NOT is_long_outlier)::VARCHAR,
    'fact_flights'
FROM fact_flights
UNION ALL SELECT 'Vols avec paire O-D',
    COUNT(*) FILTER (WHERE adep IS NOT NULL AND ades IS NOT NULL)::VARCHAR,
    'fact_flights'
FROM fact_flights
UNION ALL SELECT 'Taxi-out médian (min)',
    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY taxi_out_min), 1)::VARCHAR,
    'mart_flights'
FROM dbt_analytics_marts.mart_flights WHERE taxi_out_min IS NOT NULL
UNION ALL SELECT 'Taxi-in médian (min)',
    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY taxi_in_min), 1)::VARCHAR,
    'mart_flights'
FROM dbt_analytics_marts.mart_flights WHERE taxi_in_min IS NOT NULL
UNION ALL SELECT 'Durée vol médiane V2 (min)',
    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY airborne_v2_min), 1)::VARCHAR,
    'mart_flights'
FROM dbt_analytics_marts.mart_flights WHERE airborne_v2_min IS NOT NULL
UNION ALL SELECT 'Aéroports distincts',
    COUNT(*)::VARCHAR,
    'dim_airport'
FROM dim_airport
UNION ALL SELECT 'Opérateurs distincts',
    COUNT(*)::VARCHAR,
    'dim_operator'
FROM dim_operator
UNION ALL SELECT 'Types aéronefs distincts',
    COUNT(DISTINCT typecode)::VARCHAR,
    'dim_aircraft'
FROM dim_aircraft WHERE typecode IS NOT NULL;
