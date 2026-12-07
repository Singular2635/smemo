"""Lädt eine kurze Sprachprobe für Verifikationstests mit echten Engines.

Die Datei stammt aus den öffentlichen sherpa-onnx-Release-Assets (kein Login
nötig) und enthält echtes Sprechen – geeignet, um Whisper + Diarization
end-to-end zu prüfen (Sinus-Töne liefern kein Transkript).

    python scripts/fetch_test_audio.py [--dir models/testdata]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.github.com/repos/k2-fsa/sherpa-onnx/releases/tags/speaker-segmentation-models"
# Bevorzugt englische Zwei-Sprecher-Aufnahme, sonst irgendein Sprachsample.
PREFERRED = r"two-speakers-en\.wav$"
FALLBACK = r".*\.wav$"


def _assets() -> list[dict]:
    request = urllib.request.Request(
        API, headers={"Accept": "application/vnd.github+json", "User-Agent": "smemo-fetch-audio"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - feste URL
        return list(json.load(response).get("assets") or [])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smemo: Sprachprobe laden")
    parser.add_argument("--dir", default="models/testdata")
    args = parser.parse_args(argv)

    target_dir = Path(args.dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "speech-en.wav"
    if target.is_file() and target.stat().st_size > 0:
        print(f"[skip] vorhanden: {target}")
        return 0

    try:
        assets = [asset for asset in _assets() if str(asset.get("name", "")).endswith(".wav")]
    except urllib.error.URLError as exc:
        print(f"FEHLER: GitHub-API nicht erreichbar: {exc}", file=sys.stderr)
        return 1
    if not assets:
        print("FEHLER: keine WAV-Assets gefunden.", file=sys.stderr)
        return 1

    preferred = [asset for asset in assets if re.search(PREFERRED, str(asset["name"]))]
    chosen = (preferred or assets)[0]
    url = str(chosen["browser_download_url"])
    print(f"[load] {chosen['name']} ({int(chosen.get('size') or 0) // 1024} kB)")
    request = urllib.request.Request(url, headers={"User-Agent": "smemo-fetch-audio"})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 - feste URL
        target.write_bytes(response.read())
    print(f"-> {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
