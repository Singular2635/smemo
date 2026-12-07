"""Doppelklick-Einstieg ``smemo.pyw``: Bootstrap, Fehlerdialog, pythonw-Wechsel."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import sys
from pathlib import Path

import pytest

ENTRY = Path(__file__).resolve().parents[2] / "smemo.pyw"


def _load_entry():
    loader = importlib.machinery.SourceFileLoader("smemo_entry", str(ENTRY))
    spec = importlib.util.spec_from_loader("smemo_entry", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


@pytest.fixture()
def entry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    module = _load_entry()
    monkeypatch.setattr(module, "ERROR_LOG", tmp_path / "launcher-error.log")
    monkeypatch.setattr(module, "_show_message", lambda _text: False)
    return module


def test_entry_file_exists_and_has_shebang() -> None:
    text = ENTRY.read_text(encoding="utf-8")
    assert text.startswith("#!/usr/bin/env python3")
    assert "launcher.app" in text


def test_reexec_is_skipped_for_console_and_check(entry, monkeypatch) -> None:
    monkeypatch.setenv("SMEMO_LAUNCHER_CONSOLE", "1")
    assert entry._reexec_without_console(["--check"]) is False
    if sys.platform != "win32":
        assert entry._reexec_without_console([]) is False


def test_fail_writes_log_and_returns_one(entry) -> None:
    code = entry._fail("Kaputt", detail="Traceback ...")
    assert code == 1
    assert "Kaputt" in entry.ERROR_LOG.read_text(encoding="utf-8")


def test_too_old_python_is_reported(entry, monkeypatch) -> None:
    monkeypatch.setattr(sys, "version_info", (3, 9, 0))
    assert entry.main([]) == 1
    assert "3.10" in entry.ERROR_LOG.read_text(encoding="utf-8")
