"""Einstellungen aus ``config.json`` (Präzedenz, Fehlerfälle)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.config import Settings, resolve_config_file


def _write(path: Path, payload: dict) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_config_file_is_loaded(tmp_path: Path, monkeypatch) -> None:
    config = _write(
        tmp_path / "config.json",
        {"whisper_model": "tiny", "ollama_temperature": 0.7, "mock_pipeline": True},
    )
    monkeypatch.setenv("SMEMO_CONFIG_FILE", str(config))

    settings = Settings()
    assert settings.whisper_model == "tiny"
    assert settings.ollama_temperature == pytest.approx(0.7)
    assert settings.mock_pipeline is True
    assert settings.config_file == config


def test_env_overrides_config_file(tmp_path: Path, monkeypatch) -> None:
    config = _write(tmp_path / "config.json", {"whisper_model": "tiny"})
    monkeypatch.setenv("SMEMO_CONFIG_FILE", str(config))
    monkeypatch.setenv("SMEMO_WHISPER_MODEL", "medium")

    assert Settings().whisper_model == "medium"


def test_empty_config_env_disables_file(tmp_path: Path, monkeypatch) -> None:
    _write(tmp_path / "config.json", {"whisper_model": "tiny"})
    monkeypatch.setenv("SMEMO_CONFIG_FILE", "")

    assert resolve_config_file() is None
    assert Settings().whisper_model == "small"


def test_smemo_prefixed_keys_are_accepted(tmp_path: Path, monkeypatch) -> None:
    config = _write(
        tmp_path / "config.json",
        {"SMEMO_WHISPER_MODEL": "base", "unbekannter_schluessel": 1},
    )
    monkeypatch.setenv("SMEMO_CONFIG_FILE", str(config))

    assert Settings().whisper_model == "base"


def test_broken_config_falls_back_to_defaults(tmp_path: Path, monkeypatch) -> None:
    config = tmp_path / "config.json"
    config.write_text("{ kaputt", encoding="utf-8")
    monkeypatch.setenv("SMEMO_CONFIG_FILE", str(config))

    assert Settings().whisper_model == "small"
