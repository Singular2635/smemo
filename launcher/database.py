"""Datenbank-Auswahl für den Setup-Assistenten.

**SQLite ist der aktive Standard** (eine Datei unter ``data/``). PostgreSQL, MariaDB
und Microsoft SQL Server lassen sich im Assistenten bereits **konfigurieren und
testen** (Verbindungsaufbau, Treiber-Hinweis). Der Umschalten des Backends auf eine
Server-Datenbank ist noch nicht implementiert – Repository, Schema und Migrationen
in ``backend/app`` sind derzeit SQLite-spezifisch (Details: ``docs/DATABASE.md``).
"""

from __future__ import annotations

import importlib.util
import re
import sqlite3
import subprocess
from dataclasses import dataclass
from pathlib import Path

ENGINES = ("sqlite", "postgresql", "mariadb", "mssql")
SERVER_ENGINES = ("postgresql", "mariadb", "mssql")
ENGINE_LABELS = {
    "sqlite": "SQLite (Standard, eine Datei – aktiv)",
    "postgresql": "PostgreSQL (Server – vorbereitet)",
    "mariadb": "MariaDB/MySQL (Server – vorbereitet)",
    "mssql": "Microsoft SQL Server (Server – vorbereitet)",
}
DEFAULT_PORTS = {"postgresql": 5432, "mariadb": 3306, "mssql": 1433}
DRIVER_HINTS = {
    "postgresql": 'psycopg  (pip install "psycopg[binary]")',
    "mariadb": "pymysql  (pip install pymysql)",
    "mssql": "pymssql  (pip install pymssql)",
}
# Importnamen, unter denen ein Treiber gefunden wird.
DRIVER_MODULES = {
    "postgresql": ("psycopg", "psycopg2"),
    "mariadb": ("pymysql", "MySQLdb"),
    "mssql": ("pymssql", "pyodbc"),
}
# Pakete für die automatische Installation (Reihenfolge = Installationsreihenfolge).
DRIVER_PACKAGES = {
    "postgresql": ("psycopg[binary]",),
    "mariadb": ("pymysql",),
    "mssql": ("pymssql",),
}
# Datenbanknamen werden nie ungeprüft in SQL eingesetzt.
DATABASE_NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,63}$")
_ALIASES = {
    "sqlite": "sqlite",
    "sqlite3": "sqlite",
    "postgres": "postgresql",
    "postgresql": "postgresql",
    "psql": "postgresql",
    "pg": "postgresql",
    "mysql": "mariadb",
    "mariadb": "mariadb",
    "mssql": "mssql",
    "sqlserver": "mssql",
    "sql-server": "mssql",
}


@dataclass(frozen=True, slots=True)
class DatabaseSettings:
    """Auswahl und Zugangsdaten einer Datenbank."""

    engine: str = "sqlite"
    host: str = ""
    port: int = 0
    name: str = ""
    user: str = ""
    password: str = ""

    @property
    def is_sqlite(self) -> bool:
        try:
            return normalize_engine(self.engine) == "sqlite"
        except ValueError:
            return False

    @property
    def label(self) -> str:
        try:
            return ENGINE_LABELS.get(normalize_engine(self.engine), self.engine)
        except ValueError:
            return self.engine

    @property
    def effective_port(self) -> int:
        if self.port:
            return self.port
        try:
            return DEFAULT_PORTS.get(normalize_engine(self.engine), 0)
        except ValueError:
            return 0


def normalize_engine(value: str) -> str:
    """Engine-Namen vereinheitlichen (``postgres`` → ``postgresql`` …)."""
    key = (value or "").strip().lower()
    if key not in _ALIASES:
        allowed = ", ".join(ENGINES)
        raise ValueError(f"Unbekannte Datenbank '{value}'. Erlaubt: {allowed}")
    return _ALIASES[key]


def default_port(engine: str) -> int:
    return DEFAULT_PORTS.get(normalize_engine(engine), 0)


def driver_available(engine: str, *, python: Path | str | None = None) -> bool:
    """Ist ein passender Treiber installiert? (SQLite braucht keinen.)

    Ohne ``python`` wird das **laufende** Python geprüft. Mit ``python`` wird ein
    Subprozess gestartet – nötig, weil ``find_spec`` nur den eigenen Prozess sieht
    (z. B. Treiber in der Backend-Venv ``.venv`` statt im Launcher-Python).
    """
    try:
        modules = DRIVER_MODULES.get(normalize_engine(engine), ())
    except ValueError:
        return False
    if not modules:
        return True  # SQLite: kein Treiber nötig
    if python is None:
        return any(importlib.util.find_spec(name) is not None for name in modules)
    try:
        result = subprocess.run(  # noqa: S603 - fester Befehl, keine Nutzdaten
            verify_command(python, engine),
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def _module_script(modules: tuple[str, ...]) -> str:
    return (
        "import importlib.util as u, sys;"
        f"sys.exit(0 if any(u.find_spec(m) is not None for m in {list(modules)!r}) else 1)"
    )


def install_command(python: Path | str, engine: str) -> list[str]:
    """``pip install``-Befehl für den Treiber einer Engine."""
    packages = DRIVER_PACKAGES.get(normalize_engine(engine), ())
    if not packages:
        raise ValueError("Für SQLite ist kein Treiber nötig.")
    return [
        str(python),
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        *packages,
    ]


def verify_command(python: Path | str, engine: str) -> list[str]:
    """Befehl, der im Ziel-Python prüft, ob der Treiber importierbar ist."""
    modules = DRIVER_MODULES.get(normalize_engine(engine), ())
    if not modules:
        raise ValueError("Für SQLite ist kein Treiber nötig.")
    return [str(python), "-c", _module_script(modules)]


def quote_identifier(engine: str, name: str) -> str:
    """Datenbanknamen prüfen (Whitelist) und dialektgerecht quotieren."""
    clean = (name or "").strip()
    if not DATABASE_NAME_RE.match(clean):
        raise ValueError(
            "Datenbankname: nur Buchstaben, Ziffern und '_' erlaubt (max. 63 Zeichen)."
        )
    engine = normalize_engine(engine)
    if engine == "postgresql":
        return f'"{clean}"'
    if engine == "mssql":
        return f"[{clean}]"
    return f"`{clean}`"


def env_values(settings: DatabaseSettings) -> dict[str, str]:
    """``.env``-Werte für die gewählte Datenbank (Passwort nur hier!)."""
    engine = normalize_engine(settings.engine)
    values = {"SMEMO_DB_ENGINE": engine}
    if engine == "sqlite":
        values.update(
            {
                "SMEMO_DB_HOST": "",
                "SMEMO_DB_PORT": "",
                "SMEMO_DB_NAME": "",
                "SMEMO_DB_USER": "",
                "SMEMO_DB_PASSWORD": "",
            }
        )
        return values
    values.update(
        {
            "SMEMO_DB_HOST": settings.host.strip(),
            "SMEMO_DB_PORT": str(settings.effective_port),
            "SMEMO_DB_NAME": settings.name.strip(),
            "SMEMO_DB_USER": settings.user.strip(),
            "SMEMO_DB_PASSWORD": settings.password,
        }
    )
    return values


def sqlite_path(root: Path | str | None = None) -> Path:
    """Pfad der SQLite-Datei (Standard: ``<projekt>/data/smemo.sqlite3``)."""
    base = Path(root) if root is not None else Path.cwd()
    return base / "data" / "smemo.sqlite3"


def _test_sqlite(root: Path | str | None) -> tuple[bool, str]:
    target = sqlite_path(root)
    connection: sqlite3.Connection | None = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(target), timeout=5)
        connection.execute("PRAGMA journal_mode=WAL")
        row = connection.execute("select sqlite_version()").fetchone()
        return True, f"SQLite bereit: {target} (Version {row[0] if row else '?'})"
    except (OSError, sqlite3.Error) as exc:
        return False, f"SQLite-Datei nicht nutzbar: {exc}"
    finally:
        if connection is not None:
            connection.close()


def _test_postgres(settings: DatabaseSettings, timeout: float) -> str:
    params = {
        "host": settings.host.strip(),
        "port": settings.effective_port,
        "user": settings.user.strip(),
        "password": settings.password,
        "dbname": settings.name.strip(),
    }
    if importlib.util.find_spec("psycopg") is not None:
        import psycopg

        with psycopg.connect(connect_timeout=int(timeout), **params) as connection:
            row = connection.execute("select version()").fetchone()
            return str(row[0]) if row else "verbunden"
    import psycopg2  # type: ignore[import-not-found]

    connection = psycopg2.connect(connect_timeout=int(timeout), **params)
    try:
        cursor = connection.cursor()
        cursor.execute("select version()")
        row = cursor.fetchone()
        return str(row[0]) if row else "verbunden"
    finally:
        connection.close()


def _test_mariadb(settings: DatabaseSettings, timeout: float) -> str:
    import pymysql  # type: ignore[import-not-found]

    connection = pymysql.connect(
        host=settings.host.strip(),
        port=settings.effective_port,
        user=settings.user.strip(),
        password=settings.password,
        database=settings.name.strip(),
        connect_timeout=int(timeout),
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("select version()")
            row = cursor.fetchone()
            return str(row[0]) if row else "verbunden"
    finally:
        connection.close()


def _test_mssql(settings: DatabaseSettings, timeout: float) -> str:
    import pymssql  # type: ignore[import-not-found]

    connection = pymssql.connect(
        server=settings.host.strip(),
        port=str(settings.effective_port),
        user=settings.user.strip(),
        password=settings.password,
        database=settings.name.strip(),
        login_timeout=int(timeout),
    )
    try:
        cursor = connection.cursor()
        cursor.execute("select @@version")
        row = cursor.fetchone()
        return str(row[0]).splitlines()[0] if row else "verbunden"
    finally:
        connection.close()


def check_connection(
    settings: DatabaseSettings, *, root: Path | str | None = None, timeout: float = 5.0
) -> tuple[bool, str]:
    """Verbindung prüfen: SQLite legt die Datei an, Server-DBs verbinden sich echt.

    Hinweis: bewusst **nicht** ``test_connection`` genannt – ein Name mit ``test_``
    würde von pytest als Test eingesammelt, sobald ein Testmodul ihn importiert.
    """
    try:
        engine = normalize_engine(settings.engine)
    except ValueError as exc:
        return False, str(exc)
    if engine == "sqlite":
        return _test_sqlite(root)
    if not settings.host.strip() or not settings.name.strip():
        return False, "Host und Datenbankname sind erforderlich."
    if not driver_available(engine):
        return False, f"Treiber fehlt: {DRIVER_HINTS.get(engine, 'unbekannt')}"
    try:
        if engine == "postgresql":
            version = _test_postgres(settings, timeout)
        elif engine == "mariadb":
            version = _test_mariadb(settings, timeout)
        else:
            version = _test_mssql(settings, timeout)
    except Exception as exc:  # noqa: BLE001 - jede Treiberausnahme ist ein Fehlerfall
        return False, f"Verbindung fehlgeschlagen: {exc.__class__.__name__}: {exc}"
    return True, f"Verbindung erfolgreich: {version}"


def _create_mariadb(
    settings: DatabaseSettings, identifier: str, timeout: float
) -> tuple[bool, str]:
    import pymysql  # type: ignore[import-not-found]

    connection = pymysql.connect(
        host=settings.host.strip(),
        port=settings.effective_port,
        user=settings.user.strip(),
        password=settings.password,
        connect_timeout=int(timeout),
        autocommit=True,
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS {identifier} "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        return True, f"Datenbank {identifier} ist vorhanden (utf8mb4)."
    finally:
        connection.close()


def _create_postgres(
    settings: DatabaseSettings, identifier: str, timeout: float
) -> tuple[bool, str]:
    common = {
        "host": settings.host.strip(),
        "port": settings.effective_port,
        "user": settings.user.strip(),
        "password": settings.password,
    }
    statement = f"CREATE DATABASE {identifier} ENCODING 'UTF8'"
    if importlib.util.find_spec("psycopg") is not None:
        import psycopg  # type: ignore[import-not-found]

        with psycopg.connect(
            dbname="postgres", autocommit=True, connect_timeout=int(timeout), **common
        ) as connection:
            try:
                connection.execute(statement)
            except Exception as exc:  # noqa: BLE001 - "exists" ist kein Fehler
                if "already exists" in str(exc):
                    return True, f"Datenbank {identifier} existiert bereits."
                raise
        return True, f"Datenbank {identifier} angelegt (UTF8)."

    import psycopg2  # type: ignore[import-not-found]

    connection = psycopg2.connect(
        dbname="postgres", connect_timeout=int(timeout), **common
    )
    try:
        connection.autocommit = True
        with connection.cursor() as cursor:
            try:
                cursor.execute(statement)
            except Exception as exc:  # noqa: BLE001
                if "already exists" in str(exc):
                    return True, f"Datenbank {identifier} existiert bereits."
                raise
        return True, f"Datenbank {identifier} angelegt (UTF8)."
    finally:
        connection.close()


def _create_mssql(
    settings: DatabaseSettings, identifier: str, timeout: float
) -> tuple[bool, str]:
    import pymssql  # type: ignore[import-not-found]

    connection = pymssql.connect(
        server=settings.host.strip(),
        port=str(settings.effective_port),
        user=settings.user.strip(),
        password=settings.password,
        database="master",
        login_timeout=int(timeout),
        autocommit=True,
    )
    try:
        cursor = connection.cursor()
        # Identifier ist per Whitelist geprüft und bereits gequotet.
        cursor.execute(
            f"IF DB_ID(N'{settings.name.strip()}') IS NULL CREATE DATABASE {identifier}"
        )
        return True, f"Datenbank {identifier} ist vorhanden."
    finally:
        connection.close()


def create_database(
    settings: DatabaseSettings, *, root: Path | str | None = None, timeout: float = 10.0
) -> tuple[bool, str]:
    """Datenbank anlegen (SQLite: Datei, Server: ``CREATE DATABASE``).

    Voraussetzung bei Server-Datenbanken: der Benutzer braucht das Recht
    ``CREATE`` (bzw. ``dbcreator``). Tabellen legt später Smemo selbst an.
    """
    try:
        engine = normalize_engine(settings.engine)
    except ValueError as exc:
        return False, str(exc)
    if engine == "sqlite":
        return _test_sqlite(root)
    if not settings.host.strip() or not settings.name.strip():
        return False, "Host und Datenbankname sind erforderlich."
    if not driver_available(engine):
        return False, f"Treiber fehlt: {DRIVER_HINTS.get(engine, 'unbekannt')}"
    try:
        identifier = quote_identifier(engine, settings.name)
    except ValueError as exc:
        return False, str(exc)
    try:
        if engine == "postgresql":
            return _create_postgres(settings, identifier, timeout)
        if engine == "mariadb":
            return _create_mariadb(settings, identifier, timeout)
        return _create_mssql(settings, identifier, timeout)
    except Exception as exc:  # noqa: BLE001 - jede Treiberausnahme ist ein Fehlerfall
        return False, f"Anlegen fehlgeschlagen: {exc.__class__.__name__}: {exc}"


__all__ = [
    "DATABASE_NAME_RE",
    "DEFAULT_PORTS",
    "DRIVER_HINTS",
    "DRIVER_MODULES",
    "DRIVER_PACKAGES",
    "ENGINE_LABELS",
    "ENGINES",
    "SERVER_ENGINES",
    "DatabaseSettings",
    "check_connection",
    "create_database",
    "default_port",
    "driver_available",
    "env_values",
    "install_command",
    "normalize_engine",
    "quote_identifier",
    "sqlite_path",
    "verify_command",
]
