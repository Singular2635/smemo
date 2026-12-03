"""Diarization-Fallback: keine Sprechertrennung.

Wird genutzt, wenn keine Modelle vorhanden sind oder Diarization bewusst
abgeschaltet wurde (``SMEMO_DIARIZATION_ENGINE=none``). Die Pipeline läuft
weiter und vergibt einen Sammel-Sprecher.
"""

from __future__ import annotations

import numpy as np

from .base import DiarizationTurn, EngineStatus


class NoDiarization:
    name = "none"

    def status(self) -> EngineStatus:
        return EngineStatus(
            self.name,
            True,
            "Diarization deaktiviert – alle Stimmen werden als ein Sprecher geführt.",
            "diarization",
        )

    def diarize(
        self,
        samples: np.ndarray,
        sample_rate: int,
        *,
        num_speakers: int | None = None,
    ) -> list[DiarizationTurn]:
        size = int(np.asarray(samples).size)
        if size == 0:
            return []
        duration = size / float(max(1, sample_rate))
        return [DiarizationTurn(start=0.0, end=round(duration, 3), speaker="S1")]


class NoEmbedding:
    name = "none"

    def status(self) -> EngineStatus:
        return EngineStatus(
            self.name, True, "Keine Sprecher-Embeddings (Profile nicht verfügbar).", "embedding"
        )

    def embed(self, samples: np.ndarray, sample_rate: int) -> np.ndarray | None:
        return None
