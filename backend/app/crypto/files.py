"""Datei-Verschlüsselung (Stufe 2): Audio, Embeddings und andere Dateien.

Format einer versiegelten Datei::

    b"SMEMOENC1" | Header-JSON + b"\\n" | Chunk 0 | Chunk 1 | ...

* Header: ``{"v":1,"kind":"file","kid":"<key-id>","chunk":1048576}``
* Chunk:  Nonce (12 Byte) | AES-256-GCM-Ciphertext (Klartext + 16 Byte Tag)
* AAD je Chunk: ``b"<aad>#<index>"`` – verhindert Umsortieren/Austauschen von
  Chunks und bindet die Datei an ihren Pfad.

Ver- und Entschlüsselung laufen **chunkweise** (Standard 1 MiB), damit auch
stundenlange Aufnahmen ohne großen Speicherbedarf verarbeitet werden.
Klartext-Dateien (Altbestand) werden beim Lesen unverändert durchgereicht.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .keys import ENVELOPE_VERSION, CryptoError

MAGIC = b"SMEMOENC1"
DEFAULT_CHUNK = 1024 * 1024
NONCE_BYTES = 12
TAG_BYTES = 16
HEADER_LIMIT = 4096


def is_sealed_bytes(data: bytes) -> bool:
    """True, wenn ``data`` mit dem Smemo-Datei-Header beginnt."""
    return bytes(data[: len(MAGIC)]) == MAGIC


def is_sealed_file(path: Path | str) -> bool:
    """Prüft (nur 9 Byte lesend), ob eine Datei versiegelt ist."""
    try:
        with open(path, "rb") as stream:
            return stream.read(len(MAGIC)) == MAGIC
    except OSError:
        return False


def _chunk_aad(aad: str, index: int) -> bytes:
    return f"{aad}#{index}".encode("utf-8")


def _header(kid: str, chunk_size: int) -> bytes:
    payload: dict[str, object] = {"v": ENVELOPE_VERSION, "kind": "file", "chunk": int(chunk_size)}
    if kid:
        payload["kid"] = kid
    return json.dumps(payload, separators=(",", ":")).encode("utf-8")


def _parse_header(blob: bytes) -> tuple[dict[str, object], int]:
    """Header am Anfang eines Puffers lesen (für kleine In-Memory-Dateien)."""
    if not is_sealed_bytes(blob):
        raise CryptoError("Datei ist nicht verschlüsselt.")
    end = blob.find(b"\n", len(MAGIC))
    if end == -1:
        raise CryptoError("Verschlüsselte Datei hat keinen gültigen Header.")
    try:
        payload = json.loads(blob[len(MAGIC) : end].decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CryptoError("Header der verschlüsselten Datei ist beschädigt.") from exc
    if not isinstance(payload, dict) or payload.get("kind") != "file":
        raise CryptoError("Unbekanntes Dateiformat (Header passt nicht).")
    return payload, end + 1


def seal_bytes(
    key: bytes,
    data: bytes,
    *,
    aad: str,
    key_id: str = "",
    chunk_size: int = DEFAULT_CHUNK,
) -> bytes:
    """Verschlüsselt ``data`` vollständig im Speicher (für kleine Dateien wie .npy)."""
    size = max(1, int(chunk_size))
    aes = AESGCM(key)
    out = bytearray(MAGIC + _header(key_id, size) + b"\n")
    for index, start in enumerate(range(0, len(data), size)):
        block = data[start : start + size]
        nonce = secrets.token_bytes(NONCE_BYTES)
        out += nonce + aes.encrypt(nonce, block, _chunk_aad(aad, index))
    return bytes(out)


def seal_file(
    key: bytes,
    source: Path | str,
    target: Path | str,
    *,
    aad: str,
    key_id: str = "",
    chunk_size: int = DEFAULT_CHUNK,
) -> Path:
    """Versiegelt ``source`` chunkweise nach ``target`` (atomar via ``os.replace``)."""
    source_path = Path(source)
    target_path = Path(target)
    size = max(1, int(chunk_size))
    aes = AESGCM(key)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = target_path.with_name(target_path.name + ".sealing")
    try:
        with source_path.open("rb") as src, tmp.open("wb") as dst:
            dst.write(MAGIC + _header(key_id, size) + b"\n")
            index = 0
            while True:
                block = src.read(size)
                if not block:
                    break
                nonce = secrets.token_bytes(NONCE_BYTES)
                dst.write(nonce + aes.encrypt(nonce, block, _chunk_aad(aad, index)))
                index += 1
        os.replace(tmp, target_path)
    finally:
        tmp.unlink(missing_ok=True)
    return target_path


def _read_header_stream(stream) -> dict[str, object]:
    """Liest den JSON-Header zeilenweise aus einem offenen Bytestrom."""
    line = bytearray()
    while True:
        byte = stream.read(1)
        if not byte:
            raise CryptoError("Header der verschlüsselten Datei fehlt.")
        if byte == b"\n":
            break
        line += byte
        if len(line) > HEADER_LIMIT:
            raise CryptoError("Header der verschlüsselten Datei ist zu lang.")
    try:
        payload = json.loads(bytes(line).decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CryptoError("Header der verschlüsselten Datei ist beschädigt.") from exc
    if not isinstance(payload, dict) or payload.get("kind") != "file":
        raise CryptoError("Unbekanntes Dateiformat (Header passt nicht).")
    return payload


def open_file(key: bytes, source: Path | str, target: Path | str, *, aad: str) -> Path:
    """Entschlüsselt ``source`` chunkweise nach ``target``; Klartext wird kopiert."""
    source_path = Path(source)
    target_path = Path(target)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = target_path.with_name(target_path.name + ".opening")
    try:
        with source_path.open("rb") as src, tmp.open("wb") as dst:
            magic = src.read(len(MAGIC))
            if magic != MAGIC:  # Altbestand: unverschlüsselt weiterreichen
                dst.write(magic)
                shutil.copyfileobj(src, dst, DEFAULT_CHUNK)
            else:
                header = _read_header_stream(src)
                size = int(header.get("chunk") or DEFAULT_CHUNK)
                aes = AESGCM(key)
                index = 0
                while True:
                    nonce = src.read(NONCE_BYTES)
                    if not nonce:
                        break
                    if len(nonce) < NONCE_BYTES:
                        raise CryptoError("Verschlüsselte Datei ist abgeschnitten.")
                    sealed = src.read(size + TAG_BYTES)
                    if len(sealed) < TAG_BYTES:
                        raise CryptoError("Verschlüsselte Datei ist abgeschnitten.")
                    try:
                        dst.write(aes.decrypt(nonce, sealed, _chunk_aad(aad, index)))
                    except Exception as exc:  # noqa: BLE001
                        raise CryptoError(
                            "Datei konnte nicht entschlüsselt werden "
                            "(falscher Schlüssel oder manipuliert)."
                        ) from exc
                    index += 1
        os.replace(tmp, target_path)
    finally:
        tmp.unlink(missing_ok=True)
    return target_path


def open_bytes(key: bytes, blob: bytes, *, aad: str) -> bytes:
    """Entschlüsselt ``blob``; nicht versiegelte Daten kommen unverändert zurück."""
    if not is_sealed_bytes(blob):
        return blob
    header, offset = _parse_header(blob)
    size = int(header.get("chunk") or DEFAULT_CHUNK)
    aes = AESGCM(key)
    out = bytearray()
    index = 0
    while offset < len(blob):
        nonce = blob[offset : offset + NONCE_BYTES]
        offset += NONCE_BYTES
        end = offset + size + TAG_BYTES
        sealed = blob[offset:end]
        offset = end
        try:
            out += aes.decrypt(nonce, sealed, _chunk_aad(aad, index))
        except Exception as exc:  # noqa: BLE001 - GCM-Fehler = falscher Schlüssel/Manipulation
            raise CryptoError(
                "Datei konnte nicht entschlüsselt werden (falscher Schlüssel oder manipuliert)."
            ) from exc
        index += 1
    return bytes(out)


__all__ = [
    "DEFAULT_CHUNK",
    "MAGIC",
    "is_sealed_bytes",
    "is_sealed_file",
    "open_bytes",
    "open_file",
    "seal_bytes",
    "seal_file",
]

