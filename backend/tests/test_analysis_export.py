"""Dokument-Export von KI-Auswertungen (PDF, Word/DOCX, Markdown, TXT)."""

from __future__ import annotations

import io
import re
import time
import zipfile
from xml.etree import ElementTree as etree

import pytest

from app.exporters.documents import (
    DOCUMENT_FORMATS,
    analysis_docx,
    analysis_markdown,
    analysis_pdf,
    analysis_text,
    build_analysis_export,
    parse_markdown_blocks,
)

SESSION = {
    "id": "a" * 32,
    "title": "Wochenplanung & Review",
    "created_at": "2026-12-04T09:30:00",
    "duration_ms": 125_000,
}

ANALYSIS = {
    "id": "b" * 32,
    "session_id": "a" * 32,
    "title": "Zusammenfassung",
    "template_key": "summary",
    "provider": "ollama",
    "model": "llama3.1:8b",
    "status": "completed",
    "content": (
        "# Kurzfassung\n\n"
        "- Punkt **eins** mit Umlauten: äöüß\n"
        "- Punkt zwei (mit Klammern)\n\n"
        "## Entscheidungen\n\n"
        "| Thema | Person |\n|---|---|\n| Budget | Alex |\n\n"
        "1. Erster Schritt\n"
        "2. Zweiter Schritt\n"
    ),
}


def test_markdown_contains_metadata_and_content() -> None:
    text = analysis_markdown(SESSION, ANALYSIS)
    assert "Wochenplanung & Review" in text
    assert "Zusammenfassung" in text
    assert "äöüß" in text


def test_text_export_has_no_markdown_markers() -> None:
    text = analysis_text(SESSION, ANALYSIS)
    assert "**" not in text
    assert "ENTSCHEIDUNGEN" in text


def test_parse_markdown_blocks_handles_lists_and_tables() -> None:
    kinds = [block.kind for block in parse_markdown_blocks(ANALYSIS["content"])]
    assert "heading" in kinds
    assert "bullet" in kinds
    assert "number" in kinds


def test_docx_is_valid_zip_with_document_xml() -> None:
    payload = analysis_docx(SESSION, ANALYSIS)
    assert payload[:2] == b"PK"
    archive = zipfile.ZipFile(io.BytesIO(payload))
    names = set(archive.namelist())
    assert {"[Content_Types].xml", "word/document.xml", "word/styles.xml"}.issubset(names)
    document = archive.read("word/document.xml").decode("utf-8")
    assert "Wochenplanung &amp; Review" in document
    assert "äöüß" in document


def test_docx_parts_are_well_formed_xml() -> None:
    payload = analysis_docx(SESSION, ANALYSIS)
    archive = zipfile.ZipFile(io.BytesIO(payload))
    for name in (
        "[Content_Types].xml",
        "_rels/.rels",
        "word/document.xml",
        "word/_rels/document.xml.rels",
        "word/styles.xml",
    ):
        etree.fromstring(archive.read(name))


def test_pdf_has_correct_xref_offsets() -> None:
    payload = analysis_pdf(SESSION, ANALYSIS)
    assert payload.startswith(b"%PDF-1.4")
    assert payload.rstrip().endswith(b"%%EOF")
    match = re.search(rb"startxref\s+(\d+)", payload)
    assert match is not None
    startxref = int(match.group(1))
    assert payload[startxref : startxref + 4] == b"xref"
    lines = payload[startxref:].split(b"\n")[3:]
    offsets = [int(line[:10]) for line in lines if re.match(rb"\d{10} 00000 n", line)]
    assert offsets, "xref-Tabelle sollte Objekte enthalten"
    for offset in offsets:
        assert re.match(rb"\d+ 0 obj", payload[offset : offset + 20])


def test_pdf_encodes_umlauts_and_escapes_parentheses() -> None:
    payload = analysis_pdf(SESSION, ANALYSIS)
    assert "äöüß".encode("cp1252") in payload
    assert rb"\(mit" in payload
    assert rb"Klammern\)" in payload


def test_build_analysis_export_formats() -> None:
    for key, doc_format in DOCUMENT_FORMATS.items():
        payload, fmt = build_analysis_export(key, SESSION, ANALYSIS)
        assert payload
        assert fmt.extension == doc_format.extension
    with pytest.raises(KeyError):
        build_analysis_export("doc", SESSION, ANALYSIS)


# --- API --------------------------------------------------------------------
def _upload_and_wait(client, wav_bytes, wait_for) -> str:
    response = client.post(
        "/api/sessions",
        files={"file": ("auswertung.wav", wav_bytes(8.0), "audio/wav")},
        data={"title": "Export-Test"},
    )
    assert response.status_code == 201, response.text
    session_id = response.json()["session"]["id"]
    wait_for(client, session_id)
    return session_id


def _wait_analysis(client, analysis_id: str, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        last = client.get(f"/api/analyses/{analysis_id}").json()
        if last["status"] in {"completed", "failed"}:
            return last
        time.sleep(0.1)
    raise AssertionError(f"Auswertung wurde nicht fertig: {last}")


def test_export_endpoint_serves_pdf_docx_and_markdown(client, wav_bytes, wait_for) -> None:
    session_id = _upload_and_wait(client, wav_bytes, wait_for)
    created = client.post(
        f"/api/sessions/{session_id}/analyses",
        json={"template_key": "summary", "provider": "mock"},
    )
    assert created.status_code == 202, created.text
    analysis = created.json()
    finished = _wait_analysis(client, analysis["id"])
    assert finished["status"] == "completed", finished.get("error")

    base = f"/api/sessions/{session_id}/analyses/{analysis['id']}/export"
    pdf = client.get(base + "?format=pdf")
    assert pdf.status_code == 200, pdf.text
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert "attachment" in pdf.headers["content-disposition"]

    docx = client.get(base + "?format=docx")
    assert docx.status_code == 200, docx.text
    assert docx.content[:2] == b"PK"
    assert "wordprocessingml" in docx.headers["content-type"]

    markdown = client.get(base + "?format=markdown")
    assert markdown.status_code == 200
    assert "Mock-Analyse" in markdown.text

    assert client.get(base + "?format=doc").status_code == 400
    assert client.get(f"/api/sessions/{session_id}/analyses/{'f' * 32}/export").status_code == 404
    foreign = client.get(f"/api/sessions/{'b' * 32}/analyses/{analysis['id']}/export")
    assert foreign.status_code == 404


def test_session_page_offers_transcript_tools_and_exports(client) -> None:
    """Seite enthält Suche/Einklappen; Skript kennt die Export-Endpunkte."""
    page = client.get("/sessions/" + "a" * 32)
    assert page.status_code == 200
    assert 'id="transcript-search"' in page.text
    assert 'id="transcript-toggle"' in page.text
    assert 'data-format="pdf"' in page.text
    assert "Transkript als PDF" in page.text
    assert "/static/page-session.js" in page.text

    script = client.get("/static/page-session.js")
    assert script.status_code == 200
    assert "export?format=" in script.text
    assert "transcript-search" in script.text
