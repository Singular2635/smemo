"""Speech-to-Text über faster-whisper (lokal, CPU oder CUDA).

Wichtig: Wir übergeben **numpy-Arrays** an ``model.transcribe``. faster-whisper
dekodiert Dateipfade intern mit PyAV; PyAV hat in neueren Versionen den Parameter
``metadata_errors`` entfernt, den faster-whisper 1.2.x noch übergibt
(``TypeError: open() got an unexpected keyword argument 'metadata_errors'``).
Da unsere Pipeline ohnehin 16-kHz-mono-WAVs erzeugt, dekodieren wir selbst
(``load_mono_16k``) und umgehen PyAV vollständig.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path

from ..audio import load_mono_16k
from ..config import Settings
from .base import EngineError, EngineStatus, TranscriptSegment

logger = logging.getLogger(__name__)


class FasterWhisperSTT:
    """Kapselt faster-whisper inkl. Lazy-Loading und Modell-Cache.

    Das Modell wird erst beim ersten Transkript geladen (Startzeit!) und liegt
    im gemounteten Modell-Volume (``SMEMO_WHISPER_DOWNLOAD_ROOT``).
    """

    name = "faster_whisper"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model = None
        self._model_lock = threading.Lock()
        self._transcribe_lock = threading.Lock()

    def status(self) -> EngineStatus:
        try:
            import faster_whisper  # noqa: F401
        except Exception as exc:  # noqa: BLE001
            return EngineStatus(
                self.name,
                False,
                f"faster-whisper nicht installiert ({exc.__class__.__name__}).",
                "stt",
            )
        return EngineStatus(
            self.name,
            True,
            (
                f"Modell '{self.settings.whisper_model}' "
                f"({self.settings.whisper_device}/{self.settings.whisper_compute_type})"
            ),
            "stt",
        )

    def _load_model(self):
        with self._model_lock:
            if self._model is not None:
                return self._model
            from faster_whisper import WhisperModel

            download_root = str(self.settings.whisper_dir)
            try:
                self._model = WhisperModel(
                    self.settings.whisper_model,
                    device=self.settings.whisper_device,
                    compute_type=self.settings.whisper_compute_type,
                    download_root=download_root,
                )
            except Exception as exc:  # noqa: BLE001
                raise EngineError(
                    f"Whisper-Modell '{self.settings.whisper_model}' konnte nicht geladen werden: {exc}"
                ) from exc
            return self._model

    def transcribe(
        self,
        wav_path: Path,
        *,
        language: str | None = None,
        on_segment: Callable[[TranscriptSegment], None] | None = None,
    ) -> list[TranscriptSegment]:
        model = self._load_model()
        requested_language = (language or self.settings.whisper_language or "").strip() or None

        try:
            audio = load_mono_16k(Path(wav_path))
        except ValueError as exc:
            raise EngineError(f"Audio konnte nicht gelesen werden: {exc}") from exc
        if audio.size == 0:
            raise EngineError(f"Audiodatei enthält keine Samples: {Path(wav_path).name}")

        segments: list[TranscriptSegment] = []
        # faster-whisper-Objekte sind nicht threadsicher -> Aufrufe serialisieren.
        with self._transcribe_lock:
            try:
                iterator, _info = model.transcribe(
                    audio,
                    language=requested_language,
                    beam_size=max(1, self.settings.whisper_beam_size),
                    vad_filter=True,
                    condition_on_previous_text=False,
                    word_timestamps=False,
                )
                for raw in iterator:
                    text = (raw.text or "").strip()
                    if not text:
                        continue
                    segment = TranscriptSegment(float(raw.start), float(raw.end), text)
                    segments.append(segment)
                    if on_segment is not None:
                        on_segment(segment)
            except TypeError as exc:  # z. B. inkompatible faster-whisper-Version
                raise EngineError(
                    "faster-whisper akzeptiert kein numpy-Array mehr – bitte "
                    f"'faster-whisper>=1.0,<1.3' installieren ({exc})."
                ) from exc
            except Exception as exc:  # noqa: BLE001 - Fehler mit Kontext weiterreichen
                logger.exception("faster-whisper-Transkription fehlgeschlagen")
                raise EngineError(f"Transkription fehlgeschlagen: {exc}") from exc
        return segments

