"""Sprecher-Vorgabe: speichern, an die Diarization durchreichen, Reprocess."""

from __future__ import annotations

from app.engines.base import EngineStatus
from conftest import make_pcm_chunk


class _RecordingDiarization:
    """Hüllt die Mock-Diarization und protokolliert die übergebene Vorgabe."""

    name = "test-recording"

    def __init__(self, inner) -> None:
        self.inner = inner
        self.calls: list[int | None] = []

    def status(self) -> EngineStatus:
        return self.inner.status()

    def diarize(self, samples, sample_rate, *, num_speakers=None):
        self.calls.append(num_speakers)
        return self.inner.diarize(samples, sample_rate, num_speakers=num_speakers)


def _use_diarization(client) -> _RecordingDiarization:
    wrapper = _RecordingDiarization(client.app.state.context.engines.diarization)
    client.app.state.context.engines.diarization = wrapper
    return wrapper


def _upload(client, wav_bytes, seconds: float, speakers: str | None = None) -> dict:
    data = {"title": "Hint", "language": "de"}
    if speakers is not None:
        data["speakers"] = speakers
    response = client.post(
        "/api/sessions",
        files={"file": ("meeting.wav", wav_bytes(seconds), "audio/wav")},
        data=data,
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_upload_stores_speaker_hint(client, wav_bytes, wait_for) -> None:
    created = _upload(client, wav_bytes, 12.0, speakers="3")
    assert created["session"]["speaker_count"] == 3
    detail = wait_for(client, created["session"]["id"])
    assert detail["session"]["status"] == "completed"
    assert detail["session"]["speaker_count"] == 3


def test_hint_reaches_diarization(client, wav_bytes, wait_for) -> None:
    wrapper = _use_diarization(client)
    created = _upload(client, wav_bytes, 12.0, speakers="3")
    detail = wait_for(client, created["session"]["id"])
    assert detail["session"]["status"] == "completed"
    assert wrapper.calls == [3]


def test_hint_defaults_to_automatic(client, wav_bytes, wait_for) -> None:
    wrapper = _use_diarization(client)
    created = _upload(client, wav_bytes, 12.0)
    detail = wait_for(client, created["session"]["id"])
    assert detail["session"]["status"] == "completed"
    assert detail["session"]["speaker_count"] == 0
    assert wrapper.calls == [None]


def test_hint_is_reduced_for_split_capture(client, wait_for) -> None:
    wrapper = _use_diarization(client)
    response = client.post(
        "/api/capture/sessions",
        json={
            "title": "Split-Hint",
            "source": "split",
            "live": False,
            "language": "de",
            "speakers": 3,
        },
    )
    assert response.status_code == 201, response.text
    created = response.json()
    session_id = created["session_id"]
    assert client.get(f"/api/sessions/{session_id}").json()["session"]["speaker_count"] == 3

    tracks = {track["role"]: track["id"] for track in created["tracks"]}
    chunk = make_pcm_chunk(2.0)
    for seq in range(3):  # 6 s je Spur -> mehrere Segmente
        for role in ("microphone", "system"):
            pushed = client.post(
                f"/api/capture/sessions/{session_id}/chunks",
                params={"track": tracks[role], "seq": seq},
                content=chunk,
                headers={"Content-Type": "application/octet-stream"},
            )
            assert pushed.status_code == 200, pushed.text
    finish = client.post(f"/api/capture/sessions/{session_id}/finish")
    assert finish.status_code == 202, finish.text

    detail = wait_for(client, session_id)
    assert detail["session"]["status"] == "completed"
    # Mikrofon-Spur = „Ich“, daher 3 - 1 = 2 erwartete Stimmen auf der System-Spur.
    assert wrapper.calls == [2]


def test_reprocess_applies_new_speaker_hint(client, wav_bytes, wait_for) -> None:
    wrapper = _use_diarization(client)
    created = _upload(client, wav_bytes, 12.0)
    session_id = created["session"]["id"]
    wait_for(client, session_id)
    assert wrapper.calls == [None]

    response = client.post(f"/api/sessions/{session_id}/reprocess", json={"speakers": 2})
    assert response.status_code == 202, response.text
    assert response.json()["session"]["speaker_count"] == 2

    detail = wait_for(client, session_id)
    assert detail["session"]["status"] == "completed"
    assert wrapper.calls[-1] == 2


def test_sherpa_prefers_explicit_hint(settings) -> None:
    from app.engines.diar_sherpa import SherpaDiarization

    engine = SherpaDiarization(settings)
    assert engine._num_clusters(None) == -1  # automatisch
    assert engine._num_clusters(0) == -1
    assert engine._num_clusters(4) == 4

    configured = settings.model_copy(update={"diarization_num_speakers": 2})
    assert SherpaDiarization(configured)._num_clusters(None) == 2
    assert SherpaDiarization(configured)._num_clusters(5) == 5
