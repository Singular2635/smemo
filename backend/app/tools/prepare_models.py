"""One-time model setup inside the server image; no host Python is needed."""
from __future__ import annotations

import json
import urllib.request

from app.config import Settings
from app.tools.fetch_models import main as fetch_speakers
from app.tools.fetch_whisper import main as fetch_whisper


def prepare_ollama(url: str, model: str) -> None:
    """Reuse installed models, otherwise ask the internal Ollama to pull one."""
    base = url.rstrip("/")
    with urllib.request.urlopen(base + "/api/tags", timeout=30) as response:
        models = json.load(response).get("models", [])
    if any(item.get("name") == model or item.get("model") == model for item in models):
        print(f"[skip] Ollama: {model} vorhanden", flush=True)
        return
    print(f"[load] Ollama: {model} (erster Download kann mehrere GB umfassen)", flush=True)
    request = urllib.request.Request(
        base + "/api/pull",
        data=json.dumps({"name": model, "stream": False}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=3600) as response:
        result = json.load(response)
    if result.get("error") or result.get("status") != "success":
        raise RuntimeError(f"Ollama-Modell konnte nicht geladen werden: {result}")
    print(f"[ok] Ollama: {model}", flush=True)


def main() -> None:
    settings = Settings()
    fetch_whisper(["--dir", str(settings.whisper_dir / "small")])
    if fetch_speakers(["--dir", str(settings.diarization_dir)]):
        raise SystemExit("Sprecher-Modelle konnten nicht vorbereitet werden.")
    prepare_ollama(settings.ollama_base_url, settings.ollama_model)
    print("Modelle bereit. Starte den Server mit: docker compose up -d --wait", flush=True)


if __name__ == "__main__":
    main()
