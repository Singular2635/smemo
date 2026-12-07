"""``.env``-Verwaltung: lesen, anlegen, Token erzeugen, Basis-URL bilden."""

from __future__ import annotations

import re
import secrets
from pathlib import Path

from .paths import project_root

_LINE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")
_TOKEN_ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def env_path() -> Path:
    return project_root() / ".env"


def example_path() -> Path:
    return project_root() / ".env.example"


def read_env(path: Path | None = None) -> dict[str, str]:
    """``KEY=WERT``-Datei lesen (Kommentare und Leerzeilen ignorieren)."""
    target = Path(path) if path is not None else env_path()
    settings: dict[str, str] = {}
    if not target.is_file():
        return settings
    for line in target.read_text(encoding="utf-8", errors="ignore").splitlines():
        match = _LINE.match(line)
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        settings[key] = value
    return settings


def write_env(settings: dict[str, str], path: Path | None = None) -> Path:
    """Einfache ``.env`` schreiben (Reihenfolge bleibt stabil)."""
    target = Path(path) if path is not None else env_path()
    lines = [f"{key}={value}" for key, value in settings.items()]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def generate_token(length: int = 48) -> str:
    return "".join(secrets.choice(_TOKEN_ALPHABET) for _ in range(max(16, length)))


def ensure_env(
    path: Path | None = None, example: Path | None = None
) -> tuple[dict[str, str], list[str]]:
    """``.env`` anlegen (aus ``.env.example``) und Token ergänzen.

    Rückgabe: ``(settings, meldungen)`` – Meldungen sind Klartext für das Protokoll.
    """
    target = Path(path) if path is not None else env_path()
    messages: list[str] = []
    if not target.is_file():
        source = Path(example) if example is not None else example_path()
        if source.is_file():
            target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
            messages.append(".env aus .env.example erstellt")
        else:
            target.write_text("", encoding="utf-8")
            messages.append(".env neu angelegt (.env.example fehlt)")

    settings = read_env(target)
    token = (settings.get("SMEMO_API_TOKEN") or "").strip()
    if not token:
        token = generate_token()
        settings["SMEMO_API_TOKEN"] = token
        _upsert_token(target, token)
        messages.append("Zufälliger API-Token erzeugt und in .env gespeichert")
    return settings, messages


def _upsert_token(path: Path, token: str) -> None:
    """Token-Zeile setzen oder ersetzen, ohne andere Zeilen zu verlieren."""
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    replaced = False
    for index, line in enumerate(lines):
        if line.strip().startswith("SMEMO_API_TOKEN"):
            lines[index] = f"SMEMO_API_TOKEN={token}"
            replaced = True
            break
    if not replaced:
        lines.append(f"SMEMO_API_TOKEN={token}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def base_url(settings: dict[str, str] | None = None) -> str:
    values = settings if settings is not None else read_env()
    port = (values.get("SMEMO_PORT") or "").strip() or "8080"
    return f"http://127.0.0.1:{port}"


def api_token(settings: dict[str, str] | None = None) -> str:
    values = settings if settings is not None else read_env()
    return (values.get("SMEMO_API_TOKEN") or "").strip()


def ollama_model(settings: dict[str, str] | None = None) -> str:
    values = settings if settings is not None else read_env()
    return (values.get("SMEMO_OLLAMA_MODEL") or "").strip() or "llama3.1:8b"
