"""Voice-Profile: Stimmen merken (Name -> Embedding) für künftige Aufnahmen."""

from __future__ import annotations

import numpy as np

from . import repository as repo
from .crypto import CryptoError
from .db import Database
from .storage import Storage


def _normalize(vector: np.ndarray) -> np.ndarray | None:
    array = np.asarray(vector, dtype=np.float32).ravel()
    norm = float(np.linalg.norm(array))
    return (array / norm).astype(np.float32) if norm > 0 else None


def remember_voice(
    db: Database,
    storage: Storage,
    *,
    name: str,
    vector: np.ndarray,
    sample_seconds: float = 0.0,
    user_id: str | None = None,
) -> dict | None:
    """Speichert/aktualisiert ein Stimmprofil unter ``name``.

    Existiert bereits ein Profil gleichen Namens (desselben Benutzers), wird das
    Embedding gemittelt – so verbessert jede Korrektur die Wiedererkennung in
    späteren Aufnahmen.
    """
    clean_name = (name or "").strip()[:80]
    normalized = _normalize(vector)
    if not clean_name or normalized is None:
        return None

    existing = repo.find_profile_by_name(db, clean_name, user_id=user_id)
    profile_id = str(existing["id"]) if existing else repo.new_id()
    target = storage.profile_path(profile_id)

    merged = normalized
    if existing and existing.get("embedding_path"):
        try:
            previous = storage.load_npy(existing["embedding_path"])
            merged = _normalize(np.mean(np.stack([previous, normalized]), axis=0)) or normalized
        except (OSError, ValueError, TypeError, CryptoError):
            merged = normalized
    storage.save_npy(target, merged)

    if existing:
        repo.update_profile_embedding(
            db,
            profile_id,
            embedding_path=storage.relative(target),
            sample_seconds=sample_seconds or float(existing.get("sample_seconds") or 0.0),
        )
        return repo.get_profile(db, profile_id)
    return repo.add_profile(
        db,
        name=clean_name,
        embedding_path=storage.relative(target),
        sample_seconds=float(sample_seconds),
        user_id=user_id,
    )


__all__ = ["remember_voice"]
