"""Health, Systeminfo, Auth und Formatliste.

``public_router`` ist absichtlich ohne Token-Prüfung (Healthcheck, Login).
Alles andere hängt an der Token-Dependency aus ``main.py``.
"""

from __future__ import annotations

import asyncio
import secrets

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .. import repository as repo
from ..audio import ffmpeg_available
from ..config import __version__ as app_version
from ..exporters import FORMATS
from ..llm import is_local_llm_url
from ..security import TOKEN_COOKIE
from ..utils import utcnow_iso
from .deps import context

public_router = APIRouter(prefix="/api", tags=["system"])
router = APIRouter(prefix="/api", tags=["system"])


def _stt_threads(engine: object, default: int) -> int:
    """Tatsächliche STT-Threads (falls die Engine sie kennt) für die Diagnose."""
    getter = getattr(engine, "cpu_threads", None)
    if callable(getter):
        try:
            return int(getter())
        except (TypeError, ValueError):
            pass
    return int(default)


class LoginRequest(BaseModel):
    token: str = Field(min_length=1, max_length=256)


@public_router.get("/health")
async def health(request: Request) -> dict:
    """Minimaler Healthcheck (Docker/CLI). Ohne Token nur Status + Zeit."""
    ctx = context(request)
    payload: dict = {"status": "ok", "time": utcnow_iso()}
    if not ctx.settings.token_required:
        payload["engines"] = {
            kind: {"name": item.name, "available": item.available}
            for kind, item in ctx.engines.statuses().items()
        }
        payload["version"] = app_version
    return payload


@public_router.get("/auth/status")
async def auth_status(request: Request) -> dict:
    return {"token_required": context(request).settings.token_required}


@public_router.post("/auth/login")
async def login(request: Request, payload: LoginRequest) -> Response:
    settings = context(request).settings
    if not settings.token_required:
        return JSONResponse({"ok": True, "token_required": False})
    if not secrets.compare_digest(payload.token.strip(), settings.api_token):
        await asyncio.sleep(0.3)  # bremst Rate-Versuche
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Ungültiger Token.")
    response = JSONResponse({"ok": True, "token_required": True})
    response.set_cookie(
        TOKEN_COOKIE,
        settings.api_token,
        httponly=True,
        samesite="strict",
        max_age=12 * 60 * 60,
    )
    return response


@public_router.post("/auth/logout")
async def logout() -> Response:
    response = JSONResponse({"ok": True})
    response.delete_cookie(TOKEN_COOKIE)
    return response


@router.get("/system/info")
async def system_info(request: Request) -> dict:
    ctx = context(request)
    settings = ctx.settings
    statuses = ctx.engines.statuses()
    llm_health_map = await ctx.llm.health_all()
    default_provider = ctx.llm.default_provider
    llm_health = llm_health_map.get(default_provider) or await ctx.llm.health(None)
    default_info = ctx.llm.info(None)
    llm_allowed, llm_reason = is_local_llm_url(
        default_info.url or settings.ollama_base_url, allow_remote=settings.allow_remote_llm
    )
    return {
        "version": app_version,
        "config": {
            "host": settings.host,
            "port": settings.port,
            "token_required": settings.token_required,
            "mock_pipeline": settings.mock_pipeline,
            # Arbeits-Thread der Pipeline (Kerne/Priorität) – hilft bei Diagnose
            # „Web-UI reagiert während der Verarbeitung langsam“.
            "pipeline_worker": ctx.worker.describe(),
            "stt_threads": _stt_threads(ctx.engines.stt, settings.whisper_cpu_threads),
            "stt_engine": settings.stt_engine,
            "whisper_model": settings.whisper_model,
            "whisper_device": settings.whisper_device,
            "whisper_compute_type": settings.whisper_compute_type,
            "whisper_language": settings.whisper_language or "auto",
            "diarization_engine": settings.diarization_engine,
            "speaker_match_threshold": settings.speaker_match_threshold,
            "ollama_url": settings.ollama_base_url,
            "ollama_model": settings.ollama_model,
            "allow_remote_llm": settings.allow_remote_llm,
            "auto_analyze_template": settings.auto_analyze_template,
            "max_upload_mb": settings.max_upload_mb,
            "max_chunk_mb": settings.max_chunk_mb,
            "capture_session_ttl_minutes": settings.capture_session_ttl_minutes,
            "data_dir": str(settings.data_root),
            "models_dir": str(settings.models_root),
        },
        "engines": {
            kind: {"name": item.name, "available": item.available, "detail": item.detail}
            for kind, item in statuses.items()
        },
        "llm": {
            "backend": default_provider,
            "provider_type": ctx.llm.provider_type(default_provider),
            "available": llm_health.available,
            "detail": llm_health.detail,
            "models": llm_health.models,
            "active_model": llm_health.active_model or default_info.default_model,
            "providers": [
                {
                    **ctx.llm.info(name).as_dict(),
                    "available": bool(status.available),
                    "detail": status.detail,
                }
                for name, status in llm_health_map.items()
            ],
        },
        "llm_url_allowed": llm_allowed,
        "llm_url_reason": llm_reason,
        "ffmpeg_available": ffmpeg_available(settings),
        "profile_count": len(repo.list_profiles(ctx.db)),
        "formats": [
            {"key": item.key, "label": item.label, "extension": item.extension}
            for item in FORMATS.values()
        ],
    }


@router.get("/exports/formats")
async def export_formats() -> dict:
    return {
        "formats": [
            {"key": item.key, "label": item.label, "extension": item.extension}
            for item in FORMATS.values()
        ]
    }
