"""Prompt-Templates: eingebaute Dateien (``*.md``) + benutzerdefinierte aus der DB.

Format einer Builtin-Datei::

    ---
    title: Zusammenfassung
    description: Kurzfassung des Gesprächs
    ---
    Prompttext mit {{transcript}}, {{title}}, {{date}}, {{duration}},
    {{participants}} und {{language}}.

Neue Auswertung ergänzen = neue ``.md``-Datei in diesen Ordner legen (wird beim
nächsten Start automatisch erkannt).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..db import Database

PROMPT_DIR = Path(__file__).parent


@dataclass(slots=True, frozen=True)
class PromptTemplate:
    key: str
    title: str
    description: str
    body: str
    source: str = "builtin"


def _parse_prompt_file(path: Path) -> PromptTemplate | None:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    title = path.stem
    description = ""
    body = text
    if text.lstrip().startswith("---"):
        lines = text.splitlines()
        header_end = None
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                header_end = index
                break
        if header_end is not None:
            for line in lines[1:header_end]:
                if ":" not in line:
                    continue
                key, value = line.split(":", 1)
                key = key.strip().lower()
                value = value.strip()
                if key == "title":
                    title = value or title
                elif key == "description":
                    description = value
            body = "\n".join(lines[header_end + 1 :]).strip()
    if not body.strip():
        return None
    return PromptTemplate(
        key=path.stem,
        title=title,
        description=description,
        body=body.strip(),
        source="builtin",
    )


def load_builtin_prompts(directory: Path | None = None) -> dict[str, PromptTemplate]:
    base = directory or PROMPT_DIR
    templates: dict[str, PromptTemplate] = {}
    for path in sorted(base.glob("*.md")):
        template = _parse_prompt_file(path)
        if template is not None:
            templates[template.key] = template
    return templates


def load_custom_prompts(db: Database) -> dict[str, PromptTemplate]:
    from .. import repository

    templates: dict[str, PromptTemplate] = {}
    for row in repository.list_custom_prompts(db):
        body = (row.get("body") or "").strip()
        if not body:
            continue
        templates[str(row["key"])] = PromptTemplate(
            key=str(row["key"]),
            title=str(row["title"]),
            description=str(row.get("description") or ""),
            body=body,
            source="custom",
        )
    return templates


def load_prompts(db: Database | None = None) -> dict[str, PromptTemplate]:
    """Alle Templates; benutzerdefinierte überschreiben Builtins mit gleichem Key."""
    templates = load_builtin_prompts()
    if db is not None:
        templates.update(load_custom_prompts(db))
    return templates


def render_prompt(template: PromptTemplate, context: dict[str, Any]) -> str:
    body = template.body
    for key, value in context.items():
        body = body.replace("{{" + key + "}}", str(value))
    return body


__all__ = [
    "PROMPT_DIR",
    "PromptTemplate",
    "load_builtin_prompts",
    "load_custom_prompts",
    "load_prompts",
    "render_prompt",
]
