"""Projektpfade, Plattform-Erkennung und virtuelle Umgebungen."""

from __future__ import annotations

import os
import sys
from pathlib import Path

WINDOWS = sys.platform.startswith("win")
LINUX = sys.platform.startswith("linux")
MACOS = sys.platform == "darwin"


def project_root() -> Path:
    """Wurzel des Projekts (enthält ``docker-compose.yml``)."""
    env_root = os.environ.get("SMEMO_ROOT", "").strip()
    if env_root:
        return Path(env_root).resolve()
    return Path(__file__).resolve().parents[1]


def platform_label() -> str:
    if WINDOWS:
        release = sys.getwindowsversion() if hasattr(sys, "getwindowsversion") else None
        return f"Windows {release.major}.{release.build}" if release else "Windows"
    if LINUX:
        return "Linux"
    if MACOS:
        return "macOS"
    return sys.platform


def venv_python(name: str = ".venv-client") -> Path:
    """Python der Client-Umgebung (Windows: Scripts/python.exe, sonst bin/python)."""
    root = project_root() / name
    if WINDOWS:
        return root / "Scripts" / "python.exe"
    return root / "bin" / "python"


def venv_pythonw(name: str = ".venv-client") -> Path | None:
    """Fensterlose Python-Variante (nur Windows)."""
    if not WINDOWS:
        return None
    candidate = project_root() / name / "Scripts" / "pythonw.exe"
    return candidate if candidate.is_file() else None


def compose_file() -> Path:
    return project_root() / "docker-compose.yml"


def models_dir() -> Path:
    return project_root() / "models"


def docker_desktop_path() -> Path | None:
    """Standardpfad von Docker Desktop (nur Windows)."""
    if not WINDOWS:
        return None
    candidate = Path(r"C:\Program Files\Docker\Docker\Docker Desktop.exe")
    return candidate if candidate.is_file() else None
