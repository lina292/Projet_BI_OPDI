"""FastAPI backend for OPDI / AirAnalytics – Aviation Intelligence."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.auth import (
    ROLE_ADMIN,
    ROLE_AIRLINE,
    ROLE_AIRPORT,
    get_current_user,
    get_optional_user,
    require_roles,
)
from backend.config import get_config
from backend.services.assistant_service import (
    SUGGESTED_QUESTIONS,
    ask_assistant,
    create_conversation,
    delete_conversation,
    get_conversation,
    get_llm_status,
    list_conversations,
)
from backend.services.auth_service import (
    authenticate_user,
    bootstrap_first_admin,
    create_user,
    get_available_scopes,
    get_bootstrap_status,
    list_users,
    update_user,
)
from backend.services.bi_service import (
    get_bi_aeroports,
    get_bi_evenements,
    get_bi_operateurs_avions,
    get_bi_vue_generale,
    get_overview_kpis,
)
from backend.services.ml_service import (
    get_anomalies_overview,
    get_perturbations_summary,
    get_traffic_forecast_overview,
)
from backend.services.powerbi_service import (
    fetch_powerbi_embed_token,
    get_powerbi_integration_status,
)
from backend.services.role_space_service import (
    get_airline_space_data,
    get_airport_space_data,
)

app = FastAPI(
    title="AirAnalytics / OPDI – Aviation Intelligence API",
    description="API analytique BI, Machine Learning, Assistant IA et RBAC pour AirAnalytics / OPDI.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    conversation_id: str | None = None


class NewConversationRequest(BaseModel):
    title: str = "Nouvelle conversation"


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=1, max_length=200)


class BootstrapAdminRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    email: str = Field(..., min_length=3, max_length=120)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=200)


class CreateUserRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    email: str = Field(..., min_length=3, max_length=120)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=200)
    role: str
    airport_code: str | None = None
    operator_code: str | None = None


class UpdateUserRequest(BaseModel):
    full_name: str | None = None
    role: str | None = None
    airport_code: str | None = None
    operator_code: str | None = None
    is_active: bool | None = None
    password: str | None = None


# ---------------------------------------------------------------------------
# Public / Visitor endpoints
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health() -> dict[str, Any]:
    cfg = get_config()
    return {
        "status": "ok",
        "duckdb_exists": cfg.duckdb_path.exists(),
        "pbix_exists": cfg.pbix_path.exists(),
        "ml_anomalies_exists": (cfg.ml_results_dir / "anomalies_detected.parquet").exists(),
        "ml_forecast_exists": (cfg.ml_results_dir / "traffic_forecast_test.parquet").exists(),
    }


@app.get("/api/overview")
def api_overview() -> dict[str, Any]:
    return get_overview_kpis()


@app.get("/api/about")
def api_about() -> dict[str, Any]:
    return {
        "platform_name": "AirAnalytics / OPDI – Aviation Intelligence",
        "title": "Conception d'une plateforme BI intégrant un assistant IA pour l'analyse des performances aériennes et l'anticipation des perturbations des vols",
        "data_sources": [
            {
                "name": "OPDI v0.0.2 (OpenSky Network / EUROCONTROL)",
                "description": "Observations ADS-B réelles : listes de vols, événements de trajectoire (30 types) et mesures (Distance flown, Time Passed).",
                "sample_period": "Septembre 2026 (2026-09-01 au 2026-09-30)",
            },
            {
                "name": "OurAirports (airports.csv & runways.csv)",
                "description": "Référentiel mondial des aéroports (codes OACI, coordonnées géographiques, pays, typologie) et des pistes.",
                "sample_period": "Référentiel statique enrichi",
            },
        ],
        "technologies": [
            {"name": "Python 3.12", "role": "ETL/ELT, Machine Learning et Backend FastAPI"},
            {"name": "DuckDB", "role": "Data Warehouse local en étoile & requêtes analytiques OLAP"},
            {"name": "dbt (dbt-duckdb)", "role": "Modélisation staging, intermediate et marts analytiques"},
            {"name": "Apache Airflow", "role": "Orchestration automatisée des DAGs et validation des 27 KPI"},
            {"name": "Scikit-learn", "role": "Isolation Forest (anomalies) & Ridge Regression (prévision trafic)"},
            {"name": "Power BI", "role": "Rapports décisionnels interactifs (.pbix) et incorporation sécurisée"},
            {"name": "React + FastAPI + JWT", "role": "Interface web sécurisée par rôles avec Assistant IA contrôlé"},
        ],
        "architecture_layers": [
            {"step": "1. Ingestion & Normalisation", "detail": "Extraction OPDI v0.0.2 + OurAirports, harmonisation Arrow/DuckDB."},
            {"step": "2. Nettoyage & Qualité", "detail": "Règles RG-01 à RG-05, filtrage des fragments courts et outliers > 24h."},
            {"step": "3. Data Warehouse & dbt", "detail": "Modèle en étoile (fact_flights + 4 dimensions) et marts dbt validés."},
            {"step": "4. KPI & Machine Learning", "detail": "27 KPI aéronautiques SQL, détection d'anomalies (5 %) et prévision Ridge."},
            {"step": "5. Plateforme Web Sécurisée & Assistant IA", "detail": "Authentification JWT/RBAC, Power BI, exploration ML et assistant IA en lecture seule."},
        ],
    }


# ---------------------------------------------------------------------------
# Authentication & Bootstrap endpoints
# ---------------------------------------------------------------------------

@app.get("/api/auth/bootstrap-status")
def api_bootstrap_status() -> dict[str, Any]:
    return get_bootstrap_status()


@app.post("/api/auth/bootstrap-admin")
def api_bootstrap_admin(req: BootstrapAdminRequest) -> dict[str, Any]:
    return bootstrap_first_admin(
        username=req.username,
        email=req.email,
        full_name=req.full_name,
        password=req.password,
    )


@app.post("/api/auth/login")
def api_login(req: LoginRequest) -> dict[str, Any]:
    return authenticate_user(identifier=req.identifier, password=req.password)


@app.get("/api/auth/me")
def api_me(user: dict[str, Any] | None = Depends(get_optional_user)) -> dict[str, Any]:
    return {"authenticated": user is not None, "user": user}


# ---------------------------------------------------------------------------
# Admin-only endpoints (User management & platform supervision + full BI/ML)
# ---------------------------------------------------------------------------

@app.get("/api/admin/users")
def api_admin_list_users(
    _admin: dict[str, Any] = Depends(require_roles(ROLE_ADMIN)),
) -> list[dict[str, Any]]:
    return list_users()


@app.post("/api/admin/users", status_code=status.HTTP_201_CREATED)
def api_admin_create_user(
    req: CreateUserRequest,
    _admin: dict[str, Any] = Depends(require_roles(ROLE_ADMIN)),
) -> dict[str, Any]:
    return create_user(
        username=req.username,
        email=req.email,
        full_name=req.full_name,
        password=req.password,
        role=req.role,
        airport_code=req.airport_code,
        operator_code=req.operator_code,
    )


@app.patch("/api/admin/users/{user_id}")
def api_admin_update_user(
    user_id: int,
    req: UpdateUserRequest,
    admin: dict[str, Any] = Depends(require_roles(ROLE_ADMIN)),
) -> dict[str, Any]:
    return update_user(
        user_id,
        acting_admin_id=admin["id"],
        full_name=req.full_name,
        role=req.role,
        airport_code=req.airport_code,
        operator_code=req.operator_code,
        is_active=req.is_active,
        password=req.password,
    )


@app.get("/api/admin/scopes")
def api_admin_scopes(
    _admin: dict[str, Any] = Depends(require_roles(ROLE_ADMIN)),
) -> dict[str, Any]:
    return get_available_scopes()


@app.get("/api/admin/system-status")
def api_admin_system_status(
    _admin: dict[str, Any] = Depends(require_roles(ROLE_ADMIN)),
) -> dict[str, Any]:
    cfg = get_config()
    return {
        "health": health(),
        "powerbi": get_powerbi_integration_status(),
        "llm": get_llm_status(),
        "users_summary": get_bootstrap_status(),
        "auth_db_exists": cfg.auth_db_path.exists(),
    }


# ---------------------------------------------------------------------------
# BI & Power BI endpoints (public for main Analyse BI page; embed-token stays Admin-only)
# ---------------------------------------------------------------------------

@app.get("/api/bi/vue-generale")
def api_bi_vue_generale(
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
) -> dict[str, Any]:
    return get_bi_vue_generale(start_date=start_date, end_date=end_date)


@app.get("/api/bi/aeroports")
def api_bi_aeroports(
    country: str | None = Query(default=None),
    airport_type: str | None = Query(default=None),
) -> dict[str, Any]:
    return get_bi_aeroports(country=country, airport_type=airport_type)


@app.get("/api/bi/operateurs-avions")
def api_bi_operateurs_avions(
    operator_code: str | None = Query(default=None),
    typecode: str | None = Query(default=None),
    country: str | None = Query(default=None),
) -> dict[str, Any]:
    return get_bi_operateurs_avions(
        operator_code=operator_code,
        typecode=typecode,
        country=country,
    )


@app.get("/api/bi/evenements")
def api_bi_evenements(
    event_type: str | None = Query(default=None),
    country: str | None = Query(default=None),
) -> dict[str, Any]:
    return get_bi_evenements(event_type=event_type, country=country)


@app.get("/api/powerbi/status")
def api_powerbi_status() -> dict[str, Any]:
    return get_powerbi_integration_status()


@app.get("/api/powerbi/embed-token")
def api_powerbi_embed_token(
    _admin: dict[str, Any] = Depends(require_roles(ROLE_ADMIN)),
) -> dict[str, Any]:
    try:
        return fetch_powerbi_embed_token()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Erreur Power BI API: {exc}") from exc


# ---------------------------------------------------------------------------
# Anticipation des perturbations & Machine Learning endpoints
# ---------------------------------------------------------------------------

@app.get("/api/ml/perturbations")
def api_ml_perturbations() -> dict[str, Any]:
    return get_perturbations_summary()


@app.get("/api/ml/anomalies")
def api_ml_anomalies(
    search: str | None = Query(default=None),
    airport: str | None = Query(default=None),
    operator: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    return get_anomalies_overview(
        search=search,
        airport=airport,
        operator=operator,
        limit=limit,
        offset=offset,
    )


@app.get("/api/ml/forecast")
def api_ml_forecast() -> dict[str, Any]:
    return get_traffic_forecast_overview()


# ---------------------------------------------------------------------------
# Dedicated Role Spaces (Strict entity isolation)
# ---------------------------------------------------------------------------

@app.get("/api/space/airport")
def api_space_airport(
    airport_code: str | None = Query(default=None),
    user: dict[str, Any] = Depends(require_roles(ROLE_AIRPORT, ROLE_ADMIN)),
) -> dict[str, Any]:
    if user["role"] == ROLE_AIRPORT:
        assigned = (user.get("airport_code") or "").upper()
        if airport_code and airport_code.strip().upper() != assigned:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Accès interdit : vous ne pouvez consulter que l'aéroport '{assigned}'.",
            )
        return get_airport_space_data(assigned)
    target = (airport_code or "EGLL").strip().upper()
    return get_airport_space_data(target)


@app.get("/api/space/airline")
def api_space_airline(
    operator_code: str | None = Query(default=None),
    user: dict[str, Any] = Depends(require_roles(ROLE_AIRLINE, ROLE_ADMIN)),
) -> dict[str, Any]:
    if user["role"] == ROLE_AIRLINE:
        assigned = (user.get("operator_code") or "").upper()
        if operator_code and operator_code.strip().upper() != assigned:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Accès interdit : vous ne pouvez consulter que l'opérateur '{assigned}'.",
            )
        return get_airline_space_data(assigned)
    target = (operator_code or "RYR").strip().upper()
    return get_airline_space_data(target)


# ---------------------------------------------------------------------------
# AI Assistant endpoints (public visitor access + role-scoped when Airport/Airline user logs in)
# ---------------------------------------------------------------------------

def _assistant_owner(user: dict[str, Any] | None) -> str:
    return user["username"] if user else "public_visitor"


@app.get("/api/assistant/status")
def api_assistant_status(
    user: dict[str, Any] | None = Depends(get_optional_user),
) -> dict[str, Any]:
    suggestions = SUGGESTED_QUESTIONS
    role = user["role"] if user else "visiteur"
    if user and role == ROLE_AIRPORT:
        ap = user.get("airport_code")
        suggestions = [
            f"Quels sont les indicateurs et mouvements de l'aéroport {ap} ?",
            f"Quels vols présentent des anomalies sur l'aéroport {ap} ?",
            f"Quels sont les événements observés sur {ap} ?",
            "Quels sont les retards des vols ?",
        ]
    elif user and role == ROLE_AIRLINE:
        op = user.get("operator_code")
        suggestions = [
            f"Quels sont les indicateurs et routes de la compagnie {op} ?",
            f"Quels vols présentent des anomalies pour {op} ?",
            f"Quelle est la flotte utilisée par {op} ?",
            "Quels sont les retards des vols ?",
        ]
    return {
        "llm": get_llm_status(),
        "suggestions": suggestions,
        "scope_role": role,
    }


@app.get("/api/assistant/conversations")
def api_list_conversations(
    user: dict[str, Any] | None = Depends(get_optional_user),
) -> list[dict[str, Any]]:
    return list_conversations(owner_username=_assistant_owner(user))


@app.post("/api/assistant/conversations")
def api_create_conversation(
    req: NewConversationRequest,
    user: dict[str, Any] | None = Depends(get_optional_user),
) -> dict[str, Any]:
    return create_conversation(title=req.title, owner_username=_assistant_owner(user))


@app.get("/api/assistant/conversations/{conversation_id}")
def api_get_conversation(
    conversation_id: str,
    user: dict[str, Any] | None = Depends(get_optional_user),
) -> dict[str, Any]:
    try:
        conv = get_conversation(conversation_id, owner_username=_assistant_owner(user))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation introuvable")
    return conv


@app.delete("/api/assistant/conversations/{conversation_id}")
def api_delete_conversation(
    conversation_id: str,
    user: dict[str, Any] | None = Depends(get_optional_user),
) -> dict[str, Any]:
    try:
        deleted = delete_conversation(conversation_id, owner_username=_assistant_owner(user))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation introuvable")
    return {"deleted": True}


@app.post("/api/assistant/chat")
def api_assistant_chat(
    req: ChatRequest,
    user: dict[str, Any] | None = Depends(get_optional_user),
) -> dict[str, Any]:
    try:
        return ask_assistant(
            question=req.question,
            conversation_id=req.conversation_id,
            owner_username=_assistant_owner(user),
            user_scope=user,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# Serve built frontend SPA when available
_cfg = get_config()
if _cfg.frontend_dist_dir.exists() and (_cfg.frontend_dist_dir / "index.html").exists():
    assets_dir = _cfg.frontend_dist_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        candidate = _cfg.frontend_dist_dir / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(_cfg.frontend_dist_dir / "index.html"))
