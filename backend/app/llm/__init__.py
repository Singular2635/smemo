"""LLM-Anbindung (Ollama) inkl. Local-Only-Guard."""

from __future__ import annotations

from dataclasses import dataclass

from ..config import Settings
from .base import ChatMessage, LLMClient, LLMError, LLMStatus
from .guard import is_local_llm_url
from .mock import MockLLM
from .ollama import OllamaClient

LLM_ALIASES: dict[str, str] = {"ollama": "ollama", "mock": "mock"}


@dataclass(slots=True)
class LLMBundle:
    client: LLMClient
    status: LLMStatus | None = None


def build_llm(settings: Settings) -> LLMClient:
    key = (settings.llm_backend or "").strip().lower()
    if settings.mock_pipeline:
        return MockLLM()
    if key not in LLM_ALIASES:
        raise LLMError(
            f"Unbekanntes LLM-Backend '{settings.llm_backend}'. "
            f"Erlaubt: {', '.join(sorted(LLM_ALIASES))}."
        )
    return MockLLM() if key == "mock" else OllamaClient(settings)


__all__ = [
    "ChatMessage",
    "LLMClient",
    "LLMError",
    "LLMStatus",
    "OllamaClient",
    "MockLLM",
    "build_llm",
    "is_local_llm_url",
]
