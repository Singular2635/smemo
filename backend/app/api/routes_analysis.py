"""LLM-Auswertungen, Prompt-Templates und Ollama-Diagnose."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from .. import repository as repo
from ..llm import is_local_llm_url
from ..prompts import load_prompts
from .deps import context
from .routes_sessions import _require_session

router = APIRouter(prefix="/api", tags=["analysis"])


class AnalysisCreate(BaseModel):
    template_key: str = Field(min_length=1, max_length=64)
    model: str | None = Field(default=None, max_length=120)


class PromptCreate(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,39}$")
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=300)
    body: str = Field(min_length=10, max_length=20_000)


@router.post("/sessions/{session_id}/analyses", status_code=status.HTTP_202_ACCEPTED)
async def create_analysis(request: Request, session_id: str, payload: AnalysisCreate) -> dict:
    _require_session(request, session_id)
    ctx = context(request)
    allowed, reason = is_local_llm_url(
        ctx.settings.ollama_base_url, allow_remote=ctx.settings.allow_remote_llm
    )
    if not allowed:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=reason)
    try:
        return await ctx.analysis.create(
            session_id, payload.template_key, model=payload.model or None
        )
    except KeyError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/sessions/{session_id}/analyses")
async def list_analyses(request: Request, session_id: str) -> dict:
    _require_session(request, session_id)
    return {"analyses": repo.list_analyses(context(request).db, session_id)}


@router.get("/analyses/{analysis_id}")
async def get_analysis(request: Request, analysis_id: str) -> dict:
    analysis = repo.get_analysis(context(request).db, analysis_id)
    if analysis is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Auswertung nicht gefunden.")
    return analysis


@router.delete("/analyses/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_analysis(request: Request, analysis_id: str) -> Response:
    if repo.get_analysis(context(request).db, analysis_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Auswertung nicht gefunden.")
    repo.delete_analysis(context(request).db, analysis_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/prompts")
async def list_prompts(request: Request) -> dict:
    templates = load_prompts(context(request).db)
    return {
        "prompts": [
            {
                "key": template.key,
                "title": template.title,
                "description": template.description,
                "source": template.source,
            }
            for template in templates.values()
        ]
    }


@router.post("/prompts", status_code=status.HTTP_201_CREATED)
async def create_prompt(request: Request, payload: PromptCreate) -> dict:
    ctx = context(request)
    if "{{transcript}}" not in payload.body:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Der Prompt muss den Platzhalter {{transcript}} enthalten.",
        )
    repo.create_custom_prompt(
        ctx.db,
        key=payload.key,
        title=payload.title,
        description=payload.description,
        body=payload.body,
    )
    return {"key": payload.key, "title": payload.title, "source": "custom"}


@router.delete("/prompts/{key}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_prompt(request: Request, key: str) -> Response:
    ctx = context(request)
    custom = {item["key"] for item in repo.list_custom_prompts(ctx.db)}
    if key not in custom:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Nur benutzerdefinierte Prompts können gelöscht werden.",
        )
    repo.delete_custom_prompt(ctx.db, key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/ollama/models")
async def ollama_models(request: Request) -> dict:
    ctx = context(request)
    health = await ctx.llm.health()
    return {
        "backend": ctx.llm.name,
        "available": health.available,
        "detail": health.detail,
        "models": health.models,
        "active_model": health.active_model,
    }
