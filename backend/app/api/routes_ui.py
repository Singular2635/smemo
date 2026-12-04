"""Server-gerenderte UI-Seiten.

Die Seiten enthalten bewusst **keine** Daten – alles wird per ``/api/*`` geladen.
Damit funktioniert die Token-Auth sauber über Cookie/Header und es gibt kein
serverseitiges Caching von Transkripten im HTML.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from ..config import __version__ as app_version
from ..storage import is_valid_session_id
from .deps import context

router = APIRouter(tags=["ui"])


def _templates(request: Request) -> Jinja2Templates:
    return request.app.state.templates


def _base_context(request: Request, page: str, **extra: object) -> dict:
    ctx = context(request)
    return {
        "request": request,
        "page": page,
        "app_name": "Smemo",
        "app_version": app_version,
        "token_required": ctx.settings.token_required,
        "mock_pipeline": ctx.settings.mock_pipeline,
        **extra,
    }


def _render(request: Request, template: str, page: str, **extra: object) -> HTMLResponse:
    return _templates(request).TemplateResponse(
        request=request, name=template, context=_base_context(request, page, **extra)
    )


@router.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    return _render(request, "index.html", "index")


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request) -> HTMLResponse:
    return _render(request, "settings.html", "settings")


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request) -> HTMLResponse:
    return _render(request, "login.html", "login")


@router.get("/users", response_class=HTMLResponse)
async def account_page(request: Request) -> HTMLResponse:
    """Konto-Seite: Passwort ändern; für Admins zusätzlich die Benutzerverwaltung."""
    return _render(request, "users.html", "users")


@router.get("/sessions/{session_id}", response_class=HTMLResponse)
async def session_page(request: Request, session_id: str) -> HTMLResponse:
    if not is_valid_session_id(session_id):
        raise HTTPException(status_code=404, detail="Session nicht gefunden.")
    return _render(request, "session.html", "session", session_id=session_id)
