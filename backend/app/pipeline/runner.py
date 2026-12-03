"""Pipeline-Orchestrierung: Vorbereiten -> Transkribieren -> Diarisieren -> Speichern.

Ablauf pro Session:
1. Tracks laden, PCM -> WAV (16 kHz mono) konvertieren
2. STT je Track (Whisper lokal)
3. Diarization je „fremder“ Spur (Mikrofon-Spur gehört der aufnehmenden Person)
4. Sprecher-Mapping inkl. Voice-Profile und Cluster-Embeddings
5. Segmente + Cluster persistieren, Status/Events fortschreiben
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .. import repository as repo
from ..audio import SAMPLE_RATE, build_wav_from_pcm, load_mono_16k, pcm16_duration_ms
from ..config import Settings
from ..db import Database
from ..engines import DiarizationTurn, EngineError, Engines, TranscriptSegment
from ..storage import Storage
from ..utils import utcnow_iso
from .analysis import AnalysisService
from .speakers import (
    assign_speakers,
    assignment_stats,
    best_profile_match,
    collect_cluster_audio,
    ordered_speakers,
)

logger = logging.getLogger(__name__)

# Spuren, auf denen Sprechertrennung sinnvoll ist. Die Mikrofon-Spur gehört
# definitionsgemäss der aufnehmenden Person und wird nicht diarisiert.
DIARIZED_ROLES = {"upload", "system", "mixed"}


class PipelineError(RuntimeError):
    """Fachlicher Fehler (kein Audio, kein Text, ...)."""


@dataclass(slots=True)
class PreparedTrack:
    track: dict[str, Any]
    wav: Path


class PipelineRunner:
    def __init__(
        self,
        settings: Settings,
        storage: Storage,
        db: Database,
        engines: Engines,
        analysis: AnalysisService,
    ) -> None:
        self.settings = settings
        self.storage = storage
        self.db = db
        self.engines = engines
        self.analysis = analysis
        self._lock = asyncio.Lock()
        self._tasks: set[asyncio.Task] = set()

    # -- Öffentliche API -----------------------------------------------------
    def start(self, session_id: str) -> asyncio.Task:
        """Startet die Pipeline im Hintergrund (serialisiert über einen Lock)."""
        task = asyncio.create_task(self.run(session_id))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def run(self, session_id: str) -> None:
        async with self._lock:
            try:
                await self._run(session_id)
            except PipelineError as exc:
                logger.warning("Pipeline %s fehlgeschlagen: %s", session_id, exc)
                repo.update_session(
                    self.db, session_id, status="failed", stage_message="", error=str(exc)
                )
                repo.add_event(self.db, session_id, str(exc), "error")
            except Exception as exc:  # noqa: BLE001 - Job darf den Server nicht killen
                logger.exception("Unerwarteter Pipeline-Fehler bei %s", session_id)
                repo.update_session(
                    self.db,
                    session_id,
                    status="failed",
                    stage_message="",
                    error=f"Unerwarteter Fehler: {exc}",
                )
                repo.add_event(self.db, session_id, f"Unerwarteter Fehler: {exc}", "error")


    # -- Schritte ------------------------------------------------------------
    async def _run(self, session_id: str) -> None:
        session = repo.get_session(self.db, session_id)
        if session is None:
            return
        language = (session.get("language") or "").strip() or None
        repo.add_event(self.db, session_id, "Pipeline gestartet.")
        repo.update_session(
            self.db,
            session_id,
            status="preparing",
            stage_message="Audio wird vorbereitet ...",
            error="",
        )
        prepared = await asyncio.to_thread(self._prepare_tracks, session_id)
        if not prepared:
            raise PipelineError("Keine Audiodaten gefunden (leere Aufnahme?).")

        total_ms = sum(int(item.track.get("duration_ms") or 0) for item in prepared)
        repo.update_session(
            self.db,
            session_id,
            status="transcribing",
            stage_message="Transkription läuft ...",
            duration_ms=total_ms,
        )
        repo.delete_segments(self.db, session_id, partial_only=True)

        transcribed: list[tuple[PreparedTrack, list[TranscriptSegment]]] = []
        for item in prepared:
            repo.update_session(
                self.db,
                session_id,
                stage_message=f"Transkription läuft ({item.track['role']}) ...",
            )
            try:
                segments = await asyncio.to_thread(
                    self.engines.stt.transcribe, item.wav, language=language
                )
            except EngineError as exc:
                raise PipelineError(f"Spracherkennung fehlgeschlagen: {exc}") from exc
            except Exception as exc:  # noqa: BLE001 - Fehler mit Kontext nach aussen geben
                logger.exception("Unerwarteter STT-Fehler bei %s", session_id)
                raise PipelineError(
                    f"Spracherkennung fehlgeschlagen ({type(exc).__name__}): {exc}"
                ) from exc
            transcribed.append((item, segments))

        if not any(segments for _, segments in transcribed):
            raise PipelineError(
                "Transkription lieferte keinen Text (stille oder defekte Aufnahme?)."
            )

        repo.update_session(
            self.db,
            session_id,
            status="diarizing",
            stage_message="Sprecher werden erkannt und zugeordnet ...",
        )
        rows, diarization_used = await asyncio.to_thread(self._build_rows, session_id, transcribed)

        repo.delete_segments(self.db, session_id)
        repo.insert_segments(self.db, session_id, rows)
        repo.update_session(
            self.db,
            session_id,
            status="completed",
            stage_message="",
            error="",
            duration_ms=total_ms,
            diarization_used=int(diarization_used),
            completed_at=utcnow_iso(),
        )
        repo.add_event(
            self.db,
            session_id,
            f"Fertig: {len(rows)} Segmente"
            + (" (mit Sprechertrennung)." if diarization_used else "."),
        )

        if self.settings.auto_analyze_template:
            try:
                await self.analysis.create(session_id, self.settings.auto_analyze_template)
            except KeyError as exc:
                repo.add_event(
                    self.db, session_id, f"Auto-Analyse nicht gestartet: {exc}", "warning"
                )

    def _prepare_tracks(self, session_id: str) -> list[PreparedTrack]:
        prepared: list[PreparedTrack] = []
        for track in repo.list_tracks(self.db, session_id):
            wav_relative = track.get("wav_path")
            if wav_relative:
                wav = self.storage.resolve(wav_relative)
                if wav.is_file() and wav.stat().st_size > 44:
                    prepared.append(PreparedTrack(track=track, wav=wav))
                    continue
            pcm_relative = track.get("pcm_path")
            if not pcm_relative:
                continue
            pcm = self.storage.resolve(pcm_relative)
            if not pcm.is_file() or pcm.stat().st_size == 0:
                continue
            sample_rate = int(track.get("sample_rate") or SAMPLE_RATE)
            wav = self.storage.wav_path(session_id, track["id"])
            build_wav_from_pcm(pcm, wav, sample_rate)
            duration_ms = pcm16_duration_ms(pcm.stat().st_size, sample_rate)
            relative = self.storage.relative(wav)
            repo.update_track(self.db, track["id"], wav_path=relative, duration_ms=duration_ms)
            prepared.append(
                PreparedTrack(
                    track={**track, "wav_path": relative, "duration_ms": duration_ms}, wav=wav
                )
            )
        return prepared

    def _load_profiles(self) -> list[dict[str, Any]]:
        profiles: list[dict[str, Any]] = []
        for row in repo.list_profiles(self.db):
            try:
                embedding = np.load(self.storage.resolve(row["embedding_path"]))
            except (OSError, ValueError):
                continue
            profiles.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "embedding": np.asarray(embedding, dtype=np.float32),
                }
            )
        return profiles

    def _build_rows(
        self,
        session_id: str,
        transcribed: list[tuple[PreparedTrack, list[TranscriptSegment]]],
    ) -> tuple[list[dict[str, Any]], bool]:
        """Sprecher zuordnen und DB-Zeilen für Segmente/Cluster bauen."""
        rows: list[dict[str, Any]] = []
        diarization_used = False
        profiles = self._load_profiles()
        embedding_ready = self.engines.embedding.status().available
        diarization_ready = self.engines.diarization.status().available

        for item, segments in transcribed:
            track = item.track
            track_id = str(track["id"])
            role = str(track["role"])

            turns: list[DiarizationTurn] = []
            samples: np.ndarray | None = None
            if role in DIARIZED_ROLES and len(segments) > 1 and diarization_ready:
                try:
                    samples = load_mono_16k(item.wav)
                    turns = self.engines.diarization.diarize(samples, SAMPLE_RATE)
                except (EngineError, ValueError) as exc:
                    repo.add_event(
                        self.db,
                        session_id,
                        f"Sprechertrennung fehlgeschlagen ({role}): {exc}",
                        "warning",
                    )
                    turns = []
                    samples = None
                except Exception as exc:  # noqa: BLE001
                    logger.exception("Diarization-Fehler")
                    repo.add_event(
                        self.db, session_id, f"Sprechertrennung fehlgeschlagen: {exc}", "warning"
                    )
                    turns = []
                    samples = None
            if turns:
                diarization_used = True
            elif role in DIARIZED_ROLES:
                repo.add_event(
                    self.db,
                    session_id,
                    "Keine Sprechertrennung – alle Stimmen dieser Spur als ein Sprecher geführt.",
                    "info",
                )

            assignments = assign_speakers(segments, turns)
            keys = ordered_speakers(assignments)
            stats = assignment_stats(assignments)

            matches: dict[str, dict[str, Any]] = {}
            embedding_paths: dict[str, str] = {}
            if turns and samples is not None and embedding_ready and profiles:
                for key, audio in collect_cluster_audio(assignments, samples, SAMPLE_RATE).items():
                    try:
                        vector = self.engines.embedding.embed(audio, SAMPLE_RATE)
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("Embedding fehlgeschlagen: %s", exc)
                        continue
                    if vector is None:
                        continue
                    target = self.storage.cluster_embedding_path(session_id, f"{track_id}_{key}")
                    try:
                        np.save(target, vector)
                        embedding_paths[key] = self.storage.relative(target)
                    except OSError as exc:
                        logger.warning("Embedding konnte nicht gespeichert werden: %s", exc)
                    match = best_profile_match(
                        vector, profiles, self.settings.speaker_match_threshold
                    )
                    if match is not None:
                        matches[key] = match

            labels: dict[str, str] = {}
            used_labels: set[str] = set()
            for index, key in enumerate(keys, start=1):
                label = self.settings.owner_label if role == "microphone" else f"Sprecher {index}"
                if key in matches:
                    label = str(matches[key]["name"])
                candidate = label
                suffix = 2
                while candidate in used_labels:
                    candidate = f"{label} ({suffix})"
                    suffix += 1
                labels[key] = candidate
                used_labels.add(candidate)
                repo.upsert_cluster(
                    self.db,
                    session_id=session_id,
                    track_id=track_id,
                    cluster_key=key,
                    label=candidate,
                    profile_id=str(matches[key]["id"]) if key in matches else None,
                    embedding_path=embedding_paths.get(key),
                    segment_count=int(stats.get(key, {}).get("count", 0)),
                    duration_ms=int(stats.get(key, {}).get("duration_ms", 0)),
                )

            for assignment in assignments:
                rows.append(
                    {
                        "track_id": track_id,
                        "start_ms": int(round(assignment.segment.start * 1000)),
                        "end_ms": int(round(assignment.segment.end * 1000)),
                        "text": assignment.segment.text,
                        "speaker_key": assignment.speaker,
                        "speaker_label": labels.get(assignment.speaker, assignment.speaker),
                        "is_partial": False,
                    }
                )

        rows.sort(key=lambda row: (row["start_ms"], row["end_ms"]))
        return rows, diarization_used
