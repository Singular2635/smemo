"""Provisioning works without host tools and never hides failed downloads."""
from __future__ import annotations

import hashlib
import io
import json
from types import SimpleNamespace

import pytest

from app.tools import fetch_whisper, prepare_models


def response(payload):
    return io.BytesIO(json.dumps(payload).encode())


def test_installed_ollama_model_is_not_pulled_again(monkeypatch):
    requests = []

    def open_url(url, **kwargs):
        requests.append(url)
        return response({"models": [{"name": "llama3.1:8b"}]})

    monkeypatch.setattr(prepare_models.urllib.request, "urlopen", open_url)
    prepare_models.prepare_ollama("http://ollama:11434/", "llama3.1:8b")
    assert requests == ["http://ollama:11434/api/tags"]


def test_missing_ollama_model_is_downloaded_with_non_streaming_request(monkeypatch):
    requests = []

    def open_url(url, **kwargs):
        if isinstance(url, str):
            return response({"models": []})
        requests.append(url)
        return response({"status": "success"})

    monkeypatch.setattr(prepare_models.urllib.request, "urlopen", open_url)
    prepare_models.prepare_ollama("http://ollama:11434", "llama3.1:8b")
    assert len(requests) == 1
    assert requests[0].full_url == "http://ollama:11434/api/pull"
    assert json.loads(requests[0].data) == {"name": "llama3.1:8b", "stream": False}


def test_ollama_download_failure_is_not_reported_as_success(monkeypatch):
    def open_url(url, **kwargs):
        return response({"models": []} if isinstance(url, str) else {"error": "model missing"})

    monkeypatch.setattr(prepare_models.urllib.request, "urlopen", open_url)
    with pytest.raises(RuntimeError, match="model missing"):
        prepare_models.prepare_ollama("http://ollama:11434", "missing")


def test_model_setup_stops_when_speaker_download_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(prepare_models, "Settings", lambda: SimpleNamespace(
        whisper_dir=tmp_path / "whisper", diarization_dir=tmp_path / "sherpa",
        ollama_base_url="http://ollama:11434", ollama_model="llama3.1:8b",
    ))
    monkeypatch.setattr(prepare_models, "fetch_whisper", lambda args: None)
    monkeypatch.setattr(prepare_models, "fetch_speakers", lambda args: 1)
    monkeypatch.setattr(prepare_models, "prepare_ollama", lambda *args: pytest.fail("LLM setup continued after failure"))
    with pytest.raises(SystemExit, match="Sprecher-Modelle"):
        prepare_models.main()


def whisper_source(monkeypatch, *, corrupt_download=False):
    files = {name: ("model-content-" + name).encode() for name in fetch_whisper.FILES}
    downloads = []

    def open_url(url, **kwargs):
        if "/api/models/" in url:
            return response({"siblings": [{
                "rfilename": name, "size": len(content),
                "lfs": {"sha256": hashlib.sha256(content).hexdigest()},
            } for name, content in files.items()]})
        name = url.split("?")[0].rsplit("/", 1)[1]
        downloads.append(name)
        return io.BytesIO(b"corrupt" if corrupt_download else files[name])

    monkeypatch.setattr(fetch_whisper.urllib.request, "urlopen", open_url)
    return files, downloads


def test_whisper_uses_target_directory_reuses_verified_files_and_repairs_corruption(monkeypatch, tmp_path):
    files, downloads = whisper_source(monkeypatch)
    target = tmp_path / "volume/whisper/small"
    fetch_whisper.main(["--dir", str(target)])
    assert {p.name: p.read_bytes() for p in target.iterdir()} == files
    downloads.clear()
    fetch_whisper.main(["--dir", str(target)])
    assert downloads == []
    (target / "model.bin").write_bytes(b"damaged")
    fetch_whisper.main(["--dir", str(target)])
    assert downloads == ["model.bin"]
    assert (target / "model.bin").read_bytes() == files["model.bin"]


def test_whisper_rejects_bad_download_without_installing_it(monkeypatch, tmp_path):
    whisper_source(monkeypatch, corrupt_download=True)
    with pytest.raises(RuntimeError, match="Integritätsprüfung"):
        fetch_whisper.main(["--dir", str(tmp_path)])
    assert list(tmp_path.iterdir()) == []
