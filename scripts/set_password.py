"""Passwort eines Smemo-Benutzers setzen (z. B. Admin-Reset, wenn es vergessen wurde).

Beispiel (Standard-Login wiederherstellen):

    docker compose stop api          # wichtig: kein zweiter Schreiber auf der DB
    python scripts/set_password.py --user admin --password admin --allow-weak
    docker compose start api

Ohne ``--allow-weak`` gilt die normale Richtlinie (mindestens 10 Zeichen).
Der Server muss dafür nicht laufen; es wird direkt in ``data/smemo.sqlite3``
geschrieben und alle Sitzungen des Benutzers werden abgemeldet. Läuft der
Container dabei, kann er die Änderung bis zum Neustart ignorieren – daher
vorher stoppen (oder danach ``docker compose restart api``).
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
from app.auth import AuthError, hash_password, validate_password  # noqa: E402
from app.db import Database  # noqa: E402


def default_data_dir() -> Path:
    env = (os.environ.get("SMEMO_DATA_DIR") or "").strip()
    return Path(env).expanduser() if env else ROOT / "data"


def set_password(
    *,
    username: str,
    password: str,
    data_dir: Path | None = None,
    allow_weak: bool = False,
    must_change: bool = False,
) -> dict[str, object]:
    """Setzt das Passwort direkt in der SQLite-Datenbank (ohne laufenden Server)."""
    db = Database((data_dir or default_data_dir()) / "smemo.sqlite3")
    if not db.path.is_file():
        raise SystemExit(f"Datenbank nicht gefunden: {db.path}")
    user = repo.get_user_by_name(db, username)
    if user is None:
        raise SystemExit(f"Benutzer '{username}' existiert nicht.")
    clean = str(password or "").strip()
    if not allow_weak:
        try:
            clean = validate_password(clean)
        except AuthError as exc:
            raise SystemExit(f"{exc} (mit --allow-weak überschreiben)") from exc
    if not clean:
        raise SystemExit("Passwort darf nicht leer sein.")
    repo.update_user(
        db,
        str(user["id"]),
        password_hash=hash_password(clean),
        must_change_password=int(must_change),
        failed_attempts=0,
        locked_until=None,
    )
    repo.delete_user_sessions(db, str(user["id"]))
    return {
        "username": user["username"],
        "role": user["role"],
        "must_change": must_change,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Passwort eines Smemo-Benutzers setzen.")
    parser.add_argument("--user", default="admin", help="Benutzername (Default: admin)")
    parser.add_argument("--password", required=True, help="Neues Passwort")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Datenordner (Default: SMEMO_DATA_DIR oder <repo>/data)",
    )
    parser.add_argument(
        "--allow-weak",
        action="store_true",
        help="Passwort-Richtlinie (min. 10 Zeichen) umgehen, z. B. für 'admin'",
    )
    parser.add_argument(
        "--must-change",
        action="store_true",
        help="Wechsel beim nächsten Login erzwingen",
    )
    args = parser.parse_args(argv)
    result = set_password(
        username=args.user,
        password=args.password,
        data_dir=args.data_dir,
        allow_weak=args.allow_weak,
        must_change=args.must_change,
    )
    print(f"Passwort gesetzt: {result['username']} ({result['role']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
