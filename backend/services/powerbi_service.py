"""Power BI report inspection and integration service (read-only on .pbix)."""

from __future__ import annotations

import json
import zipfile
from typing import Any
from urllib.parse import urlparse

import httpx

from backend.config import get_config

EXPECTED_PAGE_DETAILS = {
    "d0b64b134077377420fe": {
        "slug": "vue-generale",
        "label": "Vue générale",
        "description": "Indicateurs globaux, évolution quotidienne du trafic, Top 5 opérateurs et Top 10 aéroports (départs).",
        "status": "complete",
    },
    "ce63c627c9a5012bfec5": {
        "slug": "aeroports",
        "label": "Aéroports",
        "description": "Analyse du trafic et des performances aéroportuaires avec filtres Pays et Type d'aéroport, carte et tableau détaillé.",
        "status": "complete",
    },
    "7f203f6f11e30327ab31": {
        "slug": "operateurs-avions",
        "label": "Opérateurs et avions",
        "description": "Comparaison des opérateurs aériens et répartition de la flotte par type d'aéronef.",
        "status": "complete",
    },
    "1d5d4bb1c417dec90647": {
        "slug": "evenements",
        "label": "Événements",
        "description": "Analyse des 5,16M événements aéronautiques (décollages, atterrissages, évolution quotidienne et Top 10 aéroports).",
        "status": "complete",
    },
    "52b714c4bb84b5135c20": {
        "slug": "previsions-anomalies",
        "label": "Prévisions et anomalies",
        "description": "Trafic quotidien et moyenne mobile sur 7 jours, nombre d'anomalies par jour et détail des vols atypiques détectés par Isolation Forest.",
        "status": "complete",
    },
}

SERVICE_PRINCIPAL_ENV_VARS = [
    ("POWERBI_TENANT_ID", "powerbi_tenant_id"),
    ("POWERBI_CLIENT_ID", "powerbi_client_id"),
    ("POWERBI_CLIENT_SECRET", "powerbi_client_secret"),
    ("POWERBI_WORKSPACE_ID", "powerbi_workspace_id"),
    ("POWERBI_REPORT_ID", "powerbi_report_id"),
]


def _is_valid_https_url(url: str) -> bool:
    if not url:
        return False
    parsed = urlparse(url)
    return parsed.scheme == "https" and bool(parsed.netloc)


def inspect_pbix_metadata() -> dict[str, Any]:
    """Read page names, visual counts, and visual titles from the local .pbix without modifying it."""
    cfg = get_config()
    pbix_path = cfg.pbix_path
    if not pbix_path.exists():
        return {
            "pbix_found": False,
            "pbix_filename": pbix_path.name,
            "pbix_path_relative": f"power_bi/{pbix_path.name}",
            "pages": [],
        }

    pages: list[dict[str, Any]] = []
    with zipfile.ZipFile(pbix_path, "r") as zf:
        names = set(zf.namelist())
        if "Report/definition/pages/pages.json" in names:
            pages_meta = json.loads(zf.read("Report/definition/pages/pages.json").decode("utf-8"))
            for order_idx, page_id in enumerate(pages_meta.get("pageOrder", []), start=1):
                page_json_path = f"Report/definition/pages/{page_id}/page.json"
                pj = json.loads(zf.read(page_json_path).decode("utf-8")) if page_json_path in names else {}
                visual_paths = sorted(
                    n
                    for n in names
                    if n.startswith(f"Report/definition/pages/{page_id}/visuals/")
                    and n.endswith("/visual.json")
                )
                visuals: list[dict[str, Any]] = []
                for vp in visual_paths:
                    vj = json.loads(zf.read(vp).decode("utf-8"))
                    vtype = vj.get("visual", {}).get("visualType", "unknown")
                    title_txt = None
                    title_list = vj.get("visual", {}).get("visualContainerObjects", {}).get("title", [])
                    if title_list:
                        try:
                            raw_val = title_list[0]["properties"]["text"]["expr"]["Literal"]["Value"]
                            title_txt = raw_val.strip("'") if isinstance(raw_val, str) else str(raw_val)
                        except (KeyError, IndexError, TypeError):
                            title_txt = None
                    if not title_txt:
                        query_state = vj.get("visual", {}).get("query", {}).get("queryState", {})
                        for role in query_state.values():
                            for projection in role.get("projections", []):
                                measure = projection.get("field", {}).get("Measure", {}).get("Property")
                                if measure:
                                    title_txt = measure
                                    break
                            if title_txt:
                                break
                    if vtype not in {"shape", "pageNavigator", "bookmarkNavigator"}:
                        visuals.append({"type": vtype, "title": title_txt or vtype})

                meta = EXPECTED_PAGE_DETAILS.get(page_id, {})
                is_incomplete = meta.get("status") == "incomplete" or len(visuals) <= 1
                pages.append(
                    {
                        "order": order_idx,
                        "page_id": page_id,
                        "slug": meta.get("slug", page_id),
                        "pbix_display_name": (pj.get("displayName") or "").strip(),
                        "label": meta.get("label", (pj.get("displayName") or page_id).strip()),
                        "description": meta.get("description", ""),
                        "status": "incomplete" if is_incomplete else "complete",
                        "total_visuals": len(visual_paths),
                        "data_visuals": visuals,
                    }
                )

    return {
        "pbix_found": True,
        "pbix_filename": pbix_path.name,
        "pbix_size_mb": round(pbix_path.stat().st_size / (1024 * 1024), 2),
        "pbix_path_relative": f"power_bi/{pbix_path.name}",
        "pages": pages,
    }


def get_powerbi_integration_status() -> dict[str, Any]:
    """
    Determine Power BI embedding mode without exposing credentials or public links.
    Supports:
    - Service Principal Embed Token (POWERBI_TENANT_ID / CLIENT_ID / CLIENT_SECRET / WORKSPACE_ID / REPORT_ID)
    - Secure Authenticated Embed URL (POWERBI_EMBED_URL)
    - Local DuckDB mirror fallback (when Power BI Service is not yet configured)
    """
    cfg = get_config()
    pbix_info = inspect_pbix_metadata()

    missing_sp_vars = [
        env_name
        for env_name, attr_name in SERVICE_PRINCIPAL_ENV_VARS
        if not getattr(cfg, attr_name)
    ]
    has_service_principal = len(missing_sp_vars) == 0
    has_valid_embed_url = _is_valid_https_url(cfg.powerbi_embed_url)
    has_invalid_embed_url = bool(cfg.powerbi_embed_url) and not has_valid_embed_url

    if has_service_principal:
        mode = "powerbi_embedded_api"
        status_message = (
            "Power BI Embedded (Service Principal Azure AD) est configuré. "
            "Un jeton d'incorporation temporaire peut être généré côté serveur."
        )
    elif has_valid_embed_url:
        mode = "powerbi_secure_embed_url"
        status_message = (
            "URL sécurisée Power BI Service configurée. Le rapport peut être affiché "
            "dans l'iframe authentifiée avec ses filtres natifs."
        )
    elif has_invalid_embed_url:
        mode = "local_warehouse_mirror"
        status_message = (
            "POWERBI_EMBED_URL est renseignée mais invalide (une URL HTTPS Power BI valide est requise). "
            "Bascule automatique sur le mode miroir DuckDB."
        )
    else:
        mode = "local_warehouse_mirror"
        status_message = (
            "Power BI Service n'est pas encore configuré dans .env. "
            "Le mode miroir DuckDB reste actif par défaut pour consulter les 5 pages du rapport."
        )

    return {
        "mode": mode,
        "embed_configured": has_service_principal or has_valid_embed_url,
        "service_principal_ready": has_service_principal,
        "embed_url": cfg.powerbi_embed_url if has_valid_embed_url else None,
        "report_id": cfg.powerbi_report_id if cfg.powerbi_report_id else None,
        "missing_service_principal_vars": missing_sp_vars,
        "missing_embed_url": not has_valid_embed_url,
        "status_message": status_message,
        "pbix": pbix_info,
        "security_note": (
            "Ne jamais utiliser « Publier sur le web (public) » pour des données confidentielles. "
            "Privilégiez « Incorporer -> Site web ou portail » (authentification Microsoft Entra ID) "
            "ou un jeton d'incorporation Power BI Embedded généré côté serveur."
        ),
        "setup_steps": [
            "1. Ouvrir power_bi/projet_powerbi (1) (1).pbix dans Power BI Desktop et le publier vers votre espace de travail Power BI Service.",
            "2. Option A (rapide) : dans Power BI Service, cliquer sur Fichier -> Incorporer le rapport -> Site web ou portail, puis copier l'URL dans POWERBI_EMBED_URL (.env).",
            "3. Option B (Power BI Embedded API) : créer un Service Principal Microsoft Entra ID autorisé sur le workspace Power BI et renseigner POWERBI_TENANT_ID, POWERBI_CLIENT_ID, POWERBI_CLIENT_SECRET, POWERBI_WORKSPACE_ID et POWERBI_REPORT_ID dans .env.",
            "4. Redémarrer le backend FastAPI : l'affichage Power BI interactif s'activera automatiquement tout en conservant le mode miroir DuckDB en secours.",
        ],
    }


def fetch_powerbi_embed_token() -> dict[str, Any]:
    """Generate a short-lived Power BI embed token server-side when Azure AD Service Principal is configured."""
    cfg = get_config()
    missing = [
        env_name
        for env_name, attr_name in SERVICE_PRINCIPAL_ENV_VARS
        if not getattr(cfg, attr_name)
    ]
    if missing:
        return {
            "configured": False,
            "error_code": "POWERBI_NOT_CONFIGURED",
            "missing_vars": missing,
            "detail": (
                "Power BI Embedded n'est pas configuré. Variables manquantes dans .env : "
                + ", ".join(missing)
            ),
        }

    token_url = f"https://login.microsoftonline.com/{cfg.powerbi_tenant_id}/oauth2/v2.0/token"
    try:
        with httpx.Client(timeout=15.0) as client:
            auth_resp = client.post(
                token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": cfg.powerbi_client_id,
                    "client_secret": cfg.powerbi_client_secret,
                    "scope": "https://analysis.windows.net/powerbi/api/.default",
                },
            )
            if auth_resp.status_code >= 400:
                return {
                    "configured": True,
                    "success": False,
                    "error_code": "AAD_AUTH_FAILED",
                    "detail": (
                        f"Échec d'authentification Microsoft Entra ID (HTTP {auth_resp.status_code}). "
                        "Vérifiez POWERBI_TENANT_ID, POWERBI_CLIENT_ID et POWERBI_CLIENT_SECRET."
                    ),
                }
            aad_token = auth_resp.json()["access_token"]

            headers = {"Authorization": f"Bearer {aad_token}"}
            rep_url = (
                f"https://api.powerbi.com/v1.0/myorg/groups/{cfg.powerbi_workspace_id}"
                f"/reports/{cfg.powerbi_report_id}"
            )
            rep_resp = client.get(rep_url, headers=headers)
            if rep_resp.status_code >= 400:
                return {
                    "configured": True,
                    "success": False,
                    "error_code": "POWERBI_REPORT_UNREACHABLE",
                    "detail": (
                        f"Impossible de récupérer le rapport Power BI (HTTP {rep_resp.status_code}). "
                        "Vérifiez POWERBI_WORKSPACE_ID, POWERBI_REPORT_ID et les droits du Service Principal sur le workspace."
                    ),
                }
            rep_data = rep_resp.json()

            gen_url = f"{rep_url}/GenerateToken"
            gen_resp = client.post(gen_url, headers=headers, json={"accessLevel": "View"})
            if gen_resp.status_code >= 400:
                return {
                    "configured": True,
                    "success": False,
                    "error_code": "POWERBI_TOKEN_FAILED",
                    "detail": (
                        f"Échec de génération du jeton Power BI Embedded (HTTP {gen_resp.status_code})."
                    ),
                }
            embed_data = gen_resp.json()
    except httpx.TimeoutException:
        return {
            "configured": True,
            "success": False,
            "error_code": "POWERBI_TIMEOUT",
            "detail": "Délai dépassé lors de la connexion à Microsoft Entra ID / Power BI Service.",
        }
    except httpx.HTTPError as exc:
        return {
            "configured": True,
            "success": False,
            "error_code": "POWERBI_NETWORK_ERROR",
            "detail": f"Erreur réseau lors de la connexion à Power BI Service : {exc}",
        }

    return {
        "configured": True,
        "success": True,
        "embed_url": rep_data.get("embedUrl"),
        "report_id": cfg.powerbi_report_id,
        "embed_token": embed_data.get("token"),
        "expiration": embed_data.get("expiration"),
    }
