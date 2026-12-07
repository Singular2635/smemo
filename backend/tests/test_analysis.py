"""LLM-Auswertung, Prompt-Templates und Ollama-Diagnose (mit Mock-LLM)."""

from __future__ import annotations

import time


def _upload_and_wait(client, wav_bytes, wait_for) -> str:
    response = client.post(
        "/api/sessions",
        files={"file": ("analyse.wav", wav_bytes(10.0), "audio/wav")},
        data={"title": "Analyse-Test"},
    )
    assert response.status_code == 201, response.text
    session_id = response.json()["session"]["id"]
    wait_for(client, session_id)
    return session_id


def _wait_analysis(client, analysis_id: str, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        response = client.get(f"/api/analyses/{analysis_id}")
        assert response.status_code == 200, response.text
        last = response.json()
        if last["status"] in {"completed", "failed"}:
            return last
        time.sleep(0.1)
    raise AssertionError(f"Auswertung wurde nicht fertig: {last}")


def test_builtin_prompts_available(client) -> None:
    response = client.get("/api/prompts")
    assert response.status_code == 200
    keys = {prompt["key"] for prompt in response.json()["prompts"]}
    assert {"summary", "action_items", "decisions", "protocol", "risks"}.issubset(keys)


def test_analysis_runs_and_stores_content(client, wav_bytes, wait_for) -> None:
    session_id = _upload_and_wait(client, wav_bytes, wait_for)
    created = client.post(
        f"/api/sessions/{session_id}/analyses",
        json={"template_key": "summary", "model": "mock-large", "provider": "mock"},
    )
    assert created.status_code == 202, created.text
    analysis = created.json()
    assert analysis["status"] == "running"
    assert analysis["provider"] == "mock"
    assert analysis["model"] == "mock-large"

    finished = _wait_analysis(client, analysis["id"])
    assert finished["status"] == "completed", finished.get("error")
    assert "Mock-Analyse" in finished["content"]

    listing = client.get(f"/api/sessions/{session_id}/analyses")
    assert listing.status_code == 200
    assert len(listing.json()["analyses"]) == 1


def test_analysis_rejects_unknown_provider(client, wav_bytes, wait_for) -> None:
    session_id = _upload_and_wait(client, wav_bytes, wait_for)
    response = client.post(
        f"/api/sessions/{session_id}/analyses",
        json={"template_key": "summary", "provider": "gibtsnicht"},
    )
    assert response.status_code == 400


def test_llm_providers_endpoint(client) -> None:
    response = client.get("/api/llm/providers")
    assert response.status_code == 200
    payload = response.json()
    assert payload["default_provider"] == "mock"
    provider = payload["providers"][0]
    assert provider["name"] == "mock"
    assert provider["type"] == "mock"
    assert provider["available"] is True
    assert provider["models"]

    models = client.get("/api/llm/models", params={"provider": "mock"})
    assert models.status_code == 200
    assert models.json()["provider"] == "mock"


def test_analysis_unknown_template_is_rejected(client, wav_bytes, wait_for) -> None:
    session_id = _upload_and_wait(client, wav_bytes, wait_for)
    response = client.post(
        f"/api/sessions/{session_id}/analyses", json={"template_key": "does-not-exist"}
    )
    assert response.status_code == 400


def test_custom_prompt_lifecycle(client) -> None:
    body = "Fasse kurz zusammen.\n\n{{transcript}}"
    created = client.post(
        "/api/prompts",
        json={
            "key": "team_sync",
            "title": "Team Sync",
            "description": "Test",
            "body": body,
            "categories": "Kernaussagen\nAufgaben",
            "model": "qwen2.5:14b",
        },
    )
    assert created.status_code == 201, created.text

    listing = client.get("/api/prompts").json()["prompts"]
    entry = next(prompt for prompt in listing if prompt["key"] == "team_sync")
    assert entry["source"] == "custom"
    assert entry["categories"] == ["Kernaussagen", "Aufgaben"]
    assert entry["model"] == "qwen2.5:14b"

    removed = client.delete("/api/prompts/team_sync")
    assert removed.status_code == 204
    listing = client.get("/api/prompts").json()["prompts"]
    assert all(prompt["key"] != "team_sync" for prompt in listing)

    # Builtin-Templates sind schreibgeschützt
    assert client.delete("/api/prompts/summary").status_code == 400

    # Prompt ohne Platzhalter wird abgelehnt
    invalid = client.post(
        "/api/prompts", json={"key": "bad", "title": "Bad", "body": "ohne Platzhalter"}
    )
    assert invalid.status_code == 400

    # Unbekannter Provider wird abgelehnt
    unknown = client.post(
        "/api/prompts",
        json={"key": "bad2", "title": "Bad", "body": "{{transcript}}", "provider": "gibtsnicht"},
    )
    assert unknown.status_code == 400


def test_ollama_status_endpoint(client) -> None:
    response = client.get("/api/ollama/models")
    assert response.status_code == 200
    payload = response.json()
    assert payload["backend"] == "mock"
    assert payload["available"] is True


def test_system_info(client) -> None:
    response = client.get("/api/system/info")
    assert response.status_code == 200
    payload = response.json()
    assert payload["engines"]["stt"]["name"] == "mock"
    assert payload["llm"]["backend"] == "mock"
    assert payload["formats"]
