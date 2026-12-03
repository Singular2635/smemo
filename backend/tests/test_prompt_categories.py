"""Prompt-Templates: Kategorien, Provider/Modell-Vorgaben und Rendering."""

from __future__ import annotations

from app.prompts import PromptTemplate, load_builtin_prompts, parse_categories, render_prompt


def test_parse_categories_variants() -> None:
    assert parse_categories("A, B; C") == ("A", "B", "C")
    assert parse_categories("A\nB\n") == ("A", "B")
    assert parse_categories("") == ()


def test_frontmatter_with_categories_and_provider(tmp_path) -> None:
    path = tmp_path / "kategorien.md"
    path.write_text(
        "---\n"
        "title: Kategorien-Test\n"
        "description: Test\n"
        "provider: local\n"
        "model: llama3.1:8b\n"
        "categories:\n"
        "  - Kernaussagen\n"
        "  - Entscheidungen\n"
        "---\n"
        "Fasse zusammen:\n{{transcript}}\n\nAbschnitte:\n{{categories}}\n",
        encoding="utf-8",
    )

    templates = load_builtin_prompts(tmp_path)
    template = templates["kategorien"]
    assert template.provider == "local"
    assert template.model == "llama3.1:8b"
    assert template.categories == ("Kernaussagen", "Entscheidungen")

    rendered = render_prompt(template, {"transcript": "Hallo Welt"})
    assert "Hallo Welt" in rendered
    assert "- Kernaussagen" in rendered
    assert "- Entscheidungen" in rendered


def test_render_appends_categories_without_placeholder() -> None:
    template = PromptTemplate(
        key="eigen",
        title="Eigene Kategorien",
        description="",
        body="Fasse das Gespräch zusammen:\n{{transcript}}",
        categories=("Risiken", "Nächste Schritte"),
    )

    rendered = render_prompt(template, {"transcript": "Inhalt"})

    assert "Inhalt" in rendered
    assert "Verwende genau diese Abschnitte" in rendered
    assert "- Risiken" in rendered
    assert "- Nächste Schritte" in rendered


def test_render_without_categories_is_unchanged() -> None:
    template = PromptTemplate(key="k", title="t", description="", body="Nur {{transcript}}")
    assert render_prompt(template, {"transcript": "X"}) == "Nur X"
