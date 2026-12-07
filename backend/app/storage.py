"""Dateisystem-Layout und pfadsichere Auflösung.

Grundsätze:
* Nutzereingaben (Dateinamen) werden **nie** als Pfad verwendet.
* Jeder Pfad, der aus der DB kommt, wird gegen die Datenwurzel geprüft
  (Schutz vor Path Traversal, auch bei manipulierter DB).
* Getrennte Ordner für Roh-Audio, verarbeitetes Audio, Exporte und Profile.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from .config import Settings

_SESSION_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{8,64}$")


def is_valid_session_id(session_id: str) -> bool:
    return bool(_SESSION_ID_RE.match(session_id or ""))


class Storage:
    """Verwaltet alle Audio-/Export-Dateien unterhalb von ``settings.data_root``."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.root = settings.data_root.resolve()

    # -- Pfad-Helfer ---------------------------------------------------------
    def resolve(self, relative: str | Path) -> Path:
        """Löst einen relativen Pfad auf und stellt sicher, dass er im Datenordner liegt."""
        candidate = (self.root / Path(relative)).resolve()
        if candidate != self.root and self.root not in candidate.parents:
            raise ValueError(f"Pfad ausserhalb des Datenordners: {relative!r}")
        return candidate

    def relative(self, path: Path) -> str:
        """Gibt den DB-tauglichen relativen Pfad (POSIX) zurück."""
        return Path(path).resolve().relative_to(self.root).as_posix()

    # -- Ordner pro Session --------------------------------------------------
    def raw_dir(self, session_id: str) -> Path:
        return self._mkdir(self.root / "raw" / session_id)

    def work_dir(self, session_id: str) -> Path:
        return self._mkdir(self.root / "work" / session_id)

    def exports_dir(self, session_id: str) -> Path:
        return self._mkdir(self.root / "exports" / session_id)

    def clusters_dir(self, session_id: str) -> Path:
        return self._mkdir(self.root / "work" / session_id / "speakers")

    @property
    def profiles_dir(self) -> Path:
        return self._mkdir(self.root / "profiles")

    @property
    def tmp_dir(self) -> Path:
        return self._mkdir(self.root / "tmp")

    # -- Dateien -------------------------------------------------------------
    def pcm_path(self, session_id: str, track_id: str) -> Path:
        return self.raw_dir(session_id) / f"{track_id}.pcm"

    def wav_path(self, session_id: str, track_id: str) -> Path:
        return self.work_dir(session_id) / f"{track_id}.wav"

    def mix_path(self, session_id: str) -> Path:
        """Mixdown aller Spuren (Mikrofon + System) für die Wiedergabe."""
        return self.work_dir(session_id) / "mix.wav"

    def upload_path(self, session_id: str, extension: str) -> Path:
        safe_ext = re.sub(r"[^a-z0-9]", "", extension.lower())[:8] or "bin"
        return self.raw_dir(session_id) / f"upload.{safe_ext}"

    def profile_path(self, profile_id: str) -> Path:
        return self.profiles_dir / f"{profile_id}.npy"

    def cluster_embedding_path(self, session_id: str, cluster_key: str) -> Path:
        safe_key = re.sub(r"[^a-zA-Z0-9_-]", "_", cluster_key)[:40] or "cluster"
        return self.clusters_dir(session_id) / f"{safe_key}.npy"

    # -- Aufräumen -----------------------------------------------------------
    def delete_session(self, session_id: str) -> None:
        if not is_valid_session_id(session_id):
            return
        for base in ("raw", "work", "exports"):
            target = self.root / base / session_id
            if target.is_dir() and (target.resolve().parent == (self.root / base).resolve()):
                shutil.rmtree(target, ignore_errors=True)

    def delete_file(self, path: Path) -> None:
        try:
            resolved = self.resolve(path)
            if resolved.is_file():
                resolved.unlink()
        except (OSError, ValueError):
            pass

    # -- intern --------------------------------------------------------------
    @staticmethod
    def _mkdir(path: Path) -> Path:
        path.mkdir(parents=True, exist_ok=True)
        return path
