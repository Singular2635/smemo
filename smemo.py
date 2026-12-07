"""Kompatibilitäts-Shim: startet den Launcher aus ``smemo.pyw``.

Die eigentliche Doppelklick-Datei ist ``smemo.pyw`` (unter Windows ohne
Konsolenfenster). Dieses Skript bleibt für Aufrufe wie
``python smemo.py --check`` erhalten und enthält **keine** eigene Logik.
"""

from __future__ import annotations

import runpy
from pathlib import Path

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parent / "smemo.pyw"), run_name="__main__")
