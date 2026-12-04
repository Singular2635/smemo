"""FastAPI-Wiring: ein Ort für App-Zustand und Dependency-Zugriff."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from ..config import Settings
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


def context(request: Request) -> AppContext:
    return request.app.state.context
