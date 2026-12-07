"""Protokoll auf Platte – damit auch ohne Konsole nachvollziehbar bleibt, was lief.

Der Launcher zeigt seine Ausgabe im Fenster; geht das Fenster zu oder startet man
über einen Dateimanager, ist die Ausgabe sonst verloren. Jede Zeile landet
zusätzlich mit Zeitstempel in ``launcher.log`` im Projektordner.
"""

from __future__ import annotations

import time
from pathlib import Path

#: Ab dieser Größe wird die Datei nach ``launcher.log.1`` rotiert.
MAX_BYTES = 512 * 1024


class Logbook:
    """Schreibt Zeilen mit Zeitstempel in eine Datei (Fehler werden verschluckt)."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._rotate()

    def _rotate(self) -> None:
        try:
            if self.path.is_file() and self.path.stat().st_size > MAX_BYTES:
                backup = self.path.with_name(self.path.name + ".1")
                backup.unlink(missing_ok=True)
                self.path.rename(backup)
        except OSError:
            pass  # Protokoll ist Beiwerk, nie ein Grund zum Abbruch

    def write(self, line: str) -> None:
        """Zeile mit Datum/Uhrzeit anhängen (leere Zeilen werden übersprungen)."""
        text = str(line).rstrip("\n")
        if not text.strip():
            return
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        try:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(f"[{stamp}] {text}\n")
        except OSError:
            pass

    def tail(self, limit: int = 40) -> list[str]:
        """Letzte Zeilen (z. B. für Fehlermeldungen)."""
        try:
            lines = self.path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []
        return lines[-limit:]
