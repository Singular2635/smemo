#!/usr/bin/env python3
"""Smemo-Launcher – **eine** Datei für Windows, Linux und macOS.

Doppelklick
-----------
* **Windows**: ``smemo.pyw`` ist mit ``pythonw.exe`` verknüpft (python.org-Installer
  richtet das ein) → startet ohne Konsolenfenster. Wird die Datei trotzdem mit
  ``python.exe`` gestartet, wechselt dieses Skript selbst auf ``pythonw.exe``.
* **Linux**: einmalig ``chmod +x smemo.pyw``, danach im Dateimanager doppelklicken
  (oder ``./smemo.pyw`` im Terminal).
* **macOS**: einmalig ``chmod +x smemo.pyw``; Doppelklick startet über den
  »Python Launcher« (python.org-Installation) – sonst ``open smemo.pyw`` oder
  ``./smemo.pyw``.

Terminal/Diagnose: ``python3 smemo.pyw --check`` (Konsolenausgabe bleibt sichtbar).

Hinweis: Es gibt **keine** Dateiendung, die auf allen drei Systemen per
Doppelklick startet (Windows: ``.pyw``/``.cmd``, macOS: ``.command``,
Linux: ausführbar + Shebang). ``.pyw`` ist der beste gemeinsame Nenner; die
kleinen Wrapper ``smemo.cmd``/``smemo.sh`` bleiben als Fallback erhalten.
"""

from __future__ import annotations

import os
import subprocess
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ERROR_LOG = ROOT / "launcher-error.log"
MIN_PYTHON = (3, 10)
TITLE = "Smemo – Launcher"


def _ensure_streams() -> None:
    """Unter ``pythonw.exe`` sind stdout/stderr ``None`` – ``print`` würde crashen."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115


def _show_message(text: str) -> bool:
    """Fehlerdialog ohne GUI-Abhängigkeit (Windows nutzt die Win32-API)."""
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x10)  # MB_ICONERROR
            return True
        except Exception:  # noqa: BLE001 - Fallback unten
            pass
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(TITLE, text)
        root.destroy()
        return True
    except Exception:  # noqa: BLE001 - kein Tk verfügbar
        return False


def _fail(message: str, *, detail: str = "") -> int:
    """Schreibt ``launcher-error.log`` und zeigt einen Hinweis."""
    text = message if not detail else f"{message}\n\n{detail}"
    try:
        ERROR_LOG.write_text(
            text if not detail else f"{message}\n\n{detail}", encoding="utf-8"
        )
    except OSError:
        pass
    if not _show_message(f"{text}\n\nDetails: {ERROR_LOG}"):
        print(text, file=sys.stderr)
    return 1


def _reexec_without_console(argv: list[str]) -> bool:
    """Windows: von ``python.exe`` auf ``pythonw.exe`` wechseln (kein Konsolenfenster)."""
    if sys.platform != "win32":
        return False
    if os.environ.get("SMEMO_LAUNCHER_CONSOLE") == "1":
        return False
    if "--check" in argv:
        return False
    executable = Path(sys.executable)
    if executable.name.lower() == "pythonw.exe":
        return False
    windowless = executable.with_name("pythonw.exe")
    if not windowless.is_file():
        return False
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NO_WINDOW", 0
    )
    env = {**os.environ, "SMEMO_LAUNCHER_CONSOLE": ""}
    try:
        subprocess.Popen(  # noqa: S603 - fester Pfad, keine Nutzdaten
            [str(windowless), str(Path(__file__).resolve()), *argv],
            cwd=str(ROOT),
            env=env,
            creationflags=flags,
            close_fds=True,
        )
    except OSError:
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    arguments = list(argv if argv is not None else sys.argv[1:])
    _ensure_streams()

    if sys.version_info < MIN_PYTHON:
        return _fail(
            f"Smemo benötigt Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} oder neuer "
            f"(gefunden: {sys.version.split()[0]}).",
            detail="Installation: https://www.python.org/downloads/",
        )

    if _reexec_without_console(arguments):
        return 0

    os.chdir(ROOT)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    try:
        from launcher.app import main as launcher_main
    except Exception:  # noqa: BLE001 - Importfehler sichtbar machen
        return _fail(
            "Der Launcher konnte nicht geladen werden.",
            detail=traceback.format_exc(),
        )

    try:
        return launcher_main(arguments)
    except SystemExit:  # pragma: no cover - sauberes Beenden
        raise
    except Exception:  # noqa: BLE001 - Laufzeitfehler sichtbar machen
        return _fail("Der Launcher wurde unerwartet beendet.", detail=traceback.format_exc())


if __name__ == "__main__":
    raise SystemExit(main())
