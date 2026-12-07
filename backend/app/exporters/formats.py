"""Export-Formate: Markdown, TXT, JSON, SRT und PDF.

Erweiterbar: neue Builder-Funktion schreiben und in ``EXPORTERS`` eintragen;
API/UI zeigen das Format automatisch an (``GET /api/exports/formats``).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..utils import human_duration, ms_to_srt_timestamp, ms_to_timestamp
from .documents import transcript_pdf


@dataclass(slots=True, frozen=True)
class ExportFormat:
    key: str
    label: str
    extension: str
    media_type: str


FORMATS: dict[str, ExportFormat] = {
    "markdown": ExportFormat("markdown", "Markdown", "md", "text/markdown; charset=utf-8"),
    "text": ExportFormat("text", "Klartext", "txt", "text/plain; charset=utf-8"),
    "pdf": ExportFormat("pdf", "PDF", "pdf", "application/pdf"),
    "json": ExportFormat("json", "JSON", "json", "application/json; charset=utf-8"),
    "srt": ExportFormat("srt", "Untertitel (SRT)", "srt", "application/x-subrip; charset=utf-8"),
}


def _participants(segments: list[dict[str, Any]]) -> str:
    labels: list[str] = []
    for segment in segments:
        label = segment.get("speaker_label") or ""
        if label and label not in labels:
            labels.append(label)
    return ", ".join(labels) if labels else "nicht erkannt"


def build_markdown(
    session: dict[str, Any],
    segments: list[dict[str, Any]],
    clusters: list[dict[str, Any]],
    analyses: list[dict[str, Any]],
) -> str:
    lines: list[str] = [f"# {session.get('title') or 'Aufnahme'}", ""]
    lines.append(f"- **Datum:** {(session.get('created_at') or '')[:19].replace('T', ' ')}")
    lines.append(f"- **Dauer:** {human_duration(session.get('duration_ms') or 0)}")
    lines.append(f"- **Quelle:** {session.get('source') or '-'}")
    if session.get("original_filename"):
        lines.append(f"- **Datei:** {session['original_filename']}")
    lines.append(
        f"- **Sprechertrennung:** {'aktiv' if session.get('diarization_used') else 'inaktiv'}"
    )
    lines.append(f"- **Teilnehmende:** {_participants(segments)}")
    lines.extend(["", "## Transkript", ""])
    for segment in segments:
        speaker = segment.get("speaker_label") or "Sprecher"
        lines.append(f"**[{ms_to_timestamp(segment['start_ms'])}] {speaker}:** {segment['text']}")
        lines.append("")
    if analyses:
        lines.extend(["## Auswertungen", ""])
        for analysis in analyses:
            lines.append(f"### {analysis.get('title') or analysis.get('template_key')}")
            lines.append("")
            lines.append(
                analysis.get("content") or f"_{analysis.get('error') or 'kein Inhalt'}_"
            )
            lines.append("")
    return "\n".join(lines).strip() + "\n"



def build_text(
    session: dict[str, Any],
    segments: list[dict[str, Any]],
    clusters: list[dict[str, Any]],
    analyses: list[dict[str, Any]],
) -> str:
    lines: list[str] = [
        f"{session.get('title') or 'Aufnahme'}",
        f"Datum: {(session.get('created_at') or '')[:19].replace('T', ' ')}",
        f"Dauer: {human_duration(session.get('duration_ms') or 0)}",
        f"Teilnehmende: {_participants(segments)}",
        "-" * 60,
        "",
    ]
    for segment in segments:
        speaker = segment.get("speaker_label") or "Sprecher"
        lines.append(f"[{ms_to_timestamp(segment['start_ms'])}] {speaker}: {segment['text']}")
    if analyses:
        lines.extend(["", "-" * 60, "", "AUSWERTUNGEN", ""])
        for analysis in analyses:
            lines.append(f"--- {analysis.get('title') or analysis.get('template_key')} ---")
            lines.append(analysis.get("content") or analysis.get("error") or "")
            lines.append("")
    return "\n".join(lines).strip() + "\n"


def build_json(
    session: dict[str, Any],
    segments: list[dict[str, Any]],
    clusters: list[dict[str, Any]],
    analyses: list[dict[str, Any]],
) -> str:
    payload = {
        "session": {
            key: session.get(key)
            for key in (
                "id",
                "title",
                "status",
                "source",
                "capture_source",
                "language",
                "duration_ms",
                "created_at",
                "completed_at",
                "diarization_used",
                "original_filename",
            )
        },
        "speakers": [
            {
                "cluster_key": cluster.get("cluster_key"),
                "label": cluster.get("label"),
                "track_id": cluster.get("track_id"),
                "profile_id": cluster.get("profile_id"),
                "segment_count": cluster.get("segment_count"),
                "duration_ms": cluster.get("duration_ms"),
            }
            for cluster in clusters
        ],
        "segments": [
            {
                "start_ms": segment.get("start_ms"),
                "end_ms": segment.get("end_ms"),
                "speaker": segment.get("speaker_label"),
                "speaker_key": segment.get("speaker_key"),
                "text": segment.get("text"),
            }
            for segment in segments
        ],
        "analyses": [
            {
                "title": analysis.get("title"),
                "template_key": analysis.get("template_key"),
                "model": analysis.get("model"),
                "status": analysis.get("status"),
                "content": analysis.get("content"),
            }
            for analysis in analyses
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_srt(
    session: dict[str, Any],
    segments: list[dict[str, Any]],
    clusters: list[dict[str, Any]],
    analyses: list[dict[str, Any]],
) -> str:
    blocks: list[str] = []
    for index, segment in enumerate(segments, start=1):
        speaker = segment.get("speaker_label") or "Sprecher"
        start = ms_to_srt_timestamp(segment["start_ms"])
        end = ms_to_srt_timestamp(max(segment["end_ms"], segment["start_ms"] + 400))
        blocks.append(f"{index}\n{start} --> {end}\n{speaker}: {segment['text']}\n")
    return "\n".join(blocks)


def build_pdf(
    session: dict[str, Any],
    segments: list[dict[str, Any]],
    clusters: list[dict[str, Any]],
    analyses: list[dict[str, Any]],
) -> bytes:
    """Aufnahme inkl. Transkript und Auswertungen als PDF (ohne Zusatzbibliothek)."""
    return transcript_pdf(session, segments, analyses)


EXPORTERS: dict[str, Callable[..., str | bytes]] = {
    "markdown": build_markdown,
    "text": build_text,
    "json": build_json,
    "srt": build_srt,
    "pdf": build_pdf,
}


def export_session(
    format_key: str,
    session: dict[str, Any],
    segments: list[dict[str, Any]],
    clusters: list[dict[str, Any]],
    analyses: list[dict[str, Any]],
) -> tuple[bytes, ExportFormat]:
    """Rendert eine Session in das gewünschte Format (Bytes + Metadaten)."""
    exporter = EXPORTERS.get(format_key)
    export_format = FORMATS.get(format_key)
    if exporter is None or export_format is None:
        raise KeyError(f"Unbekanntes Exportformat '{format_key}'.")
    content = exporter(session, segments, clusters, analyses)
    payload = content if isinstance(content, bytes) else content.encode("utf-8")
    return payload, export_format

