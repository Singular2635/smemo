"""Zugangs-Token (Gate): ohne Token kein Login, ohne Login keine Daten."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

TOKEN = "ZugangsToken-123456"
ADMIN_PASSWORD = "AdminPasswort123"


@pytest.fixture()
def gate_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SMEMO_ADMIN_INITIAL_PASSWORD", ADMIN_PASSWORD)
    app = create_app(
        Settings(
            data_dir=tmp_path / "data",
            models_dir=tmp_path / "models",
            stt_engine="mock",
            diarization_engine="mock",
            llm_backend="mock",
            api_token=TOKEN,
            multi_user=True,
        )
    )
    with TestClient(app) as client:
        yield client


def test_ui_requires_gate_token(gate_client: TestClient) -> None:
    for path, target in (("/", "/"), ("/login", "/login"), ("/users", "/users")):
        response = gate_client.get(path, follow_redirects=False)
        assert response.status_code == 303, path
        assert response.headers["location"] == f"/gate?next={target}"
    page = gate_client.get("/gate")
    assert page.status_code == 200
    assert 'id="gate-form"' in page.text
    assert "/static/page-gate.js" in page.text


def test_wrong_gate_token_is_rejected(gate_client: TestClient) -> None:
    response = gate_client.post("/api/auth/gate", json={"token": "falsch"})
    assert response.status_code == 401
    assert gate_client.get("/login", follow_redirects=False).status_code == 303


def test_login_without_gate_is_forbidden(gate_client: TestClient) -> None:
    response = gate_client.post(
        "/api/auth/login", json={"username": "admin", "password": ADMIN_PASSWORD}
    )
    assert response.status_code == 403
    assert "Zugangs-Token" in response.text


def test_gate_then_login_then_data(gate_client: TestClient) -> None:
    accepted = gate_client.post("/api/auth/gate", json={"token": TOKEN})
    assert accepted.status_code == 200
    assert accepted.json()["gate_required"] is True

    # Gate-Cookie allein reicht NICHT für Daten -> Login ist Pflicht.
    assert gate_client.get("/api/sessions").status_code == 401
    assert gate_client.get("/login", follow_redirects=False).status_code == 200

    login = gate_client.post(
        "/api/auth/login", json={"username": "admin", "password": ADMIN_PASSWORD}
    )
    assert login.status_code == 200, login.text
    assert gate_client.get("/api/sessions").status_code == 200
    assert gate_client.get("/", follow_redirects=False).status_code == 200


def test_gate_status_reports_state(gate_client: TestClient) -> None:
    before = gate_client.get("/api/auth/status").json()
    assert before["gate_required"] is True
    assert before["gate_ok"] is False
    gate_client.post("/api/auth/gate", json={"token": TOKEN})
    after = gate_client.get("/api/auth/status").json()
    assert after["gate_ok"] is True


def test_header_token_covers_gate_and_break_glass(gate_client: TestClient) -> None:
    """CLI/Aufnahme-Client: ``X-API-Token`` erfüllt das Gate und bleibt Break-Glass."""
    headers = {"X-API-Token": TOKEN}
    assert gate_client.get("/login", headers=headers, follow_redirects=False).status_code == 200
    assert gate_client.get("/api/sessions", headers=headers).status_code == 200


def test_gate_is_inactive_without_configured_token(client) -> None:
    """Ohne ``SMEMO_API_TOKEN`` bleibt der Zugang wie bisher offen (kein Gate)."""
    assert client.get("/", follow_redirects=False).status_code == 200
    assert client.get("/api/auth/status").json()["gate_required"] is False
