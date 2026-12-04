"""Capture-Protokoll: Session, PCM-Chunks, Finish/Abort."""

from __future__ import annotations

from conftest import make_pcm_chunk


def _create(client, source: str = "split", live: bool = False) -> dict:
    response = client.post(
        "/api/capture/sessions",
        json={"title": "Live-Test", "source": source, "live": live, "language": "de"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _post_chunk(client, session_id: str, track: str, seq: int, chunk: bytes):
    return client.post(
        f"/api/capture/sessions/{session_id}/chunks",
        params={"track": track, "seq": seq},
        content=chunk,
        headers={"Content-Type": "application/octet-stream"},
    )


def test_capture_split_flow(client, wait_for) -> None:
    created = _create(client)
    session_id = created["session_id"]
    tracks = {track["role"]: track["id"] for track in created["tracks"]}
    assert set(tracks) == {"microphone", "system"}
    assert created["sample_rate"] == 16_000

    chunk = make_pcm_chunk(2.0)
    first = _post_chunk(client, session_id, tracks["microphone"], 0, chunk)
    assert first.status_code == 200, first.text
    assert first.json()["duration_ms"] == 2000

    # Doppelte Sequenznummer -> 409 (Stream-Integrität)
    duplicate = _post_chunk(client, session_id, tracks["microphone"], 0, chunk)
    assert duplicate.status_code == 409

    second = _post_chunk(client, session_id, tracks["microphone"], 1, chunk)
    assert second.status_code == 200
    assert second.json()["duration_ms"] == 4000

    system_chunk = _post_chunk(client, session_id, tracks["system"], 0, make_pcm_chunk(3.0))
    assert system_chunk.status_code == 200

    odd = _post_chunk(client, session_id, tracks["microphone"], 2, b"\x00\x01\x02")
    assert odd.status_code == 400

    unknown_track = _post_chunk(client, session_id, "f" * 32, 0, chunk)
    assert unknown_track.status_code == 404

    finish = client.post(f"/api/capture/sessions/{session_id}/finish")
    assert finish.status_code == 202, finish.text

    final = wait_for(client, session_id)
    assert final["session"]["status"] == "completed", final["session"].get("error")
    assert final["session"]["duration_ms"] >= 7000
    labels = {segment["speaker_label"] for segment in final["segments"]}
    assert "Ich" in labels


def test_capture_mic_only(client, wait_for) -> None:
    created = _create(client, source="mic")
    session_id = created["session_id"]
    track = created["tracks"][0]["id"]
    assert _post_chunk(client, session_id, track, 0, make_pcm_chunk(5.0)).status_code == 200
    client.post(f"/api/capture/sessions/{session_id}/finish")
    final = wait_for(client, session_id)
    assert final["session"]["status"] == "completed"
    assert all(segment["speaker_label"] == "Ich" for segment in final["segments"])


def test_capture_abort_removes_session(client) -> None:
    created = _create(client)
    session_id = created["session_id"]
    assert client.post(f"/api/capture/sessions/{session_id}/abort").status_code == 204
    assert client.get(f"/api/sessions/{session_id}").status_code == 404


def test_finish_without_audio_is_rejected(client) -> None:
    created = _create(client, source="mic")
    response = client.post(f"/api/capture/sessions/{created['session_id']}/finish")
    assert response.status_code == 400
    # Session wurde aufgeräumt
    assert client.get(f"/api/sessions/{created['session_id']}").status_code == 404


def test_chunks_require_capturing_state(client) -> None:
    created = _create(client, source="mic")
    session_id = created["session_id"]
    track = created["tracks"][0]["id"]
    assert _post_chunk(client, session_id, track, 0, make_pcm_chunk(1.0)).status_code == 200
    client.post(f"/api/capture/sessions/{session_id}/finish")
    late = _post_chunk(client, session_id, track, 1, make_pcm_chunk(1.0))
    assert late.status_code == 409


def test_index_shows_running_captures_and_no_capture_page(client) -> None:
    """Der Reiter „Aufnehmen“ ist weg; laufende Aufnahmen stehen auf der Übersicht."""
    page = client.get("/")
    assert page.status_code == 200
    assert "Laufende Aufnahmen" in page.text
    assert 'id="active-sessions"' in page.text
    assert 'href="/capture"' not in page.text
    assert client.get("/capture").status_code == 404

    # Laufende Session erscheint in der Liste der API (Grundlage der Anzeige).
    created = _create(client, source="split")
    listed = client.get("/api/sessions").json()["sessions"]
    running = [item for item in listed if item["status"] == "capturing"]
    assert any(item["id"] == created["session_id"] for item in running)
