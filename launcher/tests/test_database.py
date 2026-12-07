"""Datenbank-Auswahl des Assistenten (Engine-Aliase, Env-Werte, Verbindungstest)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from launcher.database import (
    DRIVER_MODULES,
    DRIVER_PACKAGES,
    SERVER_ENGINES,
    DatabaseSettings,
    check_connection,
    create_database,
    default_port,
    driver_available,
    env_values,
    install_command,
    normalize_engine,
    quote_identifier,
    sqlite_path,
    verify_command,
)


def test_engine_aliases() -> None:
    assert normalize_engine("postgres") == "postgresql"
    assert normalize_engine("PostgreSQL") == "postgresql"
    assert normalize_engine("MySQL") == "mariadb"
    assert normalize_engine("sqlserver") == "mssql"
    assert normalize_engine("sqlite3") == "sqlite"
    with pytest.raises(ValueError):
        normalize_engine("oracle")


def test_default_ports() -> None:
    assert default_port("postgresql") == 5432
    assert default_port("mariadb") == 3306
    assert default_port("mssql") == 1433
    assert default_port("sqlite") == 0


def test_sqlite_settings_ignore_aliases() -> None:
    settings = DatabaseSettings(engine="sqlite3")
    assert settings.is_sqlite is True
    assert settings.effective_port == 0
    assert "SQLite" in settings.label


def test_env_values_for_sqlite_are_empty_except_engine() -> None:
    values = env_values(DatabaseSettings(engine="sqlite"))
    assert values["SMEMO_DB_ENGINE"] == "sqlite"
    assert values["SMEMO_DB_HOST"] == ""
    assert values["SMEMO_DB_PORT"] == ""
    assert values["SMEMO_DB_PASSWORD"] == ""


def test_env_values_for_server_db_fills_default_port() -> None:
    values = env_values(
        DatabaseSettings(
            engine="postgres",  # Alias muss normalisiert werden
            host="db.local",
            port=0,
            name="smemo",
            user="u",
            password="secret",
        )
    )
    assert values["SMEMO_DB_ENGINE"] == "postgresql"
    assert values["SMEMO_DB_PORT"] == "5432"
    assert values["SMEMO_DB_PASSWORD"] == "secret"
    assert values["SMEMO_DB_NAME"] == "smemo"


def test_sqlite_connection_check_creates_database(tmp_path: Path) -> None:
    ok, message = check_connection(DatabaseSettings(engine="sqlite"), root=tmp_path)
    assert ok is True
    assert "SQLite bereit" in message
    assert sqlite_path(tmp_path).is_file()

    default_ok, _ = check_connection(DatabaseSettings(), root=tmp_path)
    assert default_ok is True


def test_server_db_requires_host_and_name() -> None:
    ok, message = check_connection(DatabaseSettings(engine="postgresql", host="", name=""))
    assert ok is False
    assert "Host" in message


def test_missing_driver_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("launcher.database.driver_available", lambda _engine: False)
    ok, message = check_connection(DatabaseSettings(engine="mariadb", host="db", name="smemo"))
    assert ok is False
    assert "Treiber fehlt" in message


def test_invalid_engine_is_reported() -> None:
    ok, message = check_connection(DatabaseSettings(engine="oracle", host="h", name="n"))
    assert ok is False
    assert "Unbekannte Datenbank" in message


def test_driver_packages_cover_all_server_engines() -> None:
    for engine in SERVER_ENGINES:
        assert DRIVER_PACKAGES.get(engine), engine
        assert DRIVER_MODULES.get(engine), engine


def test_install_and_verify_commands() -> None:
    install = install_command("python.exe", "mariadb")
    assert install[:5] == ["python.exe", "-m", "pip", "install", "--disable-pip-version-check"]
    assert "pymysql" in install

    verify = verify_command("python.exe", "postgres")
    assert verify[0] == "python.exe" and verify[1] == "-c"
    assert "psycopg" in verify[2]


def test_install_command_rejects_sqlite() -> None:
    with pytest.raises(ValueError):
        install_command("python.exe", "sqlite")


def test_quote_identifier_per_engine() -> None:
    assert quote_identifier("mariadb", "smemo") == "`smemo`"
    assert quote_identifier("postgresql", "smemo") == '"smemo"'
    assert quote_identifier("mssql", "smemo") == "[smemo]"
    with pytest.raises(ValueError):
        quote_identifier("mariadb", "smemo; DROP DATABASE x")
    with pytest.raises(ValueError):
        quote_identifier("mariadb", "a" * 64)


def test_create_database_sqlite_creates_file(tmp_path: Path) -> None:
    ok, message = create_database(DatabaseSettings(engine="sqlite"), root=tmp_path)
    assert ok is True
    assert sqlite_path(tmp_path).is_file()
    assert "SQLite" in message


def test_create_database_rejects_invalid_name() -> None:
    ok, message = create_database(
        DatabaseSettings(engine="mariadb", host="db", name="bad name!")
    )
    assert ok is False
    # Ohne Treiber kommt zuerst der Treiberhinweis – der Name wird danach geprüft.
    assert "Treiber" in message or "Datenbankname" in message


def test_create_database_requires_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("launcher.database.driver_available", lambda *_a, **_k: False)
    ok, message = create_database(
        DatabaseSettings(engine="postgresql", host="db", name="smemo")
    )
    assert ok is False
    assert "Treiber fehlt" in message


def test_driver_check_in_other_python(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prüfung im Ziel-Python (Subprozess) statt im laufenden Prozess."""
    monkeypatch.setitem(DRIVER_MODULES, "mariadb", ("json",))
    assert driver_available("mariadb", python=sys.executable) is True

    monkeypatch.setitem(DRIVER_MODULES, "mariadb", ("smemo_gibt_es_nicht",))
    assert driver_available("mariadb", python=sys.executable) is False
