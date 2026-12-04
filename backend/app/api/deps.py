"""FastAPI-Wiring: ein Ort für App-Zustand und Dependency-Zugriff."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, Request, status

from ..auth import ROLE_ADMIN, AuthService
from ..config import Settings
from ..crypto import Keyring
from ..db import Database
from ..engines import Engines
from ..llm import LLMRouter
from ..pipeline import AnalysisService, LiveTranscriber, PipelineRunner, PipelineWorker
from ..storage import Storage


@dataclass(slots=True)
class AppContext:
    settings: Settings
    storage: Storage
    db: Database
    engines: Engines
    llm: LLMRouter
    analysis: AnalysisService
    runner: PipelineRunner
    live: LiveTranscriber
    worker: PipelineWorker
    keyring: Keyring
    auth: AuthService


def context(request: Request) -> AppContext:
    return request.app.state.context


def current_user(request: Request) -> dict[str, Any] | None:
    """Angemeldeter Benutzer (von ``require_token`` gesetzt) oder ``None``."""
    return getattr(request.state, "user", None)


def is_admin(user: dict[str, Any] | None) -> bool:
    return bool(user) and str(user.get("role")) == ROLE_ADMIN


def can_access_session(request: Request, session: dict[str, Any]) -> bool:
    """Mandantentrennung: Benutzer sehen nur eigene Sessions, Admin alles."""
    user = current_user(request)
    if user is None or is_admin(user):
        return True
    return str(session.get("user_id") or "") == str(user.get("id") or "")


def session_owner_id(request: Request) -> str | None:
    """Benutzer-ID für neue Sessions (``None`` = Altbetrieb ohne Konten)."""
    user = current_user(request)
    if user is None:
        return None
    return str(user.get("id")) if user.get("id") else None


async def require_admin(request: Request) -> None:
    """Dependency für Admin-Endpunkte (läuft nach ``require_token``)."""
    if not is_admin(current_user(request)):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Nur für Administratoren.",
        )


async def require_admin_in_multi_user(request: Request) -> None:
    """Admin-Pflicht nur im Mehrbenutzer-Betrieb.

    Im Altbetrieb (``multi_user=false``) gibt es keine Rollen – dort bleibt der
    Zugang wie bisher über den API-Token geschützt (z. B. für Tests/CLI).
    """
    settings = context(request).settings
    if settings.multi_user and not is_admin(current_user(request)):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Nur für Administratoren.",
        )
