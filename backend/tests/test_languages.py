"""Tests für Spracherkennung und Schweizerdeutsch-Heuristik (ohne Modelle)."""

from __future__ import annotations

from app.languages import (
    SWISS_PROMPT,
    build_report,
    describe_report,
    dialect_markers,
    dialect_score,
    initial_prompt,
    label,
    normalize_language,
    whisper_language,
)

SWISS_TEXT = (
    "Grüezi, mir händ hüt öppis Bsunderes beredet. Das isch nöd eifach gsi, "
    "chunnt scho guet, oder?"
)
GERMAN_TEXT = (
    "Guten Tag, wir haben heute über etwas Besonderes gesprochen. Das war nicht "
    "einfach, aber es kommt schon gut."
)


def test_normalize_language_aliases() -> None:
    assert normalize_language("") == ""
    assert normalize_language("auto") == ""
    assert normalize_language("automatisch") == ""
    assert normalize_language("de") == "de"
    assert normalize_language("DE") == "de"
    assert normalize_language("de-ch") == "gsw"
    assert normalize_language("de_ch") == "gsw"
    assert normalize_language("Schweizerdeutsch") == "gsw"
    assert normalize_language("schwiizerdütsch") == "gsw"
    assert normalize_language("Swiss German") == "gsw"
    assert normalize_language("en") == "en"
    assert normalize_language("xyz") == ""
    assert label("gsw") == "Schweizerdeutsch"
    assert label("") == "automatisch"


def test_whisper_mapping_and_prompt() -> None:
    assert whisper_language("gsw") == "de"
    assert whisper_language("de") == "de"
    assert whisper_language("") is None
    assert initial_prompt("gsw") == SWISS_PROMPT
    assert initial_prompt("de") is None


def test_dialect_detection_separates_swiss_and_german() -> None:
    swiss = dialect_score(SWISS_TEXT)
    german = dialect_score(GERMAN_TEXT)
    assert swiss >= 0.5
    assert german <= 0.1
    assert "grüezi" in dialect_markers(SWISS_TEXT)
    assert dialect_markers(GERMAN_TEXT) == []


def test_report_marks_swiss_german_from_text() -> None:
    report = build_report(
        requested="",
        probabilities={"de": 0.86, "en": 0.04},
        texts=[SWISS_TEXT],
        tracks={"system": {"de": 0.86}},
    )
    assert report["resolved"] == "gsw"
    assert report["label"] == "Schweizerdeutsch"
    assert report["dialect"]["swiss"] is True
    assert report["whisper_language"] == "de"
    assert report["languages"][0]["code"] == "de"
    assert report["tracks"]["system"]["de"] == 0.86


def test_report_keeps_other_languages() -> None:
    report = build_report(
        requested="en",
        probabilities={"en": 0.95, "de": 0.03},
        texts=["This is a plain english sentence about a meeting today."],
    )
    assert report["resolved"] == "en"
    assert report["label"] == "Englisch"
    assert report["dialect"]["swiss"] is False
    assert report["whisper_language"] == "en"


def test_report_explicit_swiss_without_markers() -> None:
    report = build_report(requested="gsw", probabilities={"de": 0.7}, texts=[GERMAN_TEXT])
    assert report["resolved"] == "gsw"
    assert report["dialect"]["swiss"] is False


def test_report_without_any_detection() -> None:
    report = build_report(requested="", probabilities={}, texts=[])
    assert report["resolved"] == ""
    assert report["label"] == "unbekannt"
    assert describe_report(report) == "unbekannt"


def test_describe_report_lists_languages() -> None:
    report = build_report(
        requested="gsw",
        probabilities={"de": 0.9, "en": 0.05},
        texts=[SWISS_TEXT],
    )
    text = describe_report(report)
    assert "Schweizerdeutsch" in text
    assert "Deutsch 90" in text
