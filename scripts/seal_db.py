"""Bestehende DB-Texte nachträglich versiegeln (Stufe 3).

Idempotent: bereits versiegelte Werte werden übersprungen. Der Dienst sollte
dabei **gestoppt** sein (kein zweiter Schreiber auf der SQLite-Datei)::

    docker compose stop api
    python scripts/seal_db.py --data-dir data          # oder --dry-run
    docker compose start api

Versiegelt werden nur inhaltliche Spalten (Transkripte, Analysen, Titel,
Sprecher-Labels, Profilnamen, Prompt-Texte, Ereignis-Meldungen) – siehe
``backend/app/db_crypto.py``. Technische Spalten bleiben Klartext.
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

from app.crypto import is_envelope  # noqa: E402
from app.crypto.keys import Keyring  # noqa: E402
from app.db import Database  # noqa: E402
from app.db_crypto import FieldCodec, SEALED_COLUMNS  # noqa: E402

# Primärschlüssel je Tabelle (für die Zeilen-Updates).
PRIMARY_KEYS = {
    "sessions": "id",
    "segments": "id",
    "speaker_clusters": "id",
    "voice_profiles": "id",
    "analyses": "id",
    "events": "id",
    "custom_prompts": "key",
}


def default_data_dir() -> Path:
    env = (os.environ.get("SMEMO_DATA_DIR") or "").strip()
    return Path(env).expanduser() if env else ROOT / "data"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smemo-DB-Felder verschlüsseln (Stufe 3).")
    parser.add_argument("--data-dir", type=Path, default=None, help="Datenordner (Default: ./data)")
    parser.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts ändern")
    args = parser.parse_args(argv)

    data_dir = (args.data_dir or default_data_dir()).resolve()
    db_path = data_dir / "smemo.sqlite3"
    if not db_path.is_file():
        raise SystemExit(f"Datenbank nicht gefunden: {db_path}")

    key_file = Path(os.environ.get("SMEMO_MASTER_KEY_FILE") or data_dir / "keys" / "master.key")
    keyring = Keyring(key_file, create=False)
    codec = FieldCodec(keyring.db_key, key_id=keyring.key_id)

    db = Database(db_path)
    db.codec = codec

    sealed_count = skipped = 0
    for table, columns in SEALED_COLUMNS.items():
        pk = PRIMARY_KEYS[table]
        for column in columns:
            rows = db.query(f"SELECT {pk} AS rowid, {column} AS value FROM {table}")
            for row in rows:
                value = row["value"]
                if not isinstance(value, str) or not value:
                    skipped += 1
                    continue
                if is_envelope(value):
                    skipped += 1
                    continue
                if args.dry_run:
                    print(f"[dry-run] würde versiegeln: {table}.{column} ({row['rowid']})")
                else:
                    db.execute(
                        f"UPDATE {table} SET {column} = ? WHERE {pk} = ?",
                        (codec.seal(table, column, value), row["rowid"]),
                    )
                sealed_count += 1

    prefix = "[dry-run] " if args.dry_run else ""
    print(
        f"{prefix}{sealed_count} Wert(e) versiegelt, {skipped} bereits verschlüsselt/leer. "
        f"Schlüssel-ID: {keyring.key_id}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
