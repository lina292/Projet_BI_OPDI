"""Controlled, data-grounded AI Assistant service over DuckDB & ML results.

Security & grounding principles:
- Strictly NO arbitrary SQL execution (only whitelisted, parameterized analytical handlers).
- Every metric and table originates from DuckDB (`airline_warehouse.duckdb`) or ML artifacts.
- Supports optional external LLM synthesis (OpenAI, Google Gemini, or local Ollama) fed exclusively
  with verified query results, plus an immediate grounded analytical fallback when no LLM is configured.
"""

from __future__ import annotations

import json
import re
import threading
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import httpx

from backend.config import get_config
from backend.db import cached, query_all, query_one

_CONV_LOCK = threading.Lock()
_CONV_STORE_PATH = Path(__file__).resolve().parent.parent / "chat_history.json"

SUGGESTED_QUESTIONS = [
    "Quels sont les aéroports qui enregistrent le plus de vols ?",
    "Analyse les performances de l'aéroport EGLL",
    "Analyse la compagnie RYR et ses anomalies",
    "Explique les résultats du Machine Learning et les perturbations",
    "Quels sont les événements les plus fréquents ?",
    "Quels vols présentent des anomalies ?",
    "Quelle est l'évolution du trafic aérien ?",
    "Quel opérateur réalise le plus de vols ?",
]

AIRPORT_NAME_ALIASES = {
    "heathrow": "EGLL",
    "londres heathrow": "EGLL",
    "charles de gaulle": "LFPG",
    "roissy": "LFPG",
    "cdg": "LFPG",
    "orly": "LFPO",
    "schiphol": "EHAM",
    "amsterdam": "EHAM",
    "francfort": "EDDF",
    "frankfurt": "EDDF",
    "madrid": "LEMD",
    "barajas": "LEMD",
    "barcelone": "LEBL",
    "barcelona": "LEBL",
    "rome": "LIRF",
    "fiumicino": "LIRF",
    "munich": "EDDM",
    "zurich": "LSZH",
    "bruxelles": "EBBR",
    "brussels": "EBBR",
    "vienne": "LOWW",
    "vienna": "LOWW",
    "istanbul": "LTFM",
    "tunis": "DTTA",
    "carthage": "DTTA",
    "monastir": "DTMB",
    "djerba": "DTTJ",
    "enfidha": "DTNH",
}

AIRLINE_NAME_ALIASES = {
    "ryanair": "RYR",
    "air france": "AFR",
    "lufthansa": "DLH",
    "british airways": "BAW",
    "easyjet": "EZY",
    "turkish airlines": "THY",
    "klm": "KLM",
    "vueling": "VLG",
    "iberia": "IBE",
    "swiss": "SWR",
    "sas": "SAS",
    "tunisair": "TAR",
    "transavia": "TRA",
    "wizz": "WZZ",
    "wizzair": "WZZ",
    "ita": "ITY",
    "tap": "TAP",
}


def _normalize(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _load_conversations() -> dict[str, dict[str, Any]]:
    with _CONV_LOCK:
        if not _CONV_STORE_PATH.exists():
            return {}
        try:
            return json.loads(_CONV_STORE_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}


def _save_conversations(data: dict[str, dict[str, Any]]) -> None:
    with _CONV_LOCK:
        _CONV_STORE_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def list_conversations(owner_username: str | None = None) -> list[dict[str, Any]]:
    data = _load_conversations()
    convs = []
    for cid, c in data.items():
        conv_owner = c.get("owner")
        if owner_username is not None and conv_owner is not None and conv_owner != owner_username:
            continue
        if owner_username is None and conv_owner is not None:
            continue
        convs.append(
            {
                "id": cid,
                "title": c.get("title", "Nouvelle conversation"),
                "updated_at": c.get("updated_at"),
                "message_count": len(c.get("messages", [])),
            }
        )
    convs.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
    return convs


def get_conversation(
    conversation_id: str, owner_username: str | None = None
) -> dict[str, Any] | None:
    conv = _load_conversations().get(conversation_id)
    if conv is None:
        return None
    conv_owner = conv.get("owner")
    if owner_username is not None and conv_owner is not None and conv_owner != owner_username:
        raise PermissionError("Accès refusé à cette conversation.")
    if owner_username is None and conv_owner is not None:
        raise PermissionError("Accès refusé à cette conversation.")
    return conv


def create_conversation(
    title: str = "Nouvelle conversation", owner_username: str | None = None
) -> dict[str, Any]:
    cid = str(uuid.uuid4())[:8]
    now = datetime.now(timezone.utc).isoformat()
    conv = {
        "id": cid,
        "owner": owner_username,
        "title": title,
        "created_at": now,
        "updated_at": now,
        "messages": [],
    }
    data = _load_conversations()
    data[cid] = conv
    _save_conversations(data)
    return conv


def delete_conversation(
    conversation_id: str, owner_username: str | None = None
) -> bool:
    data = _load_conversations()
    if conversation_id in data:
        conv_owner = data[conversation_id].get("owner")
        if owner_username is not None and conv_owner is not None and conv_owner != owner_username:
            raise PermissionError("Accès refusé à cette conversation.")
        if owner_username is None and conv_owner is not None:
            raise PermissionError("Accès refusé à cette conversation.")
        del data[conversation_id]
        _save_conversations(data)
        return True
    return False


# ---------------------------------------------------------------------------
# Whitelisted analytical data fetchers (NO dynamic user SQL)
# ---------------------------------------------------------------------------

def _fetch_top_airports() -> dict[str, Any]:
    rows = query_all(
        """
        SELECT
            a.airport_code AS code_oaci,
            a.airport_name AS aeroport,
            a.country AS pays,
            SUM(m.departures_count)::BIGINT AS departs,
            SUM(m.arrivals_count)::BIGINT AS arrivees,
            SUM(m.total_movements)::BIGINT AS total_mouvements,
            ROUND(AVG(m.avg_taxi_out_min), 1) AS taxi_out_moy_min
        FROM dbt_analytics_marts.mart_airport_daily_kpis m
        JOIN main.dim_airport a ON m.airport_code = a.airport_code
        GROUP BY a.airport_code, a.airport_name, a.country
        ORDER BY total_mouvements DESC
        LIMIT 10
        """
    )
    return {
        "source": "dbt_analytics_marts.mart_airport_daily_kpis + main.dim_airport",
        "rows": rows,
        "columns": ["code_oaci", "aeroport", "pays", "departs", "arrivees", "total_mouvements", "taxi_out_moy_min"],
    }


def _fetch_top_operators() -> dict[str, Any]:
    rows = query_all(
        """
        SELECT
            o.operator_code AS code_operateur,
            COUNT(*)::BIGINT AS vols_totaux,
            COUNT(*) FILTER (WHERE NOT f.is_short_fragment AND NOT f.is_long_outlier)::BIGINT AS vols_valides,
            ROUND(AVG(f.observed_duration_min) FILTER (WHERE NOT f.is_short_fragment AND NOT f.is_long_outlier), 1) AS duree_moy_min,
            ROUND(AVG(f.taxi_out_min) FILTER (WHERE f.taxi_out_min > 0 AND f.taxi_out_min < 120), 1) AS taxi_out_moy_min
        FROM main.fact_flights f
        JOIN main.dim_operator o ON f.operator_key = o.operator_key
        WHERE o.operator_code IS NOT NULL AND o.operator_code <> '-'
        GROUP BY o.operator_code
        ORDER BY vols_totaux DESC
        LIMIT 10
        """
    )
    return {
        "source": "main.fact_flights + main.dim_operator",
        "rows": rows,
        "columns": ["code_operateur", "vols_totaux", "vols_valides", "duree_moy_min", "taxi_out_moy_min"],
    }


def _fetch_traffic_evolution_and_peaks() -> dict[str, Any]:
    daily = query_all(
        """
        SELECT
            d.full_date::VARCHAR AS date,
            CASE d.day_of_week
                WHEN 0 THEN 'Dimanche' WHEN 1 THEN 'Lundi' WHEN 2 THEN 'Mardi'
                WHEN 3 THEN 'Mercredi' WHEN 4 THEN 'Jeudi' WHEN 5 THEN 'Vendredi'
                ELSE 'Samedi'
            END AS jour_semaine,
            COUNT(*)::BIGINT AS vols_totaux,
            COUNT(*) FILTER (WHERE NOT f.is_short_fragment AND NOT f.is_long_outlier)::BIGINT AS vols_valides
        FROM main.fact_flights f
        JOIN main.dim_date d ON f.date_key = d.date_key
        GROUP BY d.full_date, d.day_of_week
        ORDER BY d.full_date
        """
    )
    peaks = sorted(daily, key=lambda r: r["vols_totaux"], reverse=True)[:5]
    lows = sorted(daily, key=lambda r: r["vols_totaux"])[:3]
    total = sum(r["vols_totaux"] for r in daily)
    avg_day = round(total / len(daily), 0) if daily else 0

    cfg = get_config()
    forecast_stats = {}
    forecast_path = cfg.ml_results_dir / "traffic_forecast_stats.json"
    if forecast_path.exists():
        forecast_stats = json.loads(forecast_path.read_text(encoding="utf-8"))

    return {
        "source": "main.fact_flights + main.dim_date + ml/results/traffic_forecast_stats.json",
        "total_flights": total,
        "days_observed": len(daily),
        "avg_daily_flights": avg_day,
        "peak_days": peaks,
        "lowest_days": lows,
        "first_day": daily[0] if daily else None,
        "last_day": daily[-1] if daily else None,
        "forecast_stats": forecast_stats,
    }


def _fetch_top_events() -> dict[str, Any]:
    rows = query_all(
        """
        SELECT
            event_type AS type_evenement,
            COUNT(*)::BIGINT AS nombre_evenements,
            COUNT(DISTINCT flight_id)::BIGINT AS vols_distincts
        FROM dbt_analytics_staging.stg_flight_events
        GROUP BY event_type
        ORDER BY nombre_evenements DESC
        LIMIT 12
        """
    )
    total_events = query_one("SELECT COUNT(*)::BIGINT AS total FROM dbt_analytics_staging.stg_flight_events").get("total", 0)
    return {
        "source": "dbt_analytics_staging.stg_flight_events",
        "total_events": total_events,
        "rows": rows,
        "columns": ["type_evenement", "nombre_evenements", "vols_distincts"],
    }


def _fetch_top_routes() -> dict[str, Any]:
    rows = query_all(
        """
        SELECT
            departure_airport AS depart,
            arrival_airport AS arrivee,
            departure_country AS pays_dep,
            arrival_country AS pays_arr,
            flight_count AS vols,
            avg_airborne_v2_min AS duree_vol_moy_min,
            avg_distance_nm AS distance_moy_nm
        FROM dbt_analytics_marts.mart_route_kpis
        ORDER BY flight_count DESC
        LIMIT 10
        """
    )
    return {
        "source": "dbt_analytics_marts.mart_route_kpis",
        "rows": rows,
        "columns": ["depart", "arrivee", "pays_dep", "pays_arr", "vols", "duree_vol_moy_min", "distance_moy_nm"],
    }


def _fetch_top_aircraft() -> dict[str, Any]:
    rows = query_all(
        """
        SELECT
            ac.typecode AS type_aeronef,
            COUNT(*)::BIGINT AS vols,
            ROUND(AVG(f.observed_duration_min), 1) AS duree_moy_min,
            ROUND(AVG(f.max_distance_flown_nm) FILTER (WHERE f.max_distance_flown_nm > 0), 0) AS distance_moy_nm
        FROM main.fact_flights f
        JOIN main.dim_aircraft ac ON f.aircraft_key = ac.aircraft_key
        WHERE ac.typecode IS NOT NULL AND ac.typecode <> ''
          AND NOT f.is_short_fragment AND NOT f.is_long_outlier
        GROUP BY ac.typecode
        ORDER BY vols DESC
        LIMIT 10
        """
    )
    return {
        "source": "main.fact_flights + main.dim_aircraft",
        "rows": rows,
        "columns": ["type_aeronef", "vols", "duree_moy_min", "distance_moy_nm"],
    }


def _fetch_anomalies_summary() -> dict[str, Any]:
    cfg = get_config()
    stats_path = cfg.ml_results_dir / "anomaly_detection_stats.json"
    pq_path = cfg.ml_results_dir / "anomalies_detected.parquet"
    if not stats_path.exists() or not pq_path.exists():
        return {"available": False}

    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    pq_str = str(pq_path).replace("\\", "/")
    con = duckdb.connect()
    try:
        top_flights = con.execute(
            f"""
            SELECT
                CAST(flight_id AS VARCHAR) AS flight_id,
                dof::DATE::VARCHAR AS date_vol,
                COALESCE(NULLIF(adep, ''), 'N/A') AS depart,
                COALESCE(NULLIF(ades, ''), 'N/A') AS arrivee,
                COALESCE(NULLIF(icao_operator, ''), 'N/A') AS operateur,
                COALESCE(NULLIF(typecode, ''), 'N/A') AS avion,
                ROUND(observed_duration_min, 1) AS duree_min,
                ROUND(taxi_out_min, 1) AS taxi_out_min,
                level_segment_count AS segments_niveau,
                ROUND(anomaly_score, 4) AS score_anomalie
            FROM read_parquet('{pq_str}')
            ORDER BY anomaly_score ASC
            LIMIT 10
            """
        )
        cols = [d[0] for d in top_flights.description]
        top_rows = [dict(zip(cols, r)) for r in top_flights.fetchall()]

        top_airports = con.execute(
            f"""
            SELECT COALESCE(NULLIF(adep, ''), 'Inconnu') AS aeroport, COUNT(*)::BIGINT AS anomalies
            FROM read_parquet('{pq_str}')
            GROUP BY 1 ORDER BY anomalies DESC LIMIT 5
            """
        ).fetchall()

        high_taxi = con.execute(
            f"SELECT COUNT(*)::BIGINT FROM read_parquet('{pq_str}') WHERE taxi_out_min > 30"
        ).fetchone()[0]
        high_duration = con.execute(
            f"SELECT COUNT(*)::BIGINT FROM read_parquet('{pq_str}') WHERE observed_duration_min > 360"
        ).fetchone()[0]
    finally:
        con.close()

    return {
        "available": True,
        "source": "ml/results/anomalies_detected.parquet + anomaly_detection_stats.json",
        "stats": stats,
        "top_flights": top_rows,
        "columns": [
            "flight_id", "date_vol", "depart", "arrivee", "operateur",
            "avion", "duree_min", "taxi_out_min", "segments_niveau", "score_anomalie",
        ],
        "top_anomaly_airports": [{"aeroport": r[0], "anomalies": r[1]} for r in top_airports],
        "taxi_out_over_30_count": high_taxi,
        "duration_over_6h_count": high_duration,
    }


def _fetch_overview_summary() -> dict[str, Any]:
    ov = query_one(
        """
        SELECT
            COUNT(*)::BIGINT AS total_flights,
            COUNT(*) FILTER (WHERE NOT is_short_fragment AND NOT is_long_outlier)::BIGINT AS valid_flights,
            COUNT(*) FILTER (WHERE is_short_fragment)::BIGINT AS short_fragments,
            COUNT(*) FILTER (WHERE is_long_outlier)::BIGINT AS long_outliers,
            ROUND(AVG(observed_duration_min) FILTER (WHERE NOT is_short_fragment AND NOT is_long_outlier), 1) AS avg_duration_min,
            ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY taxi_out_min)
                  FILTER (WHERE taxi_out_min > 0 AND taxi_out_min < 120), 1) AS median_taxi_out_min,
            ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY taxi_in_min)
                  FILTER (WHERE taxi_in_min > 0 AND taxi_in_min < 60), 1) AS median_taxi_in_min
        FROM main.fact_flights
        """
    )
    dims = query_one(
        """
        SELECT
            (SELECT COUNT(*)::BIGINT FROM main.dim_airport) AS total_airports,
            (SELECT COUNT(*)::BIGINT FROM main.dim_operator WHERE operator_code <> '-') AS total_operators,
            (SELECT COUNT(*)::BIGINT FROM main.dim_aircraft) AS total_aircraft,
            (SELECT COUNT(*)::BIGINT FROM dbt_analytics_staging.stg_flight_events) AS total_events
        """
    )
    return {"source": "main.fact_flights + dimensions", **ov, **dims}


def _get_entity_catalog() -> dict[str, set[str]]:
    def _load() -> dict[str, set[str]]:
        try:
            airports = {
                r["airport_code"].upper()
                for r in query_all("SELECT airport_code FROM main.dim_airport WHERE airport_code IS NOT NULL")
                if r.get("airport_code")
            }
            operators = {
                r["operator_code"].upper()
                for r in query_all(
                    "SELECT operator_code FROM main.dim_operator WHERE operator_code IS NOT NULL AND operator_code <> '-'"
                )
                if r.get("operator_code")
            }
            return {"airports": airports, "operators": operators}
        except Exception:
            return {"airports": set(), "operators": set()}

    return cached("assistant_entity_catalog", 600, _load)


def _extract_entities(question: str) -> dict[str, list[str]]:
    """Extract valid OACI airport and airline operator codes referenced in `question`."""
    catalog = _get_entity_catalog()
    q_norm = _normalize(question)
    tokens = re.findall(r"\b[A-Za-z0-9]{2,5}\b", question.upper())

    found_airports: list[str] = []
    found_operators: list[str] = []

    for alias, code in AIRPORT_NAME_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", q_norm) and code in catalog["airports"]:
            if code not in found_airports:
                found_airports.append(code)

    for alias, code in AIRLINE_NAME_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", q_norm) and code in catalog["operators"]:
            if code not in found_operators:
                found_operators.append(code)

    stopwords = {"OPDI", "ML", "BI", "KPI", "FL50", "ADS", "OACI", "QUEL", "QUELS", "POUR", "DANS", "AVEC", "SONT"}
    for tok in tokens:
        if tok in stopwords:
            continue
        if len(tok) == 4 and tok in catalog["airports"] and tok not in found_airports:
            found_airports.append(tok)
        elif len(tok) in {2, 3} and tok in catalog["operators"] and tok not in found_operators:
            found_operators.append(tok)

    return {
        "airports": found_airports[:2],
        "operators": found_operators[:2],
    }


def _fetch_specific_airport(code: str) -> dict[str, Any] | None:
    from backend.services.role_space_service import get_airport_space_data

    try:
        data = get_airport_space_data(code)
    except Exception:
        return None
    return {
        "source": f"main.dim_airport + dbt_analytics_marts.mart_airport_daily_kpis ({code})",
        "airport": data["airport"],
        "kpis": data["kpis"],
        "events_top": data["events_on_airport"][:8],
        "anomalies_top": data["anomalies"]["items"][:8],
        "anomalies_total": data["anomalies"]["total"],
    }


def _fetch_specific_operator(code: str) -> dict[str, Any] | None:
    from backend.services.role_space_service import get_airline_space_data

    try:
        data = get_airline_space_data(code)
    except Exception:
        return None
    return {
        "source": f"main.fact_flights + main.dim_operator + ml/results ({code})",
        "operator_code": data["operator_code"],
        "kpis": data["kpis"],
        "fleet_types": data["fleet_types"][:8],
        "top_routes": data["top_routes"][:8],
        "anomalies_top": data["anomalies"]["items"][:8],
        "anomalies_total": data["anomalies"]["total"],
    }


def _fetch_perturbations_and_ml() -> dict[str, Any]:
    from backend.services.ml_service import (
        get_perturbations_summary,
        get_traffic_forecast_overview,
    )

    pert = get_perturbations_summary()
    fc = get_traffic_forecast_overview()
    return {
        "source": "main.fact_flights + ml/results/anomaly_detection_stats.json + ml/results/traffic_forecast_stats.json",
        "indicators": pert["indicators"],
        "top_taxi_out_airports": pert["top_taxi_out_airports"][:5],
        "forecast_stats": fc.get("stats") if fc.get("available") else {},
        "forecast_test_comparison": fc.get("test_comparison", []) if fc.get("available") else [],
    }


def _detect_intents(question: str, entities: dict[str, list[str]] | None = None) -> list[str]:
    q = _normalize(question)
    intents: list[str] = []

    if entities and entities.get("airports"):
        intents.append("specific_airport")
    if entities and entities.get("operators"):
        intents.append("specific_operator")

    if any(w in q for w in ["retard", "annulation", "meteo", "weather", "horaire prevu", "otp", "delay"]):
        intents.append("limitations")
    if any(w in q for w in ["aeroport", "airport", "piste", "taxi", "roulage"]):
        intents.append("airports")
    if any(w in q for w in ["operateur", "compagnie", "airline", "carrier"]):
        intents.append("operators")
    if any(w in q for w in ["avion", "aeronef", "flotte", "typecode", "aircraft"]):
        intents.append("aircraft")
    if any(w in q for w in ["evenement", "event", "decollage", "atterrissage", "take-off", "landing", "jalon"]):
        intents.append("events")
    if any(w in q for w in ["route", "trajet", "o-d", "origine", "destination", "paire"]):
        intents.append("routes")
    if any(w in q for w in ["perturbation", "fragment", "outlier", "congestion", "machine learning", "modele", "isolation forest", "ridge"]):
        intents.append("ml_perturbations")
    if any(w in q for w in ["anomalie", "outlier", "aberrant", "perturbation", "surveiller", "suspect", "score"]):
        intents.append("anomalies")
    if any(w in q for w in ["evolution", "tendance", "trafic", "prevision", "periode", "forte activite", "pic", "jour", "semaine", "weekend", "week-end", "ridge"]):
        intents.append("traffic")

    if not intents:
        intents.append("overview")
    return intents


def _build_context_bundle(
    intents: list[str], entities: dict[str, list[str]] | None = None
) -> dict[str, Any]:
    bundle: dict[str, Any] = {"overview": _fetch_overview_summary()}
    if entities:
        if entities.get("airports"):
            ap_details = [d for c in entities["airports"] if (d := _fetch_specific_airport(c))]
            if ap_details:
                bundle["specific_airports"] = ap_details
        if entities.get("operators"):
            op_details = [d for c in entities["operators"] if (d := _fetch_specific_operator(c))]
            if op_details:
                bundle["specific_operators"] = op_details
    if "airports" in intents:
        bundle["top_airports"] = _fetch_top_airports()
    if "operators" in intents:
        bundle["top_operators"] = _fetch_top_operators()
    if "aircraft" in intents:
        bundle["top_aircraft"] = _fetch_top_aircraft()
    if "events" in intents:
        bundle["top_events"] = _fetch_top_events()
    if "routes" in intents:
        bundle["top_routes"] = _fetch_top_routes()
    if "anomalies" in intents:
        bundle["anomalies"] = _fetch_anomalies_summary()
    if "ml_perturbations" in intents:
        bundle["ml_perturbations"] = _fetch_perturbations_and_ml()
        bundle["anomalies"] = _fetch_anomalies_summary()
    if "traffic" in intents:
        bundle["traffic"] = _fetch_traffic_evolution_and_peaks()
    if "overview" in intents:
        bundle["top_airports"] = _fetch_top_airports()
        bundle["top_operators"] = _fetch_top_operators()
        bundle["traffic"] = _fetch_traffic_evolution_and_peaks()
        bundle["anomalies"] = _fetch_anomalies_summary()
    return bundle


def _format_int(v: Any) -> str:
    if v is None:
        return "N/A"
    try:
        return f"{int(v):,}".replace(",", " ")
    except Exception:
        return str(v)


def _deterministic_french_answer(question: str, intents: list[str], bundle: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """Produce a structured, verified French answer and optional primary table from DuckDB & ML facts."""
    sections: list[str] = []
    primary_table: dict[str, Any] | None = None
    ov = bundle["overview"]

    if "limitations" in intents:
        sections.append(
            "### Limite importante du jeu de données OPDI v0.0.2\n"
            "Les données **OPDI v0.0.2 (OpenSky Network)** reposent sur des observations ADS-B réelles et **ne contiennent ni horaires prévisionnels, ni retards officiels (OTP-15), ni annulations, ni données météorologiques**. "
            "Il n'est donc pas possible de calculer un taux de retard ou d'annulation.\n\n"
            f"En revanche, la plateforme permet d'analyser **{ _format_int(ov['total_flights']) } vols observés** (septembre 2026), les temps de roulage (`taxi-out` médian : **{ov['median_taxi_out_min']} min**), "
            "et les **anomalies statistiques** détectées par Isolation Forest."
        )

    if "specific_airports" in bundle:
        for item in bundle["specific_airports"]:
            ap_info = item["airport"]
            kp = item["kpis"]
            sections.append(
                f"### Analyse de l'aéroport **{ap_info['airport_code']} — {ap_info['airport_name']}** ({ap_info['country']}, {ap_info['airport_type']})\n"
                f"- **Mouvements totaux :** {_format_int(kp['total_movements'])} "
                f"({_format_int(kp['total_departures'])} départs / {_format_int(kp['total_arrivals'])} arrivées)\n"
                f"- **Temps de roulage :** taxi-out moyen **{kp.get('avg_taxi_out_min') or 'N/A'} min**, "
                f"taxi-in moyen **{kp.get('avg_taxi_in_min') or 'N/A'} min** (occupation piste : {kp.get('avg_runway_occupancy_s') or 'N/A'} s)\n"
                f"- **Anomalies ML détectées :** **{_format_int(item['anomalies_total'])} vols** impliquant {ap_info['airport_code']}."
            )
            if primary_table is None and item["anomalies_top"]:
                primary_table = {
                    "title": f"Principales anomalies liées à {ap_info['airport_code']}",
                    "columns": ["Flight ID", "Date", "ADEP", "ADES", "Opérateur", "Avion", "Durée (min)", "Taxi-out", "Score"],
                    "rows": [
                        [
                            r["flight_id"], r["dof"], r["adep"] or "—", r["ades"] or "—",
                            r["icao_operator"] or "—", r["typecode"] or "—",
                            r["observed_duration_min"], r["taxi_out_min"], r["anomaly_score"],
                        ]
                        for r in item["anomalies_top"]
                    ],
                }
            elif primary_table is None and item["events_top"]:
                primary_table = {
                    "title": f"Événements observés sur {ap_info['airport_code']}",
                    "columns": ["Type d'événement", "Occurrences", "Vols distincts"],
                    "rows": [[e["event_type"], e["event_count"], e["distinct_flights"]] for e in item["events_top"]],
                }

    if "specific_operators" in bundle:
        for item in bundle["specific_operators"]:
            op_code = item["operator_code"]
            kp = item["kpis"]
            fleet_txt = ", ".join(
                f"**{f['typecode']}** ({_format_int(f['flights'])})" for f in item["fleet_types"][:3]
            )
            sections.append(
                f"### Analyse de la compagnie / opérateur **{op_code}**\n"
                f"- **Volume de vols :** **{_format_int(kp['total_flights'])} vols** (dont **{_format_int(kp['valid_flights'])} valides** sur **{_format_int(kp['distinct_aircraft'])} appareils**)\n"
                f"- **Performances moyennes :** durée observée **{kp.get('avg_duration_min') or 'N/A'} min**, "
                f"taxi-out **{kp.get('avg_taxi_out_min') or 'N/A'} min**, taxi-in **{kp.get('avg_taxi_in_min') or 'N/A'} min**\n"
                f"- **Flotte dominante :** {fleet_txt or 'Non renseignée'}\n"
                f"- **Anomalies ML :** **{_format_int(item['anomalies_total'])} vols** classés atypiques par Isolation Forest."
            )
            if primary_table is None and item["top_routes"]:
                primary_table = {
                    "title": f"Principales routes exploitées par {op_code}",
                    "columns": ["Départ", "Arrivée", "Vols", "Durée moy (min)", "Distance moy (NM)"],
                    "rows": [
                        [r["departure_airport"], r["arrival_airport"], r["flights"], r["avg_airborne_v2_min"], r["avg_distance_nm"]]
                        for r in item["top_routes"]
                    ],
                }
            elif primary_table is None and item["anomalies_top"]:
                primary_table = {
                    "title": f"Principales anomalies détectées pour {op_code}",
                    "columns": ["Flight ID", "Date", "ADEP", "ADES", "Avion", "Durée (min)", "Taxi-out", "Score"],
                    "rows": [
                        [
                            r["flight_id"], r["dof"], r["adep"] or "—", r["ades"] or "—",
                            r["typecode"] or "—", r["observed_duration_min"], r["taxi_out_min"], r["anomaly_score"],
                        ]
                        for r in item["anomalies_top"]
                    ],
                }

    if "ml_perturbations" in bundle:
        mp = bundle["ml_perturbations"]
        ind = mp["indicators"]
        fc = mp.get("forecast_stats") or {}
        fc_rows = mp.get("forecast_test_comparison") or []
        sections.append(
            "### Synthèse des perturbations & résultats Machine Learning\n"
            f"- **Indicateurs de perturbation (`fact_flights`, {_format_int(ind['total_flights'])} vols) :** "
            f"**{_format_int(ind['short_fragments'])}** fragments courts, "
            f"**{_format_int(ind['long_outliers_24h'])}** vols > 24 h (`is_long_outlier`), "
            f"**{_format_int(ind['taxi_out_over_30_min'])}** roulages départ > 30 min et "
            f"**{_format_int(ind['taxi_in_over_20_min'])}** roulages arrivée > 20 min.\n"
            + (
                f"- **Prévision Ridge Regression (`alpha=1.0`) :** entraînée sur **{fc.get('train_days')} jours** "
                f"et testée sur **{fc.get('test_days')} jours** (27–30 sept. 2026) — "
                f"MAE = **{fc.get('mae_flights')} vols/j**, MAPE = **{fc.get('mape_pct')} %**, R² = **{fc.get('r2_score')}**. "
                "*(Le R² négatif reflète la fenêtre courte d'un seul mois après calcul des lags à 14 jours.)*"
                if fc
                else ""
            )
        )
        if primary_table is None and fc_rows:
            primary_table = {
                "title": "Comparaison trafic réel vs prédit (Ridge Regression — fenêtre test)",
                "columns": ["Date", "Trafic réel", "Trafic prédit", "Écart"],
                "rows": [
                    [r["date"], r["actual_flights"], r["predicted_flights"], r["error"]]
                    for r in fc_rows
                ],
            }

    if "airports" in intents and "top_airports" in bundle and "specific_airports" not in bundle:
        ap = bundle["top_airports"]
        rows = ap["rows"]
        if rows:
            top1 = rows[0]
            top3 = ", ".join(f"**{r['code_oaci']}** ({_format_int(r['total_mouvements'])} mouv.)" for r in rows[:3])
            taxi_txt = (
                f" et un taxi-out moyen de **{top1['taxi_out_moy_min']} min**"
                if top1.get("taxi_out_moy_min") is not None
                else ""
            )
            sections.append(
                f"### Aéroports les plus actifs (septembre 2026)\n"
                f"Sur les **{_format_int(ov['total_airports'])} aéroports** référencés, le trafic est dominé par {top3}. "
                f"**{top1['code_oaci']} ({top1['aeroport']})** arrive en tête avec **{_format_int(top1['total_mouvements'])} mouvements** "
                f"({_format_int(top1['departs'])} départs / {_format_int(top1['arrivees'])} arrivées){taxi_txt}."
            )
            primary_table = {
                "title": "Top 10 aéroports par volume de mouvements",
                "columns": ["Code OACI", "Aéroport", "Pays", "Départs", "Arrivées", "Total mouvements", "Taxi-out moy (min)"],
                "rows": [
                    [r["code_oaci"], r["aeroport"], r["pays"], r["departs"], r["arrivees"], r["total_mouvements"], r["taxi_out_moy_min"]]
                    for r in rows
                ],
            }

    if "operators" in intents and "top_operators" in bundle and "specific_operators" not in bundle:
        ops = bundle["top_operators"]
        rows = ops["rows"]
        if rows:
            top1 = rows[0]
            top3 = ", ".join(f"**{r['code_operateur']}** ({_format_int(r['vols_totaux'])} vols)" for r in rows[:3])
            sections.append(
                f"### Opérateurs aériens principaux\n"
                f"Parmi les **{_format_int(ov['total_operators'])} opérateurs identifiés**, l'opérateur réalisant le plus de vols est **{top1['code_operateur']}** "
                f"avec **{_format_int(top1['vols_totaux'])} vols** (dont **{_format_int(top1['vols_valides'])} vols valides** et une durée moyenne observée de **{top1['duree_moy_min']} min**).\n\n"
                f"Podium : {top3}."
            )
            if primary_table is None:
                primary_table = {
                    "title": "Top 10 opérateurs par volume de vols",
                    "columns": ["Code OACI", "Vols totaux", "Vols valides", "Durée moy (min)", "Taxi-out moy (min)"],
                    "rows": [
                        [r["code_operateur"], r["vols_totaux"], r["vols_valides"], r["duree_moy_min"], r["taxi_out_moy_min"]]
                        for r in rows
                    ],
                }

    if "traffic" in intents and "traffic" in bundle:
        tr = bundle["traffic"]
        peaks = tr["peak_days"]
        lows = tr["lowest_days"]
        fc = tr.get("forecast_stats") or {}
        peak_str = ", ".join(f"**{p['date']}** ({p['jour_semaine']}, {_format_int(p['vols_totaux'])} vols)" for p in peaks[:3])
        low_str = ", ".join(f"**{l['date']}** ({l['jour_semaine']}, {_format_int(l['vols_totaux'])} vols)" for l in lows[:2])
        fc_txt = ""
        if fc:
            fc_txt = (
                f"\n- **Prévision Ridge (fenêtre de test 27–30 sept.) :** MAE = **{fc.get('mae_flights')} vols/jour**, "
                f"MAPE = **{fc.get('mape_pct')} %**, R² = **{fc.get('r2_score')}** (modèle entraîné sur {fc.get('train_days')} jours après calcul des lags 7j/14j)."
            )
        sections.append(
            f"### Évolution du trafic & périodes de forte activité\n"
            f"Sur les **{tr['days_observed']} jours** de septembre 2026 (**{_format_int(tr['total_flights'])} vols**), "
            f"la moyenne quotidienne s'établit à **{_format_int(tr['avg_daily_flights'])} vols/jour** :\n"
            f"- **Jours de plus forte activité :** {peak_str}.\n"
            f"- **Jours les plus calmes :** {low_str}.{fc_txt}"
        )
        if primary_table is None:
            primary_table = {
                "title": "Top 5 jours de plus forte activité (septembre 2026)",
                "columns": ["Date", "Jour", "Vols totaux", "Vols valides"],
                "rows": [
                    [p["date"], p["jour_semaine"], p["vols_totaux"], p["vols_valides"]]
                    for p in peaks
                ],
            }

    if "events" in intents and "top_events" in bundle:
        ev = bundle["top_events"]
        rows = ev["rows"]
        top3 = ", ".join(f"**{r['type_evenement']}** ({_format_int(r['nombre_evenements'])})" for r in rows[:3])
        sections.append(
            f"### Événements aéronautiques observés\n"
            f"La table `stg_flight_events` recense **{_format_int(ev['total_events'])} événements**. "
            f"Les plus fréquents sont : {top3}."
        )
        if primary_table is None:
            primary_table = {
                "title": "Événements aéronautiques les plus fréquents",
                "columns": ["Type d'événement", "Nombre d'occurrences", "Vols distincts"],
                "rows": [[r["type_evenement"], r["nombre_evenements"], r["vols_distincts"]] for r in rows],
            }

    if "anomalies" in intents and "anomalies" in bundle:
        an = bundle["anomalies"]
        if an.get("available"):
            st = an["stats"]
            top_ap = ", ".join(f"**{a['aeroport']}** ({_format_int(a['anomalies'])})" for a in an["top_anomaly_airports"][:3])
            sections.append(
                f"### Anomalies détectées (Isolation Forest)\n"
                f"Sur **{_format_int(st['total_flights_analyzed'])} vols analysés** (disposant d'au moins 2 features opérationnelles), "
                f"**{_format_int(st['anomalies_detected'])} vols ({st['anomaly_rate_pct']} %)** ont été classés comme anomalies :\n"
                f"- **Signaux principaux à surveiller :** **{_format_int(an['taxi_out_over_30_count'])} vols** avec un taxi-out > 30 min et "
                f"**{_format_int(an['duration_over_6h_count'])} vols** d'une durée observée > 6 h.\n"
                f"- **Aéroports de départ les plus concernés :** {top_ap}.\n"
                f"- *Rappel méthodologique : il s'agit d'outliers statistiques sur les temps observés (roulage, durée, segments de croisière), et non de retards horaires.*"
            )
            if primary_table is None:
                primary_table = {
                    "title": "Top 10 vols les plus atypiques (score Isolation Forest le plus bas)",
                    "columns": ["Flight ID", "Date", "Départ", "Arrivée", "Opérateur", "Avion", "Durée (min)", "Taxi-out (min)", "Score"],
                    "rows": [
                        [
                            r["flight_id"], r["date_vol"], r["depart"], r["arrivee"],
                            r["operateur"], r["avion"], r["duree_min"], r["taxi_out_min"], r["score_anomalie"],
                        ]
                        for r in an["top_flights"]
                    ],
                }

    if "routes" in intents and "top_routes" in bundle:
        rt = bundle["top_routes"]
        rows = rt["rows"]
        if rows:
            top1 = rows[0]
            sections.append(
                f"### Routes O-D les plus fréquentées\n"
                f"La liaison la plus fréquente est **{top1['depart']} → {top1['arrivee']}** avec **{_format_int(top1['vols'])} vols** "
                f"(durée moyenne en vol : **{top1['duree_vol_moy_min']} min**, distance moyenne : **{top1['distance_moy_nm']} NM**)."
            )
            if primary_table is None:
                primary_table = {
                    "title": "Top 10 routes Origine-Destination",
                    "columns": ["Départ", "Arrivée", "Pays dép.", "Pays arr.", "Vols", "Durée moy (min)", "Distance moy (NM)"],
                    "rows": [
                        [r["depart"], r["arrivee"], r["pays_dep"], r["pays_arr"], r["vols"], r["duree_vol_moy_min"], r["distance_moy_nm"]]
                        for r in rows
                    ],
                }

    if "aircraft" in intents and "top_aircraft" in bundle:
        ac = bundle["top_aircraft"]
        rows = ac["rows"]
        if rows:
            top1 = rows[0]
            sections.append(
                f"### Types d'aéronefs dominants\n"
                f"Sur **{_format_int(ov['total_aircraft'])} appareils** référencés, le type le plus actif est **{top1['type_aeronef']}** "
                f"avec **{_format_int(top1['vols'])} vols valides** (durée moyenne : **{top1['duree_moy_min']} min**)."
            )
            if primary_table is None:
                primary_table = {
                    "title": "Top 10 types d'aéronefs",
                    "columns": ["Typecode", "Vols valides", "Durée moy (min)", "Distance moy (NM)"],
                    "rows": [[r["type_aeronef"], r["vols"], r["duree_moy_min"], r["distance_moy_nm"]] for r in rows],
                }

    if not sections:
        sections.append(
            f"### Synthèse des données OPDI disponibles (septembre 2026)\n"
            f"- **Vols totaux :** {_format_int(ov['total_flights'])} (dont **{_format_int(ov['valid_flights'])} vols valides**)\n"
            f"- **Aéroports :** {_format_int(ov['total_airports'])} | **Opérateurs :** {_format_int(ov['total_operators'])} | **Aéronefs :** {_format_int(ov['total_aircraft'])}\n"
            f"- **Événements :** {_format_int(ov['total_events'])} | **Durée moyenne :** {ov['avg_duration_min']} min | **Taxi-out médian :** {ov['median_taxi_out_min']} min\n\n"
            "Posez une question plus précise sur les aéroports, opérateurs, anomalies ML, événements ou tendances du trafic."
        )

    return "\n\n".join(sections), primary_table


def _call_external_llm(
    question: str,
    history: list[dict[str, Any]],
    bundle: dict[str, Any],
) -> tuple[str | None, str, str | None]:
    """
    If an external LLM provider is configured in .env (OpenAI, Gemini, or Ollama),
    synthesize a grounded answer strictly from `bundle`.
    Returns (text_or_none, engine_used, fallback_reason_or_none).
    Never exposes API keys, never generates or executes SQL, never modifies DuckDB.
    """
    cfg = get_config()
    system_prompt = (
        "Tu es l'assistant IA de la plateforme AirAnalytics / OPDI – Aviation Intelligence. "
        "Réponds en français de manière claire, structurée et professionnelle. "
        "RÈGLES STRICTES : "
        "1) Utilise EXCLUSIVEMENT les données JSON vérifiées fournies ci-dessous. "
        "2) N'invente JAMAIS aucun chiffre, nom d'aéroport, opérateur, vol ou prévision. "
        "3) Si une donnée n'est pas disponible dans OPDI v0.0.2 (comme les retards par rapport aux horaires prévus, les annulations ou la météo), dis-le explicitement. "
        "4) Cite les chiffres clés avec précision et rappelle s'il s'agit d'anomalies statistiques ou de données d'un mois (septembre 2026)."
    )
    compact_context = json.dumps(bundle, ensure_ascii=False, default=str)[:14000]
    user_prompt = (
        f"Question de l'utilisateur : {question}\n\n"
        f"Données vérifiées extraites en lecture seule de DuckDB et du Machine Learning :\n{compact_context}"
    )

    provider = cfg.llm_provider
    if provider == "local":
        return None, "local_analytical", None

    if provider == "auto":
        if cfg.openai_api_key:
            provider = "openai"
        elif cfg.gemini_api_key:
            provider = "gemini"
        else:
            return None, "local_analytical", None

    try:
        if provider == "openai":
            if not cfg.openai_api_key:
                return None, "local_analytical", "OPENAI_API_KEY absente dans .env."
            msgs = [{"role": "system", "content": system_prompt}]
            for m in history[-6:]:
                if m.get("role") in {"user", "assistant"} and m.get("content"):
                    msgs.append({"role": m["role"], "content": m["content"]})
            msgs.append({"role": "user", "content": user_prompt})
            with httpx.Client(timeout=25.0) as client:
                r = client.post(
                    f"{cfg.openai_base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {cfg.openai_api_key}"},
                    json={"model": cfg.openai_model, "messages": msgs, "temperature": 0.1},
                )
                r.raise_for_status()
                text = r.json()["choices"][0]["message"]["content"]
                return text, f"openai:{cfg.openai_model}", None

        if provider == "gemini":
            if not cfg.gemini_api_key:
                return None, "local_analytical", "GEMINI_API_KEY absente dans .env."
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{cfg.gemini_model}:generateContent?key={cfg.gemini_api_key}"
            )
            contents = []
            for m in history[-6:]:
                if m.get("role") == "user" and m.get("content"):
                    contents.append({"role": "user", "parts": [{"text": m["content"]}]})
                elif m.get("role") == "assistant" and m.get("content"):
                    contents.append({"role": "model", "parts": [{"text": m["content"]}]})
            contents.append({"role": "user", "parts": [{"text": user_prompt}]})
            with httpx.Client(timeout=25.0) as client:
                r = client.post(
                    url,
                    json={
                        "system_instruction": {"parts": [{"text": system_prompt}]},
                        "contents": contents,
                        "generationConfig": {"temperature": 0.1},
                    },
                )
                r.raise_for_status()
                candidates = r.json().get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    if parts and parts[0].get("text"):
                        return parts[0]["text"], f"gemini:{cfg.gemini_model}", None
                return None, "local_analytical", "Réponse Gemini vide."

        if provider == "ollama":
            msgs = [{"role": "system", "content": system_prompt}]
            for m in history[-6:]:
                if m.get("role") in {"user", "assistant"} and m.get("content"):
                    msgs.append({"role": m["role"], "content": m["content"]})
            msgs.append({"role": "user", "content": user_prompt})
            with httpx.Client(timeout=25.0) as client:
                r = client.post(
                    f"{cfg.ollama_base_url}/api/chat",
                    json={"model": cfg.ollama_model, "messages": msgs, "stream": False},
                )
                r.raise_for_status()
                content = r.json().get("message", {}).get("content")
                if content:
                    return content, f"ollama:{cfg.ollama_model}", None
                return None, "local_analytical", "Réponse Ollama vide."

        return None, "local_analytical", f"Fournisseur LLM inconnu : {provider}"
    except httpx.TimeoutException:
        return None, "local_analytical_fallback", f"Délai dépassé lors de l'appel à {provider} (bascule locale)."
    except httpx.HTTPError as exc:
        return None, "local_analytical_fallback", f"Fournisseur {provider} indisponible (bascule locale : {exc.__class__.__name__})."
    except Exception:
        return None, "local_analytical_fallback", f"Erreur lors de l'appel à {provider} (bascule locale)."


def get_llm_status() -> dict[str, Any]:
    cfg = get_config()
    provider = cfg.llm_provider
    configured_provider = None
    active_mode = "local_analytical"

    if provider == "local":
        configured_provider = None
    elif (provider == "openai" or provider == "auto") and cfg.openai_api_key:
        configured_provider = f"OpenAI ({cfg.openai_model})"
        active_mode = "external_llm"
    elif (provider == "gemini" or provider == "auto") and cfg.gemini_api_key:
        configured_provider = f"Google Gemini ({cfg.gemini_model})"
        active_mode = "external_llm"
    elif provider == "ollama":
        configured_provider = f"Ollama ({cfg.ollama_model})"
        active_mode = "external_llm"

    return {
        "mode": active_mode,
        "llm_provider_setting": provider,
        "external_llm_configured": configured_provider is not None,
        "provider_label": configured_provider
        or "Mode local — Moteur analytique connecté en lecture seule à DuckDB & ML",
        "capabilities_note": (
            "Architecture contrôlée : extraction par requêtes SQL prédéfinies sur DuckDB + résultats ML "
            "(sans RAG vectoriel ni Text-to-SQL libre)."
        ),
        "supported_env_vars": [
            "LLM_PROVIDER (auto | openai | gemini | ollama | local)",
            "OPENAI_API_KEY / OPENAI_MODEL",
            "GEMINI_API_KEY / GEMINI_MODEL",
            "OLLAMA_BASE_URL / OLLAMA_MODEL",
        ],
    }


def _build_scoped_response(
    question: str,
    intents: list[str],
    user_scope: dict[str, Any],
) -> tuple[dict[str, Any], str, dict[str, Any] | None]:
    """Restrict Assistant IA context strictly to the user's airport or airline scope."""
    from backend.services.role_space_service import (
        get_airline_space_data,
        get_airport_space_data,
    )

    role = user_scope.get("role")
    if role == "responsable_aeroport":
        ap_code = user_scope.get("airport_code") or ""
        data = get_airport_space_data(ap_code)
        ap = data["airport"]
        kp = data["kpis"]
        bundle = {
            "scope": f"Aéroport {ap_code} uniquement",
            "airport": ap,
            "kpis": kp,
            "events_on_airport": data["events_on_airport"][:10],
            "anomalies_sample": data["anomalies"]["items"][:10],
            "source": f"Espace isolé aéroport {ap_code} (DuckDB + ML)",
        }
        lines = [
            f"### Données dédiées à l'aéroport **{ap_code} — {ap['airport_name']}** ({ap['country']})",
            f"- **Mouvements totaux :** {_format_int(kp['total_movements'])} "
            f"({_format_int(kp['total_departures'])} départs / {_format_int(kp['total_arrivals'])} arrivées)",
            f"- **Taxi-out moyen :** {kp['avg_taxi_out_min']} min | **Taxi-in moyen :** {kp['avg_taxi_in_min']} min",
            f"- **Anomalies détectées sur cet aéroport :** {_format_int(kp['anomalies_detected'])}",
            "",
            "*Restriction de sécurité : votre accès est limité exclusivement aux données de votre aéroport.*",
        ]
        if "limitations" in intents:
            lines.append(
                "\n*Limite OPDI v0.0.2 : les retards horaires, annulations et données météo ne sont pas disponibles.*"
            )
        table = None
        if "anomalies" in intents and data["anomalies"]["items"]:
            table = {
                "title": f"Anomalies récentes sur {ap_code}",
                "columns": ["Flight ID", "Date", "Départ", "Arrivée", "Opérateur", "Durée (min)", "Taxi-out (min)", "Score"],
                "rows": [
                    [
                        r["flight_id"], r["dof"], r["adep"], r["ades"],
                        r["icao_operator"] or "—", r["observed_duration_min"], r["taxi_out_min"], r["anomaly_score"],
                    ]
                    for r in data["anomalies"]["items"][:10]
                ],
            }
        elif data["events_on_airport"]:
            table = {
                "title": f"Événements observés sur {ap_code}",
                "columns": ["Type d'événement", "Occurrences", "Vols distincts"],
                "rows": [
                    [e["event_type"], e["event_count"], e["distinct_flights"]]
                    for e in data["events_on_airport"][:10]
                ],
            }
        return {"scoped": bundle}, "\n".join(lines), table

    # responsable_compagnie
    op_code = user_scope.get("operator_code") or ""
    data = get_airline_space_data(op_code)
    kp = data["kpis"]
    bundle = {
        "scope": f"Compagnie {op_code} uniquement",
        "kpis": kp,
        "fleet_types": data["fleet_types"][:10],
        "top_routes": data["top_routes"][:10],
        "anomalies_sample": data["anomalies"]["items"][:10],
        "source": f"Espace isolé opérateur {op_code} (DuckDB + ML)",
    }
    lines = [
        f"### Données dédiées à l'opérateur **{op_code}**",
        f"- **Vols observés :** {_format_int(kp['total_flights'])} (dont **{_format_int(kp['valid_flights'])} valides**)",
        f"- **Appareils distincts :** {_format_int(kp['distinct_aircraft'])} | **Durée moyenne :** {kp['avg_duration_min']} min",
        f"- **Taxi-out moyen :** {kp['avg_taxi_out_min']} min | **Anomalies détectées :** {_format_int(kp['anomalies_detected'])}",
        "",
        "*Restriction de sécurité : votre accès est limité exclusivement aux données de votre opérateur.*",
    ]
    if "limitations" in intents:
        lines.append(
            "\n*Limite OPDI v0.0.2 : les retards horaires, annulations et données météo ne sont pas disponibles.*"
        )
    table = None
    if "anomalies" in intents and data["anomalies"]["items"]:
        table = {
            "title": f"Anomalies détectées pour {op_code}",
            "columns": ["Flight ID", "Date", "Départ", "Arrivée", "Avion", "Durée (min)", "Taxi-out (min)", "Score"],
            "rows": [
                [
                    r["flight_id"], r["dof"], r["adep"] or "—", r["ades"] or "—",
                    r["typecode"] or "—", r["observed_duration_min"], r["taxi_out_min"], r["anomaly_score"],
                ]
                for r in data["anomalies"]["items"][:10]
            ],
        }
    elif data["top_routes"]:
        table = {
            "title": f"Principales routes exploitées par {op_code}",
            "columns": ["Départ", "Arrivée", "Vols", "Durée moy (min)", "Distance moy (NM)"],
            "rows": [
                [r["departure_airport"], r["arrival_airport"], r["flights"], r["avg_airborne_v2_min"], r["avg_distance_nm"]]
                for r in data["top_routes"][:10]
            ],
        }
    return {"scoped": bundle}, "\n".join(lines), table


def ask_assistant(
    question: str,
    conversation_id: str | None = None,
    owner_username: str | None = None,
    user_scope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Process a French natural-language question with strict DuckDB/ML grounding and save to conversation history."""
    clean_q = question.strip()
    if not clean_q:
        raise ValueError("La question ne peut pas être vide.")

    data = _load_conversations()
    if not conversation_id or conversation_id not in data:
        cid = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()
        conv = {
            "id": cid,
            "owner": owner_username,
            "title": (clean_q[:46] + "...") if len(clean_q) > 46 else clean_q,
            "created_at": now,
            "updated_at": now,
            "messages": [],
        }
    else:
        conv = data[conversation_id]
        if owner_username and conv.get("owner") and conv.get("owner") != owner_username:
            raise PermissionError("Accès refusé à cette conversation.")
        if conv.get("title") == "Nouvelle conversation" and not conv.get("messages"):
            conv["title"] = (clean_q[:46] + "...") if len(clean_q) > 46 else clean_q

    entities = _extract_entities(clean_q)
    intents = _detect_intents(clean_q, entities=entities)
    if user_scope and user_scope.get("role") in {"responsable_aeroport", "responsable_compagnie"}:
        bundle, fallback_text, primary_table = _build_scoped_response(clean_q, intents, user_scope)
    else:
        bundle = _build_context_bundle(intents, entities=entities)
        fallback_text, primary_table = _deterministic_french_answer(clean_q, intents, bundle)

    llm_text, engine_used, fallback_reason = _call_external_llm(
        clean_q, conv.get("messages", []), bundle
    )
    final_answer = llm_text if llm_text else fallback_text
    answer_mode = "external_llm" if llm_text else (
        "local_fallback" if engine_used == "local_analytical_fallback" else "local_analytical"
    )

    now = datetime.now(timezone.utc).isoformat()
    user_msg = {"role": "user", "content": clean_q, "timestamp": now}
    assistant_msg = {
        "role": "assistant",
        "content": final_answer,
        "table": primary_table,
        "intents": intents,
        "mode": answer_mode,
        "engine": engine_used,
        "fallback_reason": fallback_reason,
        "sources": sorted(
            {
                v["source"]
                for v in bundle.values()
                if isinstance(v, dict) and "source" in v
            }
        ),
        "timestamp": now,
    }

    conv["messages"].append(user_msg)
    conv["messages"].append(assistant_msg)
    conv["updated_at"] = now
    data[conv["id"]] = conv
    _save_conversations(data)

    return {
        "conversation_id": conv["id"],
        "title": conv["title"],
        "user_message": user_msg,
        "assistant_message": assistant_msg,
    }
