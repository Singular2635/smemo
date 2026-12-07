"""LLM-Auswertungen, Prompt-Templates und Ollama-Diagnose."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from .. import repository as repo
from ..llm import LLMError, is_local_llm_url
from ..prompts import load_prompts, parse_categories
from .deps import context
from .routes_sessions import _require_session

router = APIRouter(prefix="/api", tags=["analysis"])


class AnalysisCreate(BaseModel):
    template_key: str = Field(min_length=1, max_length=64)
    model: str | None = Field(default=None, max_length=120)
    provider: str | None = Field(default=None, max_length=40)


class PromptCreate(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,39}$")
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=300)
    body: str = Field(min_length=10, max_length=20_000)
    provider: str = Field(default="", max_length=40)
    model: str = Field(default="", max_length=120)
    categories: str = Field(default="", max_length=1000)


@router.post("/sessions/{session_id}/analyses", status_code=status.HTTP_202_ACCEPTED)
async def create_analysis(request: Request, session_id: str, payload: AnalysisCreate) -> dict:
    _require_session(request, session_id)
    ctx = context(request)
    try:
        return await ctx.analysis.create(
            session_id,
            payload.template_key,
            model=payload.model or None,
            provider=payload.provider or None,
        )
    except KeyError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except LLMError as exc:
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
                "provider": template.provider,
                "model": template.model,
                "categories": list(template.categories),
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
    provider = payload.provider.strip()
    if provider and provider not in ctx.llm.provider_names():
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"Unbekannter Provider '{provider}'. Verfügbar: {', '.join(ctx.llm.provider_names())}",
        )
    repo.create_custom_prompt(
        ctx.db,
        key=payload.key,
        title=payload.title,
        description=payload.description,
        body=payload.body,
        provider=provider,
        model=payload.model.strip(),
        categories=",".join(parse_categories(payload.categories)),
    )
    return {
        "key": payload.key,
        "title": payload.title,
        "source": "custom",
        "provider": provider,
        "model": payload.model,
        "categories": list(parse_categories(payload.categories)),
    }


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


# --- LLM-Provider und Modelle -----------------------------------------------
@router.get("/llm/providers")
async def llm_providers(request: Request) -> dict:
    """Verfügbare Provider inkl. Modellen und Stärke-Einordnung."""
    ctx = context(request)
    health = await ctx.llm.health_all()
    providers = []
    for name in ctx.llm.provider_names():
        info = ctx.llm.info(name)
        status = health.get(name)
        models = await ctx.llm.models(name)
        providers.append(
            {
                **info.as_dict(),
                "available": bool(status.available) if status else False,
                "detail": status.detail if status else "",
                "models": models,
            }
        )
    return {"default_provider": ctx.llm.default_provider, "providers": providers}


@router.get("/llm/models")
async def llm_models(request: Request, provider: str | None = None) -> dict:
    ctx = context(request)
    try:
        models = await ctx.llm.models(provider)
        info = ctx.llm.info(provider)
    except LLMError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"provider": info.name, "type": info.type, "models": models}


@router.get("/ollama/models")
async def ollama_models(request: Request) -> dict:
    """Kompatibilitäts-Endpunkt: Status des Standard-Providers."""
    ctx = context(request)
    health = await ctx.llm.health(None)
    info = ctx.llm.info(None)
    return {
        "backend": health.name,
        "provider": info.name,
        "available": health.available,
        "detail": health.detail,
        "models": health.models,
        "active_model": health.active_model or info.default_model,
    }
