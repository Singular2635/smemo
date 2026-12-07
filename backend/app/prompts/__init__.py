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
    provider: str = ""
    model: str = ""
    categories: tuple[str, ...] = ()


def parse_categories(value: str) -> tuple[str, ...]:
    """Kategorien aus ``a, b; c`` oder Zeilenlisten lesen."""
    raw = (value or "").replace("\n", ",").replace(";", ",")
    items = [item.strip() for item in raw.split(",")]
    return tuple(item for item in items if item)


def _parse_prompt_file(path: Path) -> PromptTemplate | None:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    title = path.stem
    description = ""
    provider = ""
    model = ""
    categories: tuple[str, ...] = ()
    body = text
    if text.lstrip().startswith("---"):
        lines = text.splitlines()
        header_end = None
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                header_end = index
                break
        if header_end is not None:
            # Mehrzeilige Kategorien ("categories:" gefolgt von "- Punkt") unterstützen
            pending_list = False
            for line in lines[1:header_end]:
                stripped = line.strip()
                if pending_list and stripped.startswith("-"):
                    categories = categories + (stripped[1:].strip(),)
                    continue
                pending_list = False
                if ":" not in line:
                    continue
                key, value = line.split(":", 1)
                key = key.strip().lower()
                value = value.strip()
                if key == "title":
                    title = value or title
                elif key == "description":
                    description = value
                elif key == "provider":
                    provider = value
                elif key == "model":
                    model = value
                elif key == "categories":
                    if value:
                        categories = parse_categories(value)
                    else:
                        pending_list = True
            body = "\n".join(lines[header_end + 1 :]).strip()
    if not body.strip():
        return None
    return PromptTemplate(
        key=path.stem,
        title=title,
        description=description,
        body=body.strip(),
        source="builtin",
        provider=provider,
        model=model,
        categories=tuple(item for item in categories if item),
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
            provider=str(row.get("provider") or ""),
            model=str(row.get("model") or ""),
            categories=parse_categories(str(row.get("categories") or "")),
        )
    return templates


def load_prompts(db: Database | None = None) -> dict[str, PromptTemplate]:
    """Alle Templates; benutzerdefinierte überschreiben Builtins mit gleichem Key."""
    templates = load_builtin_prompts()
    if db is not None:
        templates.update(load_custom_prompts(db))
    return templates


def _category_block(categories: tuple[str, ...]) -> str:
    return "\n".join(f"- {item}" for item in categories)


def render_prompt(template: PromptTemplate, context: dict[str, Any]) -> str:
    """Setzt Platzhalter ein und erzwingt ggf. die gewünschten Kategorien.

    Enthält das Template ``{{categories}}``, wird dort die Liste eingesetzt.
    Fehlt der Platzhalter, aber es sind Kategorien definiert, wird eine
    verbindliche Abschnittsliste angehängt.
    """
    values = dict(context)
    if template.categories:
        values["categories"] = _category_block(template.categories)
    body = template.body
    for key, value in values.items():
        body = body.replace("{{" + key + "}}", str(value))
    if template.categories and "{{categories}}" not in template.body:
        body = (
            body.rstrip()
            + "\n\nVerwende genau diese Abschnitte in dieser Reihenfolge "
            "(keine zusätzlichen):\n"
            + _category_block(template.categories)
            + "\n"
        )
    return body


__all__ = [
    "PROMPT_DIR",
    "PromptTemplate",
    "load_builtin_prompts",
    "load_custom_prompts",
    "load_prompts",
    "render_prompt",
]
