"""Tests für das Protokoll auf Platte (``launcher.log``)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from launcher import logbook as logbook_module  # noqa: E402
from launcher.logbook import Logbook  # noqa: E402


def test_writes_lines_with_timestamp(tmp_path: Path) -> None:
    book = Logbook(tmp_path / "launcher.log")
    book.write("Backend starten")
    book.write("  $ docker compose up -d")
    lines = (tmp_path / "launcher.log").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert lines[0].startswith("[") and "Backend starten" in lines[0]
    assert "docker compose up -d" in lines[1]


def test_empty_lines_are_skipped(tmp_path: Path) -> None:
    book = Logbook(tmp_path / "launcher.log")
    book.write("")
    book.write("   ")
    book.write("echt")
    assert (tmp_path / "launcher.log").read_text(encoding="utf-8").count("\n") == 1


def test_appends_across_instances(tmp_path: Path) -> None:
    path = tmp_path / "launcher.log"
    Logbook(path).write("erste Sitzung")
    Logbook(path).write("zweite Sitzung")
    text = path.read_text(encoding="utf-8")
    assert "erste Sitzung" in text and "zweite Sitzung" in text


def test_rotates_when_too_big(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "launcher.log"
    path.write_text("x" * 100, encoding="utf-8")
    monkeypatch.setattr(logbook_module, "MAX_BYTES", 10)
    Logbook(path)
    assert (tmp_path / "launcher.log.1").is_file()
    assert not path.exists() or path.stat().st_size == 0


def test_tail_returns_last_lines(tmp_path: Path) -> None:
    book = Logbook(tmp_path / "launcher.log")
    for index in range(5):
        book.write(f"Zeile {index}")
    assert book.tail(2) == book.tail(limit=2)
    assert "Zeile 4" in book.tail(2)[-1]


def test_missing_file_tail_is_empty(tmp_path: Path) -> None:
    assert Logbook(tmp_path / "nichts.log").tail(5) == []
