"""Bestehende Audio-/Embedding-Dateien nachträglich versiegeln (Stufe 2).

Idempotent: bereits verschlüsselte Dateien werden übersprungen. Der Dienst
sollte dabei **gestoppt** sein (kein zweiter Schreiber auf den Dateien)::

    docker compose stop api
    python scripts/encrypt_files.py            # alle Dateien unter data/
    docker compose start api

``--dry-run`` zeigt nur, was verschlüsselt würde.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.crypto.keys import Keyring  # noqa: E402
from app.vault import FileVault  # noqa: E402

SUFFIXES = {
    ".wav",
    ".pcm",
    ".mp3",
    ".m4a",
    ".flac",
    ".ogg",
    ".oga",
    ".opus",
    ".webm",
    ".aac",
    ".wma",
    ".mp4",
    ".aiff",
    ".npy",
}
BASE_DIRS = ("raw", "work", "profiles")
TEMP_SUFFIXES = (".sealing", ".opening")


def default_data_dir() -> Path:
    env = (os.environ.get("SMEMO_DATA_DIR") or "").strip()
    return Path(env).expanduser() if env else ROOT / "data"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smemo-Dateien verschlüsseln (Stufe 2).")
    parser.add_argument("--data-dir", type=Path, default=None, help="Datenordner (Default: ./data)")
    parser.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts ändern")
    args = parser.parse_args(argv)

    data_dir = (args.data_dir or default_data_dir()).resolve()
    if not data_dir.is_dir():
        raise SystemExit(f"Datenordner nicht gefunden: {data_dir}")
    keyring = Keyring(data_dir / "keys" / "master.key")
    vault = FileVault(
        key=keyring.file_key,
        root=data_dir,
        tmp_dir=data_dir / "tmp",
        key_id=keyring.key_id,
    )

    sealed = skipped = 0
    for base in BASE_DIRS:
        folder = data_dir / base
        if not folder.is_dir():
            continue
        for path in folder.rglob("*"):
            if not path.is_file() or path.name.endswith(TEMP_SUFFIXES):
                continue
            if path.suffix.lower() not in SUFFIXES:
                continue
            if vault.is_sealed(path):
                skipped += 1
                continue
            if args.dry_run:
                print(f"[dry-run] würde versiegeln: {path}")
            else:
                vault.seal_in_place(path)
                print(f"versiegelt: {path}")
            sealed += 1
    prefix = "[dry-run] " if args.dry_run else ""
    print(f"{prefix}{sealed} Datei(en) versiegelt, {skipped} bereits verschlüsselt.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
