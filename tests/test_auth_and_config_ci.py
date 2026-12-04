"""Tests d'intégration CI sans dépendance à la base DuckDB volumineuse."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture
def ci_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("AUTH_DB_PATH", str(tmp_path / "ci_auth.db"))
    monkeypatch.setenv("JWT_SECRET", "ci-test-secret-minimum-32-characters-long!!")
    return TestClient(app)


def test_public_health_and_about_in_ci(ci_client: TestClient) -> None:
    h = ci_client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    ab = ci_client.get("/api/about")
    assert ab.status_code == 200
    assert "AirAnalytics" in ab.json()["platform_name"]


def test_auth_bootstrap_jwt_and_rbac_in_ci(ci_client: TestClient) -> None:
    assert ci_client.get("/api/auth/bootstrap-status").json()["needs_bootstrap"] is True
    # Protected endpoints require authentication
    assert ci_client.get("/api/admin/users").status_code == 401
    assert ci_client.get("/api/space/airport").status_code == 401
    assert ci_client.get("/api/space/airline").status_code == 401
    assert ci_client.get("/api/powerbi/embed-token").status_code == 401

    adm = ci_client.post(
        "/api/auth/bootstrap-admin",
        json={
            "username": "ci_admin",
            "email": "ci_admin@test.local",
            "full_name": "CI Admin",
            "password": "CiStrongPassword!2026",
        },
    )
    assert adm.status_code == 200
    adm_hdr = {"Authorization": f"Bearer {adm.json()['access_token']}"}

    # Bootstrap locked after initial admin
    assert (
        ci_client.post(
            "/api/auth/bootstrap-admin",
            json={
                "username": "other",
                "email": "o@test.local",
                "full_name": "Other User",
                "password": "CiStrongPassword!2026",
            },
        ).status_code
        == 403
    )

    # Create visitor & verify RBAC denial on protected admin/role endpoints
    cr = ci_client.post(
        "/api/admin/users",
        json={
            "username": "ci_visitor",
            "email": "vis@test.local",
            "full_name": "CI Visitor",
            "password": "VisPassword!2026",
            "role": "visiteur",
        },
        headers=adm_hdr,
    )
    assert cr.status_code == 201
    vis_tok = ci_client.post(
        "/api/auth/login", json={"identifier": "ci_visitor", "password": "VisPassword!2026"}
    ).json()["access_token"]
    vis_hdr = {"Authorization": f"Bearer {vis_tok}"}

    assert ci_client.get("/api/about", headers=vis_hdr).status_code == 200
    assert ci_client.get("/api/admin/users", headers=vis_hdr).status_code == 403
    assert ci_client.get("/api/space/airport", headers=vis_hdr).status_code == 403
    assert ci_client.get("/api/space/airline", headers=vis_hdr).status_code == 403
    assert ci_client.get("/api/powerbi/embed-token", headers=vis_hdr).status_code == 403


def test_powerbi_and_llm_status_public_and_env(
    ci_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    pbi = ci_client.get("/api/powerbi/status")
    assert pbi.status_code == 200
    assert pbi.json()["mode"] == "local_warehouse_mirror"

    monkeypatch.setenv("POWERBI_EMBED_URL", "https://app.powerbi.com/reportEmbed?reportId=demo")
    pbi2 = ci_client.get("/api/powerbi/status")
    assert pbi2.json()["mode"] == "powerbi_secure_embed_url"

    llm = ci_client.get("/api/assistant/status")
    assert llm.status_code == 200
    assert llm.json()["llm"]["mode"] == "local_analytical"
