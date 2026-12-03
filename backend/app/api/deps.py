"""FastAPI-Wiring: ein Ort für App-Zustand und Dependency-Zugriff."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from ..config import Settings
from ..db import Database
from ..engines import Engines
from ..llm import LLMClient
from ..pipeline import AnalysisService, LiveTranscriber, PipelineRunner
from ..storage import Storage


@dataclass(slots=True)
class AppContext:
    settings: Settings
    storage: Storage
    db: Database
    engines: Engines
    llm: LLMClient
    analysis: AnalysisService
    runner: PipelineRunner
    live: LiveTranscriber


def context(request: Request) -> AppContext:
    return request.app.state.context
