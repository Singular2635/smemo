"""Wiedergabe: Mixdown aus Mikrofon + System, Spurwahl und Fehlerfälle."""

from __future__ import annotations

import io
import wave

import numpy as np

from conftest import make_pcm_chunk


def _split_session(client) -> tuple[str, dict[str, str]]:
    response = client.post(
        "/api/capture/sessions",
        json={"title": "Mix-Test", "source": "split", "live": False, "language": "de"},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    tracks = {track["role"]: track["id"] for track in payload["tracks"]}
    return payload["session_id"], tracks


def _push_chunk(client, session_id: str, track: str, chunk: bytes) -> None:
    response = client.post(
        f"/api/capture/sessions/{session_id}/chunks",
        params={"track": track, "seq": 0},
        content=chunk,
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 200, response.text


def _duration_ms(payload: bytes) -> float:
    with wave.open(io.BytesIO(payload), "rb") as handle:
        return handle.getnframes() * 1000.0 / handle.getframerate()


def test_audio_mix_contains_both_tracks(client, wait_for) -> None:
    session_id, tracks = _split_session(client)
    _push_chunk(client, session_id, tracks["microphone"], make_pcm_chunk(2.0, freq=440.0))
    _push_chunk(client, session_id, tracks["system"], make_pcm_chunk(2.0, freq=880.0))
    finish = client.post(f"/api/capture/sessions/{session_id}/finish")
    assert finish.status_code == 202, finish.text
    wait_for(client, session_id)

    mic = client.get(f"/api/sessions/{session_id}/audio", params={"track": tracks["microphone"]})
    system = client.get(f"/api/sessions/{session_id}/audio", params={"track": tracks["system"]})
    mix = client.get(f"/api/sessions/{session_id}/audio")
    mix_explicit = client.get(f"/api/sessions/{session_id}/audio", params={"track": "mix"})
    for response in (mic, system, mix, mix_explicit):
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].startswith("audio/wav")

    assert mic.content != system.content
    # Der Mixdown enthält beide Stimmen und ist damit weder Mikro- noch Systemspur.
    assert mix.content not in {mic.content, system.content}
    assert abs(_duration_ms(mix.content) - 2000) < 200
    assert mix.content == mix_explicit.content

    unknown = client.get(f"/api/sessions/{session_id}/audio", params={"track": "deadbeefdeadbeef"})
    assert unknown.status_code == 404


def test_audio_single_track_is_default(client, wav_bytes, wait_for) -> None:
    response = client.post(
        "/api/sessions",
        files={"file": ("single.wav", wav_bytes(6.0), "audio/wav")},
        data={"title": "Einzelspur", "language": "de"},
    )
    assert response.status_code == 201, response.text
    session_id = response.json()["session"]["id"]
    wait_for(client, session_id)

    audio = client.get(f"/api/sessions/{session_id}/audio")
    assert audio.status_code == 200, audio.text
    assert _duration_ms(audio.content) > 0


def test_mix_audio_files_scales_peak(tmp_path) -> None:
    from app.audio import mix_audio_files, read_audio, write_wav

    write_wav(tmp_path / "a.wav", np.full(1600, 0.9, dtype=np.float32))
    write_wav(tmp_path / "b.wav", np.full(1600, 0.9, dtype=np.float32))
    target = mix_audio_files([tmp_path / "a.wav", tmp_path / "b.wav"], tmp_path / "mix.wav")
    samples, rate = read_audio(target)
    assert rate == 16000
    assert samples.size == 1600
    assert float(np.max(np.abs(samples))) <= 1.0
    assert float(np.max(np.abs(samples))) > 0.9
