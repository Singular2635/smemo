"""Session-Endpunkte: Upload, Liste, Detail, Export, Audio, Sprecher, Reprocess."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from .. import repository as repo
from ..audio import SAMPLE_RATE, decode_to_wav16k, mix_audio_files
from ..audio.decode import DecodeError
from ..exporters import FORMATS, export_session
from ..languages import label, normalize_language
from ..profiles import remember_voice
from ..security import store_upload, validate_upload_name
from ..storage import is_valid_session_id
from .deps import can_access_session, context, current_user, is_admin, session_owner_id

router = APIRouter(prefix="/api/sessions", tags=["sessions"])

ACTIVE_STATUSES = {"queued", "preparing", "transcribing", "diarizing", "analyzing"}


class SessionPatch(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class SpeakerPatch(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    profile_id: str | None = None
    # Stimme unter diesem Namen merken -> automatische Zuordnung in künftigen Aufnahmen
    remember: bool = False


class SegmentPatch(BaseModel):
    cluster_id: str = Field(min_length=8, max_length=64)


class SpeakerMerge(BaseModel):
    source_cluster_id: str = Field(min_length=8, max_length=64)
    target_cluster_id: str = Field(min_length=8, max_length=64)


class ReprocessRequest(BaseModel):
    # Neue Vorgabe für die Sprecherzahl (0 = automatisch erkennen).
    speakers: int | None = Field(default=None, ge=0, le=20)
    # Neue Sprachvorgabe (leer/„auto“ = automatisch erkennen, z. B. „gsw“).
    language: str | None = Field(default=None, max_length=16)


def _language_report(session: dict[str, Any]) -> dict[str, Any]:
    """Sprachbericht aus der DB-Zeile als Dict (robust gegen alte Daten)."""
    raw = session.get("language_report")
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw or "")
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _clamp_speakers(value: int) -> int:
    return max(0, min(20, int(value or 0)))


def _ensure_mix(storage: Any, session_id: str, rows: list[dict]) -> Path:
    """Baut (und cached) einen Mixdown aller Spuren – neu, wenn eine Quelle neuer ist."""
    sources = [storage.resolve(row["wav_path"]) for row in rows]
    target = storage.mix_path(session_id)
    newest = max(path.stat().st_mtime for path in sources)
    if target.is_file() and target.stat().st_size > 44 and target.stat().st_mtime >= newest:
        return target
    return mix_audio_files(sources, target, SAMPLE_RATE)


def _require_session(request: Request, session_id: str) -> dict:
    if not is_valid_session_id(session_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Session nicht gefunden.")
    session = repo.get_session(context(request).db, session_id)
    # Mandantentrennung: fremde Sessions sehen aus wie „nicht vorhanden“.
    if session is None or not can_access_session(request, session):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Session nicht gefunden.")
    return session


def session_detail(request: Request, session_id: str) -> dict:
    """Vollständiges Session-Paket für UI/Polling."""
    ctx = context(request)
    session = repo.get_session(ctx.db, session_id)
    if session is None or not can_access_session(request, session):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Session nicht gefunden.")
    include_partial = session["status"] == "capturing" or bool(session.get("live"))
    segments = repo.list_segments(ctx.db, session_id, include_partial=include_partial)
    tracks = repo.list_tracks(ctx.db, session_id)
    return {
        "session": session,
        "language_report": _language_report(session),
        "tracks": [
            {
                "id": track["id"],
                "role": track["role"],
                "duration_ms": track["duration_ms"],
                "sample_rate": track["sample_rate"],
                "has_wav": bool(track.get("wav_path")),
            }
            for track in tracks
        ],
        "segments": segments,
        "clusters": repo.list_clusters(ctx.db, session_id),
        "analyses": repo.list_analyses(ctx.db, session_id),
    }


@router.get("")
async def list_sessions(request: Request) -> dict:
    ctx = context(request)
    user = current_user(request)
    # Benutzer sehen nur eigene Aufnahmen; Admins (und der Altbetrieb) alles.
    scope = None if (user is None or is_admin(user)) else str(user.get("id") or "")
    return {"sessions": repo.list_sessions(ctx.db, user_id=scope)}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_session(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(""),
    language: str = Form(""),
    auto_analyze: bool = Form(False),
    speakers: int = Form(0),
) -> dict:
    """Datei-Upload: validieren, dekodieren (16 kHz mono) und Pipeline starten."""
    ctx = context(request)
    settings = ctx.settings
    extension, display_name = validate_upload_name(file.filename or "", settings)
    fallback_title = Path(display_name).stem[:120] or "Upload"
    session = repo.create_session(
        ctx.db,
        title=(title or "").strip()[:200] or fallback_title,
        status="uploaded",
        source="upload",
        language=normalize_language(language),
        original_filename=display_name,
        speaker_count=_clamp_speakers(speakers),
        user_id=session_owner_id(request),
    )
    session_id = session["id"]
    destination = ctx.storage.upload_path(session_id, extension)
    try:
        await store_upload(file, destination, extension=extension, settings=settings)
        track = repo.add_track(
            ctx.db, session_id=session_id, role="upload", position=0, sample_rate=SAMPLE_RATE
        )
        wav = ctx.storage.wav_path(session_id, track["id"])
        decoded = await asyncio.to_thread(decode_to_wav16k, destination, wav, settings)
        if decoded.duration_ms <= 0:
            raise DecodeError("Audio enthält keine Samples.")
        repo.update_track(
            ctx.db,
            track["id"],
            wav_path=ctx.storage.relative(wav),
            duration_ms=decoded.duration_ms,
        )
        repo.update_session(
            ctx.db,
            session_id,
            status="queued",
            stage_message="In Warteschlange ...",
            progress=1,
            duration_ms=decoded.duration_ms,
        )
        repo.add_event(
            ctx.db,
            session_id,
            f"Upload gespeichert ({decoded.decoder}, {decoded.duration_ms} ms).",
        )
        if auto_analyze and settings.auto_analyze_template:
            repo.add_event(ctx.db, session_id, "Auto-Analyse nach Transkription aktiv.")
    except HTTPException:
        repo.delete_session(ctx.db, session_id)
        ctx.storage.delete_session(session_id)
        raise
    except (DecodeError, ValueError) as exc:
        repo.delete_session(ctx.db, session_id)
        ctx.storage.delete_session(session_id)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    ctx.runner.start(session_id)
    return session_detail(request, session_id)


@router.get("/{session_id}")
async def get_session(request: Request, session_id: str) -> dict:
    _require_session(request, session_id)
    return session_detail(request, session_id)


@router.patch("/{session_id}")
async def patch_session(request: Request, session_id: str, payload: SessionPatch) -> dict:
    _require_session(request, session_id)
    repo.update_session(context(request).db, session_id, title=payload.title.strip())
    return session_detail(request, session_id)


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(request: Request, session_id: str) -> Response:
    _require_session(request, session_id)
    ctx = context(request)
    repo.delete_session(ctx.db, session_id)
    ctx.storage.delete_session(session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{session_id}/reprocess", status_code=status.HTTP_202_ACCEPTED)
async def reprocess(
    request: Request, session_id: str, payload: ReprocessRequest | None = None
) -> dict:
    session = _require_session(request, session_id)
    ctx = context(request)
    if session["status"] in ACTIVE_STATUSES:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Session wird bereits verarbeitet.")
    if payload is not None and payload.speakers is not None:
        repo.update_session(
            ctx.db, session_id, speaker_count=_clamp_speakers(payload.speakers)
        )
        repo.add_event(
            ctx.db,
            session_id,
            "Sprecher-Vorgabe geändert: "
            + ("automatisch." if payload.speakers == 0 else f"{payload.speakers} Sprecher."),
        )
    if payload is not None and payload.language is not None:
        normalized = normalize_language(payload.language)
        repo.update_session(ctx.db, session_id, language=normalized)
        repo.add_event(
            ctx.db,
            session_id,
            "Sprache geändert: "
            + (label(normalized) if normalized else "automatisch erkennen")
            + ".",
        )
    repo.delete_segments(ctx.db, session_id)
    repo.update_session(
        ctx.db,
        session_id,
        status="queued",
        stage_message="Erneute Verarbeitung eingeplant ...",
        error="",
        progress=1,
    )
    ctx.runner.start(session_id)
    return session_detail(request, session_id)


@router.get("/{session_id}/events")
async def get_events(request: Request, session_id: str) -> dict:
    _require_session(request, session_id)
    return {"events": repo.list_events(context(request).db, session_id)}


@router.get("/{session_id}/audio")
async def get_audio(
    request: Request, session_id: str, track: str | None = Query(None)
) -> FileResponse:
    """Audio der Session: Spur-ID oder ``mix`` (Standard, wenn mehrere Spuren existieren).

    Ohne ``track`` bekommt man bei getrennten Aufnahmen (Mikrofon + System) einen
    Mixdown, damit beim Abspielen beide Stimmen hörbar sind.
    """
    _require_session(request, session_id)
    ctx = context(request)
    rows = [
        row
        for row in repo.list_tracks(ctx.db, session_id)
        if row.get("wav_path") and ctx.storage.resolve(row["wav_path"]).is_file()
    ]
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Keine Audiodatei vorhanden.")

    wanted = (track or "").strip()
    if wanted and wanted not in {"mix", "all"}:
        row = next((item for item in rows if item["id"] == wanted), None)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Spur nicht gefunden.")
        path = ctx.storage.resolve(row["wav_path"])
    elif len(rows) == 1:
        path = ctx.storage.resolve(rows[0]["wav_path"])
    else:
        path = await asyncio.to_thread(_ensure_mix, ctx.storage, session_id, rows)

    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Audiodatei fehlt.")
    return FileResponse(path, media_type="audio/wav", filename=f"{session_id}.wav")


@router.get("/{session_id}/export")
async def export(request: Request, session_id: str, format: str = Query("markdown")) -> Response:
    session = _require_session(request, session_id)
    ctx = context(request)
    if format not in FORMATS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"Unbekanntes Format. Erlaubt: {', '.join(sorted(FORMATS))}",
        )
    payload, export_format = export_session(
        format,
        session,
        repo.list_segments(ctx.db, session_id),
        repo.list_clusters(ctx.db, session_id),
        repo.list_analyses(ctx.db, session_id),
    )
    safe_title = re.sub(r"[^A-Za-z0-9._-]+", "_", session.get("title") or "smemo")[:60] or "smemo"
    filename = f"{safe_title}.{export_format.extension}"
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"}
    return Response(content=payload, media_type=export_format.media_type, headers=headers)


@router.patch("/{session_id}/speakers/{cluster_id}")
async def patch_speaker(
    request: Request, session_id: str, cluster_id: str, payload: SpeakerPatch
) -> dict:
    """Sprecher umbenennen – optional Stimme für künftige Aufnahmen merken."""
    session = _require_session(request, session_id)
    ctx = context(request)
    cluster = repo.get_cluster(ctx.db, cluster_id)
    if cluster is None or cluster["session_id"] != session_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Sprecher nicht gefunden.")
    if payload.profile_id is not None:
        profile = repo.get_profile(ctx.db, payload.profile_id)
        if profile is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Voice-Profil unbekannt.")
        if profile.get("user_id") and profile.get("user_id") != session.get("user_id"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Voice-Profil gehört zu einer anderen Person.")

    label = payload.label.strip()[:80]
    profile_id = payload.profile_id
    if payload.remember and profile_id is None:
        existing_profile = (
            repo.get_profile(ctx.db, str(cluster["profile_id"])) if cluster.get("profile_id") else None
        )
        same_name = (
            existing_profile is not None
            and str(existing_profile["name"]).strip().lower() == label.lower()
        )
        if same_name:
            # Schon als Profil gemerkt und gleicher Name -> nichts neu mitteln.
            profile_id = str(existing_profile["id"])
        else:
            vector = None
            if cluster.get("embedding_path"):
                try:
                    vector = np.load(ctx.storage.resolve(cluster["embedding_path"]))
                except (OSError, ValueError):
                    vector = None
            if vector is not None:
                duration_ms = sum(
                    int(item.get("duration_ms") or 0)
                    for item in repo.list_clusters(ctx.db, session_id)
                    if item["cluster_key"] == cluster["cluster_key"]
                )
                profile = remember_voice(
                    ctx.db,
                    ctx.storage,
                    name=label,
                    vector=vector,
                    sample_seconds=duration_ms / 1000.0,
                    user_id=session.get("user_id"),
                )
                if profile is not None:
                    profile_id = str(profile["id"])
                    repo.add_event(
                        ctx.db,
                        session_id,
                        f"Stimme als Profil '{label}' gespeichert (gilt für künftige Aufnahmen).",
                    )
            else:
                repo.add_event(
                    ctx.db,
                    session_id,
                    "Stimme konnte nicht gemerkt werden (kein Embedding vorhanden).",
                    "warning",
                )

    repo.update_cluster(
        ctx.db,
        cluster_id,
        label=label,
        profile_id=profile_id,
    )
    return session_detail(request, session_id)


@router.patch("/{session_id}/segments/{segment_id}")
async def patch_segment(
    request: Request, session_id: str, segment_id: int, payload: SegmentPatch
) -> dict:
    """Ordnet einen einzelnen Abschnitt einer anderen Person zu."""
    _require_session(request, session_id)
    ctx = context(request)
    cluster = repo.get_cluster(ctx.db, payload.cluster_id)
    if cluster is None or cluster["session_id"] != session_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Sprecher nicht gefunden.")
    updated = repo.update_segment_speaker(
        ctx.db,
        session_id=session_id,
        segment_id=segment_id,
        speaker_key=cluster["cluster_key"],
        speaker_label=cluster["label"],
    )
    if not updated:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Abschnitt nicht gefunden.")
    return session_detail(request, session_id)


@router.post("/{session_id}/speakers/merge")
async def merge_speakers(request: Request, session_id: str, payload: SpeakerMerge) -> dict:
    """Führt zwei erkannte Sprecher zu einer Person zusammen (gleiche Stimme)."""
    session = _require_session(request, session_id)
    ctx = context(request)
    source = repo.get_cluster(ctx.db, payload.source_cluster_id)
    target = repo.get_cluster(ctx.db, payload.target_cluster_id)
    if source is None or target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Sprecher nicht gefunden.")
    if source["session_id"] != session_id or target["session_id"] != session_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Sprecher nicht gefunden.")
    if source["cluster_key"] == target["cluster_key"]:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Beide Sprecher sind identisch.")

    repo.merge_clusters(
        ctx.db,
        session_id=session_id,
        source_key=source["cluster_key"],
        target_key=target["cluster_key"],
        target_label=target["label"],
    )

    # Embeddings zusammenführen, damit die Person später wiedererkannt wird.
    vectors: list[np.ndarray] = []
    for candidate in (source, target):
        if not candidate.get("embedding_path"):
            continue
        try:
            vectors.append(np.load(ctx.storage.resolve(candidate["embedding_path"])))
        except (OSError, ValueError):
            continue
    if vectors:
        merged = np.mean(np.stack(vectors), axis=0)
        norm = float(np.linalg.norm(merged))
        if norm > 0:
            target_path = ctx.storage.cluster_embedding_path(session_id, target["cluster_key"])
            np.save(target_path, merged / norm)
            ctx.db.execute(
                "UPDATE speaker_clusters SET embedding_path = ? "
                "WHERE session_id = ? AND cluster_key = ?",
                (ctx.storage.relative(target_path), session_id, target["cluster_key"]),
            )
            if target.get("profile_id"):
                profile = repo.get_profile(ctx.db, target["profile_id"])
                if profile is not None:
                    remember_voice(
                        ctx.db,
                        ctx.storage,
                        name=profile["name"],
                        vector=merged / norm,
                        sample_seconds=float(profile.get("sample_seconds") or 0.0),
                        user_id=session.get("user_id"),
                    )

    repo.add_event(
        ctx.db,
        session_id,
        f"Sprecher '{source['label']}' wurde '{target['label']}' zugeordnet.",
    )
    return session_detail(request, session_id)


