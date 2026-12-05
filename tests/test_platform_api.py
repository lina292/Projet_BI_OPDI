"""Tests d'intégration complets de la plateforme web OPDI / AirAnalytics."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture
def env_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("AUTH_DB_PATH", str(tmp_path / "platform_test_auth.db"))
    monkeypatch.setenv("JWT_SECRET", "platform-test-jwt-secret-32chars-min!!")
    return TestClient(app)


def _bootstrap_and_login_all(client: TestClient) -> dict[str, dict[str, str]]:
    adm = client.post(
        "/api/auth/bootstrap-admin",
        json={
            "username": "test_admin",
            "email": "admin@test.local",
            "full_name": "Admin Test",
            "password": "AdminPassword!2026",
        },
    )
    assert adm.status_code == 200
    adm_hdr = {"Authorization": f"Bearer {adm.json()['access_token']}"}

    for payload in [
        {
            "username": "test_visitor",
            "email": "visitor@test.local",
            "full_name": "Visitor Test",
            "password": "VisitorPassword!2026",
            "role": "visiteur",
        },
        {
            "username": "test_egll",
            "email": "egll@test.local",
            "full_name": "Airport EGLL",
            "password": "EgllPassword!2026",
            "role": "responsable_aeroport",
            "airport_code": "EGLL",
        },
        {
            "username": "test_ryr",
            "email": "ryr@test.local",
            "full_name": "Airline RYR",
            "password": "RyrPassword!2026",
            "role": "responsable_compagnie",
            "operator_code": "RYR",
        },
    ]:
        res = client.post("/api/admin/users", json=payload, headers=adm_hdr)
        assert res.status_code == 201, res.text

    def _hdr(username: str, password: str) -> dict[str, str]:
        tok = client.post(
            "/api/auth/login", json={"identifier": username, "password": password}
        ).json()["access_token"]
        return {"Authorization": f"Bearer {tok}"}

    return {
        "admin": adm_hdr,
        "visiteur": _hdr("test_visitor", "VisitorPassword!2026"),
        "airport": _hdr("test_egll", "EgllPassword!2026"),
        "airline": _hdr("test_ryr", "RyrPassword!2026"),
    }


def test_public_5_pages_and_protected_guards(env_client: TestClient) -> None:
    health = env_client.get("/api/health")
    assert health.status_code == 200
    h = health.json()
    assert h["status"] == "ok"
    assert h["duckdb_exists"] is True
    assert h["pbix_exists"] is True

    # 1. Accueil
    overview = env_client.get("/api/overview")
    assert overview.status_code == 200
    ov = overview.json()
    assert ov["total_flights"] == 1639154
    assert len(ov["daily_traffic"]) == 30

    # 2. Analyse BI (publicly accessible without login)
    assert env_client.get("/api/bi/vue-generale").status_code == 200
    assert env_client.get("/api/powerbi/status").status_code == 200

    # 3. Anticipation des perturbations (publicly accessible without login)
    pert = env_client.get("/api/ml/perturbations")
    assert pert.status_code == 200
    ind = pert.json()["indicators"]
    assert ind["short_fragments"] == 44491
    assert ind["long_outliers_24h"] == 751
    assert ind["taxi_out_over_30_min"] == 181
    assert ind["taxi_in_over_20_min"] == 188
    assert env_client.get("/api/ml/anomalies?limit=5").status_code == 200
    assert env_client.get("/api/ml/forecast").status_code == 200

    # 4. Assistant IA (publicly accessible without login)
    assert env_client.get("/api/assistant/status").status_code == 200

    # 5. À propos
    assert env_client.get("/api/about").status_code == 200

    # Protected routes stay strictly 401 when unauthenticated
    assert env_client.get("/api/space/airport").status_code == 401
    assert env_client.get("/api/space/airline").status_code == 401
    assert env_client.get("/api/admin/users").status_code == 401
    assert env_client.get("/api/powerbi/embed-token").status_code == 401


def test_bi_5_pages_and_ml_data_fidelity(env_client: TestClient) -> None:
    vg = env_client.get("/api/bi/vue-generale?start_date=2026-09-01&end_date=2026-09-10")
    assert vg.status_code == 200
    assert len(vg.json()["daily_traffic"]) == 10
    assert "airport_name" in vg.json()["top_airports_departures"][0]

    ap = env_client.get("/api/bi/aeroports?airport_type=large_airport")
    assert ap.status_code == 200
    assert ap.json()["cards"]["total_airports"] > 0
    assert "pct_total" in ap.json()["airports_table"][0]

    ops = env_client.get("/api/bi/operateurs-avions")
    assert ops.status_code == 200
    assert "countries" in ops.json()["filters"]
    assert len(ops.json()["top_operators"]) > 0
    assert len(ops.json()["top_aircraft_types"]) > 0

    ev = env_client.get("/api/bi/evenements")
    assert ev.status_code == 200
    assert ev.json()["cards"]["total_events"] > 0
    assert len(ev.json()["flights_events_table"]) > 0

    pbi = env_client.get("/api/powerbi/status")
    assert pbi.status_code == 200
    pages = pbi.json()["pbix"]["pages"]
    assert len(pages) == 5
    assert pbi.json()["pbix"]["pbix_filename"] == "projet_powerbi (1) (1).pbix"
    assert all(p["status"] == "complete" for p in pages)
    ml_page = pages[4]
    assert ml_page["label"] == "Prévisions et anomalies"
    assert {"type": "lineChart", "title": "Trafic quotidien et moyenne mobile sur 7 jours"} in ml_page["data_visuals"]
    assert {"type": "clusteredColumnChart", "title": "Nb Anomalies"} in ml_page["data_visuals"]
    assert {"type": "tableEx", "title": "Détail des vols atypiques (Isolation Forest)"} in ml_page["data_visuals"]

    anom = env_client.get("/api/ml/anomalies?limit=10")
    assert anom.status_code == 200
    assert anom.json()["stats"]["anomalies_detected"] == 3846
    assert len(anom.json()["flights"]["items"]) == 10

    fc = env_client.get("/api/ml/forecast")
    assert fc.status_code == 200
    assert len(fc.json()["series"]) == 30


def test_assistant_entity_recognition_and_ml_explanations(env_client: TestClient) -> None:
    conv = env_client.post("/api/assistant/conversations", json={"title": "Test Entités"}).json()
    cid = conv["id"]
    try:
        r_ap = env_client.post(
            "/api/assistant/chat",
            json={"question": "Analyse les performances de l'aéroport EGLL", "conversation_id": cid},
        )
        assert r_ap.status_code == 200
        assert "EGLL" in r_ap.json()["assistant_message"]["content"]
        assert "London Heathrow Airport" in r_ap.json()["assistant_message"]["content"]

        r_op = env_client.post(
            "/api/assistant/chat",
            json={"question": "Analyse la compagnie RYR et ses anomalies", "conversation_id": cid},
        )
        assert r_op.status_code == 200
        assert "RYR" in r_op.json()["assistant_message"]["content"]

        r_ml = env_client.post(
            "/api/assistant/chat",
            json={"question": "Explique les résultats du Machine Learning et les perturbations", "conversation_id": cid},
        )
        assert r_ml.status_code == 200
        txt = r_ml.json()["assistant_message"]["content"]
        assert "44 491" in txt and "751" in txt

        r_delay = env_client.post(
            "/api/assistant/chat",
            json={"question": "Quels sont les retards horaires ?", "conversation_id": cid},
        )
        assert "ne contiennent ni horaires prévisionnels" in r_delay.json()["assistant_message"]["content"]
    finally:
        env_client.delete(f"/api/assistant/conversations/{cid}")


def test_role_isolation_preserved(env_client: TestClient) -> None:
    hdrs = _bootstrap_and_login_all(env_client)

    assert env_client.get("/api/space/airport", headers=hdrs["visiteur"]).status_code == 403
    assert env_client.get("/api/admin/users", headers=hdrs["visiteur"]).status_code == 403

    ap_ok = env_client.get("/api/space/airport", headers=hdrs["airport"])
    assert ap_ok.status_code == 200
    assert ap_ok.json()["airport"]["airport_code"] == "EGLL"
    assert env_client.get("/api/space/airport?airport_code=LFPG", headers=hdrs["airport"]).status_code == 403
    assert env_client.get("/api/space/airline", headers=hdrs["airport"]).status_code == 403
    assert env_client.get("/api/admin/users", headers=hdrs["airport"]).status_code == 403

    al_ok = env_client.get("/api/space/airline", headers=hdrs["airline"])
    assert al_ok.status_code == 200
    assert al_ok.json()["operator_code"] == "RYR"
    assert env_client.get("/api/space/airline?operator_code=DLH", headers=hdrs["airline"]).status_code == 403
    assert env_client.get("/api/space/airport", headers=hdrs["airline"]).status_code == 403

    # Scoped assistant keeps airport manager isolated to EGLL even if asking about LFPG
    ap_chat = env_client.post(
        "/api/assistant/chat",
        json={"question": "Analyse l'aéroport LFPG"},
        headers=hdrs["airport"],
    )
    assert ap_chat.status_code == 200
    assert "EGLL" in ap_chat.json()["assistant_message"]["content"]
    assert "LFPG" not in ap_chat.json()["assistant_message"]["content"]
    env_client.delete(f"/api/assistant/conversations/{ap_chat.json()['conversation_id']}", headers=hdrs["airport"])
