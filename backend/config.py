"""Centralized configuration for the OPDI – Aviation Intelligence / AirAnalytics web platform."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _resolve_path(env_val: str | None, default: Path) -> Path:
    if not env_val:
        return default
    p = Path(env_val)
    return p if p.is_absolute() else (PROJECT_ROOT / p)


def _resolve_duckdb_path() -> Path:
    default = PROJECT_ROOT / "data" / "warehouse" / "airline_warehouse.duckdb"
    env_val = os.getenv("DUCKDB_PATH")
    if env_val:
        candidate = _resolve_path(env_val, default)
        if candidate.exists():
            return candidate
    return default


@dataclass(frozen=True)
class PlatformConfig:
    project_root: Path
    duckdb_path: Path
    ml_data_dir: Path
    ml_results_dir: Path
    pbix_path: Path
    frontend_dist_dir: Path
    auth_db_path: Path

    # Power BI optional embed configuration (server-side only for secrets)
    powerbi_embed_url: str
    powerbi_workspace_id: str
    powerbi_report_id: str
    powerbi_tenant_id: str
    powerbi_client_id: str
    powerbi_client_secret: str

    # LLM optional configuration (server-side only for keys)
    llm_provider: str
    openai_api_key: str
    openai_base_url: str
    openai_model: str
    gemini_api_key: str
    gemini_model: str
    ollama_base_url: str
    ollama_model: str

    # Authentication / JWT configuration
    jwt_secret: str
    jwt_algorithm: str
    jwt_expire_minutes: int


def get_config() -> PlatformConfig:
    """Load environment configuration dynamically so .env and env overrides always apply."""
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    return PlatformConfig(
        project_root=PROJECT_ROOT,
        duckdb_path=_resolve_duckdb_path(),
        ml_data_dir=PROJECT_ROOT / "ml" / "data",
        ml_results_dir=PROJECT_ROOT / "ml" / "results",
        pbix_path=_resolve_path(
            os.getenv("POWERBI_PBIX_PATH"),
            PROJECT_ROOT / "power_bi" / "projet_powerbi (1) (1).pbix",
        ),
        frontend_dist_dir=PROJECT_ROOT / "frontend" / "dist",
        auth_db_path=_resolve_path(
            os.getenv("AUTH_DB_PATH"),
            PROJECT_ROOT / "backend" / "auth.db",
        ),
        powerbi_embed_url=os.getenv("POWERBI_EMBED_URL", "").strip(),
        powerbi_workspace_id=os.getenv("POWERBI_WORKSPACE_ID", "").strip(),
        powerbi_report_id=os.getenv("POWERBI_REPORT_ID", "").strip(),
        powerbi_tenant_id=os.getenv("POWERBI_TENANT_ID", "").strip(),
        powerbi_client_id=os.getenv("POWERBI_CLIENT_ID", "").strip(),
        powerbi_client_secret=os.getenv("POWERBI_CLIENT_SECRET", "").strip(),
        llm_provider=os.getenv("LLM_PROVIDER", "auto").strip().lower() or "auto",
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip().rstrip("/"),
        ollama_model=os.getenv("OLLAMA_MODEL", "llama3.1").strip() or "llama3.1",
        jwt_secret=os.getenv("JWT_SECRET", "").strip(),
        jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256").strip() or "HS256",
        jwt_expire_minutes=int(os.getenv("JWT_EXPIRE_MINUTES", "480")),
    )
