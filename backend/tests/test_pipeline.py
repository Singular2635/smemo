"""End-to-End-Pipeline: Upload -> STT -> Diarization -> Segmente -> Export."""

from __future__ import annotations


def _upload(client, wav_bytes, seconds: float = 14.0, title: str = "Test-Meeting") -> dict:
    response = client.post(
        "/api/sessions",
        files={"file": ("meeting.wav", wav_bytes(seconds), "audio/wav")},
        data={"title": title, "language": "de"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_upload_pipeline_completes(client, wav_bytes, wait_for) -> None:
    created = _upload(client, wav_bytes)
    session_id = created["session"]["id"]
    final = wait_for(client, session_id)
    session = final["session"]

    assert session["status"] == "completed", session.get("error")
    assert session["duration_ms"] > 10_000
    assert session["diarization_used"] == 1
    assert len(final["segments"]) >= 3
    labels = {segment["speaker_label"] for segment in final["segments"]}
    assert "Sprecher 1" in labels
    assert "Sprecher 2" in labels
    assert final["clusters"], "Cluster sollten für erkannte Sprecher entstehen"


def test_audio_and_export_endpoints(client, wav_bytes, wait_for) -> None:
    created = _upload(client, wav_bytes, seconds=8.0, title="Export-Test")
    session_id = created["session"]["id"]
    wait_for(client, session_id)

    audio = client.get(f"/api/sessions/{session_id}/audio")
    assert audio.status_code == 200
    assert audio.headers["content-type"].startswith("audio/wav")
    assert audio.content[:4] == b"RIFF"

    markdown = client.get(f"/api/sessions/{session_id}/export?format=markdown")
    assert markdown.status_code == 200
    assert "## Transkript" in markdown.text
    assert "Export-Test" in markdown.text

    srt = client.get(f"/api/sessions/{session_id}/export?format=srt")
    assert srt.status_code == 200
    assert "-->" in srt.text

    as_json = client.get(f"/api/sessions/{session_id}/export?format=json")
    payload = as_json.json()
    assert payload["session"]["id"] == session_id
    assert payload["segments"]

    text = client.get(f"/api/sessions/{session_id}/export?format=text")
    assert text.status_code == 200

    invalid = client.get(f"/api/sessions/{session_id}/export?format=docx")
    assert invalid.status_code == 400


def test_speaker_rename_updates_segments(client, wav_bytes, wait_for) -> None:
    created = _upload(client, wav_bytes)
    session_id = created["session"]["id"]
    final = wait_for(client, session_id)
    cluster = final["clusters"][0]

    response = client.patch(
        f"/api/sessions/{session_id}/speakers/{cluster['id']}", json={"label": "Alex"}
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    labels = {segment["speaker_label"] for segment in updated["segments"]}
    assert "Alex" in labels


def test_reprocess_and_delete(client, wav_bytes, wait_for) -> None:
    created = _upload(client, wav_bytes, seconds=6.0)
    session_id = created["session"]["id"]
    wait_for(client, session_id)

    reprocess = client.post(f"/api/sessions/{session_id}/reprocess")
    assert reprocess.status_code == 202
    wait_for(client, session_id)

    delete = client.delete(f"/api/sessions/{session_id}")
    assert delete.status_code == 204
    assert client.get(f"/api/sessions/{session_id}").status_code == 404


def test_unknown_session_returns_404(client) -> None:
    assert client.get("/api/sessions/" + "a" * 32).status_code == 404
    assert client.get("/api/sessions/../../etc").status_code == 404


def test_health_and_pages(client) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    for path in ("/", "/capture", "/settings", "/login"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert "text/html" in response.headers["content-type"]

    # Security-Header werden gesetzt
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
