"""Master-Key-Verwaltung und Verpacken der Benutzer-Datenschlüssel (DEK)."""

from __future__ import annotations

import base64
import json
import logging
import os
import secrets
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

logger = logging.getLogger(__name__)

MASTER_KEY_BYTES = 32
DEK_BYTES = 32
KEK_INFO = b"smemo/kek/v1"
FILE_KEY_INFO = b"smemo/files/v1"
DB_KEY_INFO = b"smemo/db/v1"
ENVELOPE_VERSION = 1


class CryptoError(RuntimeError):
    """Schlüssel fehlt, ist beschädigt oder passt nicht."""


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(text + padding)
    except (ValueError, TypeError) as exc:
        raise CryptoError("Ungültiger Base64-Inhalt im Schlüssel-Envelope.") from exc


class Keyring:
    """Hält den Master-Key und verpackt damit Benutzer-Datenschlüssel."""

    def __init__(self, path: Path | str, *, create: bool = True) -> None:
        self.path = Path(path)
        self.create = bool(create)
        self._master: bytes | None = None
        self._kek: bytes | None = None
        self._file_key: bytes | None = None
        self._db_key: bytes | None = None
        # True, wenn beim Laden ein NEUER Master-Key angelegt wurde. Dann sind
        # bereits verschlüsselte Dateien (Stufe 2) nicht mehr lesbar.
        self._created: bool = False

    # -- Master-Key ----------------------------------------------------------
    @property
    def master(self) -> bytes:
        if self._master is None:
            self._master = self._load_or_create()
        return self._master

    def _load_or_create(self) -> bytes:
        if self.path.is_file():
            raw = self.path.read_bytes()
            if len(raw) != MASTER_KEY_BYTES:
                raise CryptoError(
                    f"Master-Key hat {len(raw)} statt {MASTER_KEY_BYTES} Byte: {self.path}"
                )
            return raw
        if not self.create:
            raise CryptoError(
                f"Master-Key fehlt ({self.path}). Datei anlegen oder SMEMO_MASTER_KEY_FILE setzen."
            )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        raw = secrets.token_bytes(MASTER_KEY_BYTES)
        try:
            handle = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:  # paralleler Start
            return self.path.read_bytes()
        with os.fdopen(handle, "wb") as stream:
            stream.write(raw)
        self._created = True
        try:
            os.chmod(self.path, 0o600)
        except OSError:  # pragma: no cover - Windows/Container
            pass
        logger.warning(
            "Neuer Master-Key erzeugt: %s – bitte getrennt von data/ sichern. "
            "Ohne diese Datei sind verschlüsselte Daten nicht lesbar.",
            self.path,
        )
        return raw

    @property
    def key_id(self) -> str:
        """Kurzer Fingerabdruck des Master-Keys (für Diagnose/Logs)."""
        return _fingerprint(self.master)

    @property
    def created(self) -> bool:
        """True, wenn dieser Instanz den Master-Key **neu angelegt** hat.

        Der Zugriff lädt (bzw. erzeugt) den Key, damit das Flag verlässlich ist.
        """
        _ = self.master
        return self._created

    # -- Schlüsselableitung --------------------------------------------------
    @property
    def kek(self) -> bytes:
        if self._kek is None:
            self._kek = HKDF(
                algorithm=hashes.SHA256(), length=32, salt=None, info=KEK_INFO
            ).derive(self.master)
        return self._kek

    @property
    def file_key(self) -> bytes:
        """Schlüssel für die Datei-Verschlüsselung (Audio, Embeddings, Profile).

        Aus dem Master-Key abgeleitet (HKDF), damit Pipeline, Wiedergabe und
        Aufräumen ihn ohne Benutzer-Passwort nutzen können. Der Master-Key ist
        damit der eigentliche Schutz der Dateien auf der Platte.
        """
        if self._file_key is None:
            self._file_key = HKDF(
                algorithm=hashes.SHA256(), length=32, salt=None, info=FILE_KEY_INFO
            ).derive(self.master)
        return self._file_key

    @property
    def db_key(self) -> bytes:
        """Schlüssel für die Feld-Verschlüsselung in SQLite (Stufe 3)."""
        if self._db_key is None:
            self._db_key = HKDF(
                algorithm=hashes.SHA256(), length=32, salt=None, info=DB_KEY_INFO
            ).derive(self.master)
        return self._db_key

    def new_dek(self) -> bytes:
        return secrets.token_bytes(DEK_BYTES)

    def wrap_dek(self, dek: bytes, *, aad: str) -> str:
        """Verpackt einen DEK mit dem KEK (AES-256-GCM) → JSON-Envelope."""
        if len(dek) != DEK_BYTES:
            raise CryptoError("DEK muss 32 Byte lang sein.")
        nonce = secrets.token_bytes(12)
        sealed = AESGCM(self.kek).encrypt(nonce, dek, aad.encode("utf-8"))
        return json.dumps(
            {
                "v": ENVELOPE_VERSION,
                "kind": "dek",
                "kid": self.key_id,
                "n": _b64encode(nonce),
                "c": _b64encode(sealed),
            },
            separators=(",", ":"),
        )

    def unwrap_dek(self, envelope: str, *, aad: str) -> bytes:
        try:
            payload = json.loads(envelope)
        except (TypeError, ValueError) as exc:
            raise CryptoError("DEK-Envelope ist kein gültiges JSON.") from exc
        try:
            nonce = _b64decode(str(payload["n"]))
            sealed = _b64decode(str(payload["c"]))
        except KeyError as exc:
            raise CryptoError("DEK-Envelope ist unvollständig.") from exc
        try:
            return AESGCM(self.kek).decrypt(nonce, sealed, aad.encode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - GCM-Fehler sind alle "falscher Schlüssel"
            raise CryptoError(
                "Datenschlüssel konnte nicht entpackt werden (Master-Key passt nicht?)."
            ) from exc


def _fingerprint(master: bytes) -> str:
    digest = hashes.Hash(hashes.SHA256())
    digest.update(master)
    return digest.finalize().hex()[:12]


__all__ = ["CryptoError", "DEK_BYTES", "Keyring", "MASTER_KEY_BYTES"]
