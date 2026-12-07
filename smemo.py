"""Smemo-Launcher (GUI): Backend, Frontend, Aufnahme und Einrichtung starten."""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        from launcher.app import main as launcher_main

        return launcher_main(sys.argv[1:])
    except Exception:  # noqa: BLE001 - Startfehler protokollieren
        (ROOT / "launcher-error.log").write_text(traceback.format_exc(), encoding="utf-8")
        raise


if __name__ == "__main__":
    raise SystemExit(main())
