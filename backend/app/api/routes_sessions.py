"""Session-Endpunkte: Upload, Liste, Detail, Export, Audio, Sprecher, Reprocess."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from .. import repository as repo
from ..audio import SAMPLE_RATE, decode_to_wav16k
from ..audio.decode import DecodeError
from ..exporters import FORMATS, export_session
from ..security import store_upload, validate_upload_name
from ..storage import is_valid_session_id
from .deps import context

router = APIRouter(prefix="/api/sessions", tags=["sessions"])

ACTIVE_STATUSES = {"queued", "preparing", "transcribing", "diarizing", "analyzing"}


class SessionPatch(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class SpeakerPatch(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    profile_id: str | None = None


def _require_session(request: Request, session_id: str) -> dict:
    if not is_valid_session_id(session_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Session nicht gefunden.")
    session = repo.get_session(context(request).db, session_id)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Session nicht gefunden.")
    return session


def session_detail(request: Request, session_id: str) -> dict:
    """Vollständiges Session-Paket für UI/Polling."""
    ctx = context(request)
    session = repo.get_session(ctx.db, session_id)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Session nicht gefunden.")
    include_partial = session["status"] == "capturing" or bool(session.get("live"))
    segments = repo.list_segments(ctx.db, session_id, include_partial=include_partial)
    tracks = repo.list_tracks(ctx.db, session_id)
    return {
        "session": session,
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
    return {"sessions": repo.list_sessions(context(request).db)}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_session(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(""),
    language: str = Form(""),
    auto_analyze: bool = Form(False),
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
        language=(language or "").strip() or settings.whisper_language,
        original_filename=display_name,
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
async def reprocess(request: Request, session_id: str) -> dict:
    session = _require_session(request, session_id)
    ctx = context(request)
    if session["status"] in ACTIVE_STATUSES:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Session wird bereits verarbeitet.")
    repo.delete_segments(ctx.db, session_id)
    repo.update_session(
        ctx.db,
        session_id,
        status="queued",
        stage_message="Erneute Verarbeitung eingeplant ...",
        error="",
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
    _require_session(request, session_id)
    ctx = context(request)
    candidates = [row for row in repo.list_tracks(ctx.db, session_id) if row.get("wav_path")]
    if track:
        candidates = [row for row in candidates if row["id"] == track]
    if not candidates:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Keine Audiodatei vorhanden.")
    path = ctx.storage.resolve(candidates[0]["wav_path"])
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
    _require_session(request, session_id)
    ctx = context(request)
    cluster = repo.get_cluster(ctx.db, cluster_id)
    if cluster is None or cluster["session_id"] != session_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Sprecher nicht gefunden.")
    if payload.profile_id is not None and repo.get_profile(ctx.db, payload.profile_id) is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Voice-Profil unbekannt.")
    repo.update_cluster(
        ctx.db,
        cluster_id,
        label=payload.label.strip()[:80],
        profile_id=payload.profile_id,
    )
    return session_detail(request, session_id)

