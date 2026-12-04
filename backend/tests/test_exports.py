"""Exportformate (reine Funktionen, ohne Server)."""

from __future__ import annotations

import json

import pytest

from app.exporters import FORMATS, export_session

SESSION = {
    "id": "abc",
    "title": "Projekt Kickoff",
    "status": "completed",
    "source": "upload",
    "capture_source": "",
    "language": "de",
    "duration_ms": 125_000,
    "created_at": "2025-01-02T10:00:00+00:00",
    "completed_at": "2025-01-02T10:05:00+00:00",
    "diarization_used": 1,
    "original_filename": "kickoff.m4a",
}

SEGMENTS = [
    {
        "start_ms": 0,
        "end_ms": 4200,
        "text": "Willkommen zum Kickoff.",
        "speaker_key": "S1",
        "speaker_label": "Alex",
    },
    {
        "start_ms": 4200,
        "end_ms": 9000,
        "text": "Wir starten mit dem Scope.",
        "speaker_key": "S2",
        "speaker_label": "Sam",
    },
]

CLUSTERS = [
    {"cluster_key": "S1", "label": "Alex", "track_id": "t1", "profile_id": None,
     "segment_count": 1, "duration_ms": 4200},
    {"cluster_key": "S2", "label": "Sam", "track_id": "t1", "profile_id": None,
     "segment_count": 1, "duration_ms": 4800},
]

ANALYSES = [
    {"template_key": "summary", "title": "Zusammenfassung", "model": "llama3",
     "status": "completed", "content": "## Kernaussagen\n- Scope besprochen."},
]


def test_markdown_contains_transcript_and_analyses() -> None:
    payload, export_format = export_session("markdown", SESSION, SEGMENTS, CLUSTERS, ANALYSES)
    text = payload.decode("utf-8")
    assert export_format.extension == "md"
    assert "# Projekt Kickoff" in text
    assert "**[00:00] Alex:** Willkommen zum Kickoff." in text
    assert "## Auswertungen" in text
    assert "Kernaussagen" in text


def test_text_export() -> None:
    payload, _ = export_session("text", SESSION, SEGMENTS, CLUSTERS, ANALYSES)
    text = payload.decode("utf-8")
    assert "[00:00] Alex: Willkommen zum Kickoff." in text
    assert "AUSWERTUNGEN" in text


def test_json_export_is_valid_and_complete() -> None:
    payload, export_format = export_session("json", SESSION, SEGMENTS, CLUSTERS, ANALYSES)
    assert export_format.media_type.startswith("application/json")
    data = json.loads(payload)
    assert data["session"]["id"] == "abc"
    assert len(data["segments"]) == 2
    assert data["speakers"][0]["label"] == "Alex"


def test_srt_export_uses_srt_timestamps() -> None:
    payload, _ = export_session("srt", SESSION, SEGMENTS, CLUSTERS, ANALYSES)
    text = payload.decode("utf-8")
    assert "1\n00:00:00,000 --> 00:00:04,200" in text
    assert "Alex: Willkommen zum Kickoff." in text


def test_pdf_export_contains_transcript_and_analyses() -> None:
    payload, export_format = export_session("pdf", SESSION, SEGMENTS, CLUSTERS, ANALYSES)
    assert export_format.extension == "pdf"
    assert export_format.media_type == "application/pdf"
    assert payload.startswith(b"%PDF-1.4")
    assert payload.rstrip().endswith(b"%%EOF")
    assert b"/Type /Catalog" in payload
    assert b"Willkommen zum Kickoff." in payload
    assert b"Zusammenfassung" in payload


def test_pdf_export_encodes_umlauts_and_escapes_parentheses() -> None:
    segments = [dict(SEGMENTS[0], text="Grüße aus Zürich (Test)")]
    payload, _ = export_session("pdf", SESSION, segments, CLUSTERS, [])
    assert "Grüße aus Zürich".encode("cp1252") in payload
    assert rb"\(Test\)" in payload


def test_unknown_format_raises() -> None:
    with pytest.raises(KeyError):
        export_session("docx", SESSION, SEGMENTS, CLUSTERS, ANALYSES)


def test_all_formats_registered() -> None:
    assert set(FORMATS) == {"markdown", "text", "json", "srt", "pdf"}
