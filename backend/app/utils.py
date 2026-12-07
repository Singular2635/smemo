"""Kleine gemeinsame Helfer (Zeit, Formatierung)."""

from __future__ import annotations

from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def utcnow_iso() -> str:
    return utcnow().isoformat(timespec="seconds")


def ms_to_timestamp(ms: int | float) -> str:
    """Millisekunden -> ``HH:MM:SS`` (für Transkripte/Exporte)."""
    total = max(0, int(round(ms / 1000)))
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def ms_to_srt_timestamp(ms: int | float) -> str:
    """Millisekunden -> ``HH:MM:SS,mmm`` (SRT)."""
    total_ms = max(0, int(round(ms)))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def human_duration(ms: int | float) -> str:
    total = max(0, int(round(ms / 1000)))
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours} h {minutes:02d} min"
    if minutes:
        return f"{minutes} min {seconds:02d} s"
    return f"{seconds} s"
