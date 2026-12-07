"""Engine-Interfaces (STT, Diarization, Speaker-Embeddings).

Erweiterbarkeit: eine neue Engine ist ein neues Modul, das eines der Protokolle
hier implementiert und in :mod:`app.engines` registriert wird. Die Pipeline kennt
nur diese Protokolle – nicht die konkrete Implementierung.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

import numpy as np


class EngineError(RuntimeError):
    """Engine konnte nicht initialisiert werden oder ist fehlkonfiguriert."""


@dataclass(slots=True)
class TranscriptSegment:
    start: float
    end: float
    text: str


@dataclass(slots=True)
class DiarizationTurn:
    start: float
    end: float
    speaker: str


@dataclass(slots=True)
class EngineStatus:
    name: str
    available: bool
    detail: str = ""
    kind: str = ""


@runtime_checkable
class STTEngine(Protocol):
    name: str

    def status(self) -> EngineStatus:
        """Verfügbarkeit + Kurzbeschreibung (für /api/health)."""

    def transcribe(
        self,
        wav_path: Path,
        *,
        language: str | None = None,
        on_segment: Callable[[TranscriptSegment], None] | None = None,
    ) -> list[TranscriptSegment]:
        """Transkribiert eine 16-kHz-mono-WAV-Datei."""

    def detect_languages(self, wav_path: Path) -> dict[str, float]:
        """Sprachwahrscheinlichkeiten (Code -> 0..1); leer, wenn nicht verfügbar."""


@runtime_checkable
class DiarizationEngine(Protocol):
    name: str

    def status(self) -> EngineStatus: ...

    def diarize(
        self,
        samples: np.ndarray,
        sample_rate: int,
        *,
        num_speakers: int | None = None,
    ) -> list[DiarizationTurn]:
        """Teilt Audio in Sprecher-Turns (Zeiten in Sekunden)."""


@runtime_checkable
class SpeakerEmbeddingEngine(Protocol):
    name: str

    def status(self) -> EngineStatus: ...

    def embed(self, samples: np.ndarray, sample_rate: int) -> np.ndarray | None:
        """L2-normalisiertes Speaker-Embedding oder ``None``."""
