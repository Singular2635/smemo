"""Transparente Datei-Verschlüsselung im Storage (Stufe 2).

Der ``FileVault`` kapselt den Datei-Schlüssel (aus dem Master-Key abgeleitet) und
bietet Storage-freundliche Helfer:

* ``seal_in_place(path)`` – Klartextdatei an Ort und Stelle versiegeln (idempotent)
* ``seal_from(source, target)`` – versiegelt aus einer temporären Klartextdatei
* ``plain_path(path)`` – lesbare Klartext-Kopie (versiegelte Dateien werden nach
  ``data/tmp`` entschlüsselt und dort wiederverwendet; der Wartungslauf räumt auf)
* ``read_bytes`` / ``write_bytes`` / ``save_npy`` / ``load_npy``

Ist die Verschlüsselung deaktiviert (``encrypt_files=false``), verhält sich der
Vault wie ein einfacher Datei-Wrapper – Altbestand bleibt lesbar.
"""

from __future__ import annotations

import hashlib
import io
import shutil
from pathlib import Path
from typing import Any

import numpy as np

from .crypto.files import is_sealed_file, open_bytes, open_file, seal_bytes, seal_file


class FileVault:
    """Datei-Verschlüsselung für Audio, Embeddings und Sprecherprofile."""

    def __init__(
        self,
        *,
        key: bytes,
        root: Path | str,
        tmp_dir: Path | str,
        key_id: str = "",
        enabled: bool = True,
    ) -> None:
        self.key = key
        self.root = Path(root)
        self.tmp_dir = Path(tmp_dir)
        self.key_id = key_id
        self.enabled = bool(enabled)

    # -- AAD -----------------------------------------------------------------
    def aad_for(self, path: Path | str) -> str:
        """Bindet den Ciphertext an den relativen Pfad (stabil, auch nach Neustart)."""
        candidate = Path(path)
        try:
            relative = candidate.resolve().relative_to(self.root.resolve()).as_posix()
        except (ValueError, OSError):
            relative = candidate.name
        return f"file:{relative}"

    # -- Prüfen / Versiegeln --------------------------------------------------
    def is_sealed(self, path: Path | str) -> bool:
        return is_sealed_file(path)

    def seal_in_place(self, path: Path | str) -> bool:
        """Versiegelt eine Klartextdatei an Ort und Stelle (mehrfach aufrufbar)."""
        target = Path(path)
        if not self.enabled or not target.is_file() or self.is_sealed(target):
            return False
        seal_file(self.key, target, target, aad=self.aad_for(target), key_id=self.key_id)
        return True

    def seal_from(self, source: Path | str, target: Path | str) -> Path:
        """Versiegelt ``source`` nach ``target`` (Quelle bleibt unverändert)."""
        target_path = Path(target)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.enabled:
            shutil.copyfile(source, target_path)
            return target_path
        return seal_file(
            self.key, source, target_path, aad=self.aad_for(target_path), key_id=self.key_id
        )

    # -- Lesen / Schreiben ----------------------------------------------------
    def read_bytes(self, path: Path | str) -> bytes:
        return open_bytes(self.key, Path(path).read_bytes(), aad=self.aad_for(path))

    def write_bytes(self, path: Path | str, data: bytes) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not self.enabled:
            target.write_bytes(data)
            return
        target.write_bytes(
            seal_bytes(self.key, data, aad=self.aad_for(target), key_id=self.key_id)
        )

    def plain_path(self, path: Path | str) -> Path:
        """Lesbare Klartextdatei (versiegelte Dateien werden temporär entschlüsselt)."""
        source = Path(path)
        if not self.enabled or not self.is_sealed(source):
            return source
        stat = source.stat()
        seed = f"{self.aad_for(source)}|{stat.st_mtime_ns}|{stat.st_size}".encode()
        digest = hashlib.sha256(seed).hexdigest()[:16]
        cached = self.tmp_dir / f"plain-{digest}{source.suffix or '.bin'}"
        if cached.is_file():
            return cached
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        return open_file(self.key, source, cached, aad=self.aad_for(source))

    # -- NumPy (Sprecher-Embeddings) ------------------------------------------
    def save_npy(self, path: Path | str, array: Any) -> None:
        buffer = io.BytesIO()
        np.save(buffer, np.asarray(array, dtype=np.float32))
        self.write_bytes(path, buffer.getvalue())

    def load_npy(self, path: Path | str) -> np.ndarray | None:
        target = Path(path)
        if not target.is_file():
            return None
        return np.load(io.BytesIO(self.read_bytes(target)))


__all__ = ["FileVault"]
