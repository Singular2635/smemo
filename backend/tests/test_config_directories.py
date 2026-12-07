"""Datenordner: Rechteprobleme verständlich melden (Bind-Mounts).

Der Container läuft als eigener Benutzer, ``./data`` und ``./models`` gehören
aber dem Host-Benutzer. Ohne klare Meldung endet der Start nur mit einem
Traceback und „Permission denied“.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config import Settings, describe_directory_problem


def test_ensure_directories_creates_folders(settings: Settings) -> None:
    settings.ensure_directories()
    assert settings.data_root.is_dir()
    assert settings.raw_dir.is_dir()
    assert settings.models_root.is_dir()


def test_describe_problem_names_owner_and_solution(tmp_path: Path) -> None:
    target = tmp_path / "data" / "raw"
    text = describe_directory_problem(
        target, PermissionError(13, "Permission denied", str(target))
    )
    assert str(target) in text
    assert "Permission denied" in text
    assert "SMEMO_RUN_UID" in text
    assert "chown -R" in text


def test_ensure_directories_explains_permission_error(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_mkdir = Path.mkdir

    def fake_mkdir(self: Path, *args, **kwargs):
        if self == settings.raw_dir:
            raise PermissionError(13, "Permission denied", str(self))
        return real_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", fake_mkdir)
    with pytest.raises(RuntimeError) as info:
        settings.ensure_directories()
    text = str(info.value)
    assert "SMEMO_RUN_UID" in text
    assert str(settings.data_root) in text
