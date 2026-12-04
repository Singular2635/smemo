"""Stufe 2: Datei-Verschlüsselung (Audio, Embeddings) und Altbestand-Kompatibilität."""

from __future__ import annotations

import secrets
from pathlib import Path

import numpy as np
import pytest

from app.crypto.files import MAGIC, is_sealed_file, open_bytes, seal_bytes
from app.crypto.keys import CryptoError, Keyring
from app.vault import FileVault


def _vault(tmp_path: Path, *, enabled: bool = True) -> FileVault:
    keyring = Keyring(tmp_path / "keys" / "master.key")
    return FileVault(
        key=keyring.file_key,
        root=tmp_path / "data",
        tmp_dir=tmp_path / "data" / "tmp",
        key_id=keyring.key_id,
        enabled=enabled,
    )


# --- Chunk-Format ------------------------------------------------------------
def test_seal_and_open_roundtrip_across_chunk_boundaries() -> None:
    key = secrets.token_bytes(32)
    data = secrets.token_bytes(2 * 1024 * 1024 + 123)
    blob = seal_bytes(key, data, aad="file:work/abc/track.wav", chunk_size=1024)
    assert blob.startswith(MAGIC)
    assert data[:64] not in blob  # kein Klartext im Ciphertext
    assert open_bytes(key, blob, aad="file:work/abc/track.wav") == data


def test_open_rejects_wrong_aad_and_tampering() -> None:
    key = secrets.token_bytes(32)
    blob = seal_bytes(key, b"RIFF-Daten", aad="file:raw/abc/upload.wav")
    with pytest.raises(CryptoError):
        open_bytes(key, blob, aad="file:raw/def/upload.wav")
    tampered = bytearray(blob)
    tampered[-1] ^= 0xFF
    with pytest.raises(CryptoError):
        open_bytes(key, bytes(tampered), aad="file:raw/abc/upload.wav")
    with pytest.raises(CryptoError):
        open_bytes(secrets.token_bytes(32), blob, aad="file:raw/abc/upload.wav")


def test_plaintext_legacy_bytes_pass_through() -> None:
    assert open_bytes(secrets.token_bytes(32), b"RIFFalt", aad="egal") == b"RIFFalt"


# --- FileVault ---------------------------------------------------------------
def test_vault_seals_files_on_disk_and_reads_them_back(tmp_path: Path) -> None:
    vault = _vault(tmp_path)
    target = tmp_path / "data" / "work" / "abc" / "track.wav"
    payload = b"RIFF" + b"\x00" * 512
    vault.write_bytes(target, payload)
    assert is_sealed_file(target)
    assert payload[:32] not in target.read_bytes()
    assert vault.read_bytes(target) == payload
    plain = vault.plain_path(target)
    assert plain != target and plain.read_bytes() == payload
    # zweiter Aufruf nutzt die Klartext-Kopie (Cache)
    assert vault.plain_path(target) == plain


def test_vault_seal_in_place_is_idempotent(tmp_path: Path) -> None:
    vault = _vault(tmp_path)
    target = tmp_path / "data" / "raw" / "abc" / "upload.wav"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"RIFF-upload")
    assert vault.seal_in_place(target) is True
    assert vault.seal_in_place(target) is False
    assert vault.read_bytes(target) == b"RIFF-upload"


def test_vault_roundtrips_numpy_embeddings(tmp_path: Path) -> None:
    vault = _vault(tmp_path)
    path = tmp_path / "data" / "profiles" / "p1.npy"
    vector = np.array([0.1, -0.2, 0.3], dtype=np.float32)
    vault.save_npy(path, vector)
    assert is_sealed_file(path)
    loaded = vault.load_npy(path)
    assert loaded is not None and np.allclose(loaded, vector)
    assert vault.load_npy(tmp_path / "data" / "profiles" / "fehlt.npy") is None


def test_disabled_vault_keeps_plaintext(tmp_path: Path) -> None:
    vault = _vault(tmp_path, enabled=False)
    target = tmp_path / "data" / "raw" / "abc" / "upload.wav"
    vault.write_bytes(target, b"RIFF-off")
    assert target.read_bytes() == b"RIFF-off"
    assert vault.plain_path(target) == target


def test_vault_seal_from_leaves_source_plain(tmp_path: Path) -> None:
    vault = _vault(tmp_path)
    source = tmp_path / "data" / "tmp" / "mix.wav"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"RIFF-mix")
    target = tmp_path / "data" / "work" / "abc" / "mix.wav"
    vault.seal_from(source, target)
    assert source.read_bytes() == b"RIFF-mix"
    assert is_sealed_file(target)
    assert vault.read_bytes(target) == b"RIFF-mix"


def test_missing_master_key_starts_with_new_key_and_old_files_are_lost(tmp_path: Path) -> None:
    """Master-Key weg -> Smemo startet mit neuem Key, alte Dateien sind nicht lesbar."""

    keyring = Keyring(tmp_path / "keys" / "master.key")
    _ = keyring.file_key  # erster Start: Key wird angelegt
    assert keyring.created is True
    first_key_id = keyring.key_id
    # Ein zweiter Zugriff auf dieselbe Datei erzeugt keinen neuen Key.
    assert Keyring(keyring.path).created is False
    target = tmp_path / "data" / "work" / "abc" / "track.wav"
    target.parent.mkdir(parents=True)
    first = FileVault(
        key=keyring.file_key,
        root=tmp_path / "data",
        tmp_dir=tmp_path / "data" / "tmp",
        key_id=keyring.key_id,
    )
    first.write_bytes(target, b"RIFF-wichtig")
    assert first.read_bytes(target) == b"RIFF-wichtig"

    keyring.path.unlink()  # Backup fehlt
    fresh = Keyring(tmp_path / "keys" / "master.key")
    assert fresh.created is True  # neuer Key wurde angelegt
    assert fresh.key_id != first_key_id
    second = FileVault(
        key=fresh.file_key,
        root=tmp_path / "data",
        # frisches tmp-Verzeichnis = keine Klartext-Kopie aus der Zeit davor
        tmp_dir=tmp_path / "data" / "tmp-neu",
        key_id=fresh.key_id,
    )
    with pytest.raises(CryptoError):
        second.read_bytes(target)

    # Neue Daten funktionieren mit dem neuen Key wieder normal.
    other = tmp_path / "data" / "work" / "abc" / "neu.wav"
    second.write_bytes(other, b"RIFF-neu")
    assert second.read_bytes(other) == b"RIFF-neu"

