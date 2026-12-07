"""Benutzer-Datenschlüssel (DEK) nach einem Master-Key-Verlust neu ausstellen.

Hintergrund: ``data/keys/master.key`` verpackt die DEKs der Benutzer. Geht der
Master-Key verloren, bleibt der Login gültig (Passwörter sind Argon2-Hashes),
aber die alten DEKs sind nicht mehr entpackbar. Da bislang nichts mit den DEKs
verschlüsselt ist, lassen sie sich gefahrlos durch **neue** DEKs ersetzen.

    docker compose stop api
    python scripts/repair_keys.py            # DEKs neu ausstellen + Bericht
    docker compose start api

Das Script prüft außerdem, wie viele versiegelte Dateien (Audio/Embeddings)
mit dem aktuellen Master-Key lesbar sind – nicht lesbare Dateien stammen aus der
Zeit vor dem Key-Verlust und müssen neu hochgeladen werden.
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

from app import repository as repo  # noqa: E402
from app.crypto import CryptoError, Keyring  # noqa: E402
from app.crypto.files import is_sealed_file, open_file  # noqa: E402
from app.db import Database  # noqa: E402
from app.vault import FileVault  # noqa: E402

CHECK_DIRS = ("raw", "work", "profiles")
CHECK_LIMIT = 500


def _dek_aad(user_id: str) -> str:
    return f"user:{user_id}:dek"


def repair(data_dir: Path, *, keyring: Keyring, check_files: bool) -> dict[str, int]:
    db = Database(data_dir / "smemo.sqlite3")
    db.init_schema()
    renewed = healthy = 0
    for user in repo.list_users(db):
        user_id = str(user["id"])
        try:
            keyring.unwrap_dek(str(user["dek_wrapped"]), aad=_dek_aad(user_id))
            healthy += 1
            continue
        except CryptoError:
            repo.update_user(
                db,
                user_id,
                dek_wrapped=keyring.wrap_dek(keyring.new_dek(), aad=_dek_aad(user_id)),
            )
            renewed += 1
            print(f"DEK neu ausgestellt: {user['username']}")

    readable = unreadable = 0
    if check_files:
        vault = FileVault(
            key=keyring.file_key,
            root=data_dir,
            tmp_dir=data_dir / "tmp",
            key_id=keyring.key_id,
        )
        seen = 0
        for base in CHECK_DIRS:
            folder = data_dir / base
            if not folder.is_dir():
                continue
            for path in folder.rglob("*"):
                if not path.is_file() or seen >= CHECK_LIMIT:
                    continue
                seen += 1
                if not is_sealed_file(path):
                    continue
                target = data_dir / "tmp" / f"check-{path.parent.name}-{path.name}"
                try:
                    open_file(keyring.file_key, path, target, aad=vault.aad_for(path))
                    readable += 1
                except CryptoError:
                    unreadable += 1
                finally:
                    target.unlink(missing_ok=True)
    return {"renewed": renewed, "healthy": healthy, "readable": readable, "unreadable": unreadable}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benutzer-DEKs neu ausstellen (Master-Key-Reset).")
    parser.add_argument("--data-dir", type=Path, default=None, help="Datenordner (Default: ./data)")
    parser.add_argument("--no-file-check", action="store_true", help="keine Leseprobe der Dateien")
    args = parser.parse_args(argv)

    env = (os.environ.get("SMEMO_DATA_DIR") or "").strip()
    data_dir = (args.data_dir or (Path(env) if env else ROOT / "data")).resolve()
    if not (data_dir / "smemo.sqlite3").is_file():
        raise SystemExit(f"Datenbank nicht gefunden: {data_dir / 'smemo.sqlite3'}")

    keyring = Keyring(data_dir / "keys" / "master.key")
    print(f"Master-Key: {keyring.path} (Key-ID {keyring.key_id}, neu erzeugt: {keyring.created})")
    if keyring.created:
        print("WARNUNG: Es wurde ein NEUER Master-Key erzeugt – Dateien aus der Zeit")
        print("         davor sind nicht mehr lesbar (Report unten).")

    result = repair(data_dir, keyring=keyring, check_files=not args.no_file_check)
    print(
        f"Benutzer: {result['healthy']} DEK(s) unverändert, {result['renewed']} neu ausgestellt."
    )
    if not args.no_file_check:
        print(
            f"Dateien (Stichprobe): {result['readable']} lesbar, "
            f"{result['unreadable']} nicht lesbar (ohne alten Master-Key verloren)."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
