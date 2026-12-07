"""Setup-Assistent: Voraussetzungen, Pre-Secret, LAN/TLS und Zertifikate.

Der Assistent bündelt, was für eine lauffähige Installation nötig ist:

1. **Voraussetzungen** prüfen/installieren (Docker, Client-Umgebung, Modelle) –
   dafür ist ``LauncherActions`` zuständig (``requirements``/``install``).
2. **Pre-Secret** erzeugen, falls es fehlt (``SMEMO_API_TOKEN``).
3. **Netzwerk**: nur lokal (Loopback) oder **LAN mit TLS** (Caddy). Im LAN werden
   Hostname, optionale IP-Adressen, TLS-Port und HSTS in die ``.env`` geschrieben.
4. **Zertifikate**: lokale CA + Server-Zertifikat + PFX-Export, inklusive
   Installationsanleitung für Windows, Linux, macOS, Android und iOS
   (``certs/INSTALL.txt``).

Die Zertifikatserzeugung läuft bewusst im **Backend-Environment** (``.venv``),
weil dort ``cryptography`` installiert ist (``python -m app.certificates``).
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .commands import CommandResult, run_capture
from .config import ensure_env, read_env, write_env
from .database import DatabaseSettings, env_values as database_env_values
from .paths import project_root
from .settings import DEFAULTS, load_config, save_config

HOST_RE = re.compile(r"^(?!-)[a-zA-Z0-9.-]{1,253}(?<!-)$")
DEFAULT_LAN_HOST = "smemo.lan"
DEFAULT_TLS_PORT = 8443
DEFAULT_PFX_PASSWORD = "smemo"
HSTS_ONE_YEAR = 31_536_000


@dataclass(frozen=True, slots=True)
class LanSettings:
    """Netzwerk-Auswahl des Assistenten."""

    enabled: bool = False
    hostname: str = DEFAULT_LAN_HOST
    ip_addresses: tuple[str, ...] = ()
    tls_port: int = DEFAULT_TLS_PORT
    pfx_password: str = DEFAULT_PFX_PASSWORD
    disable_break_glass: bool = True

    @property
    def bind_address(self) -> str:
        return "0.0.0.0" if self.enabled else "127.0.0.1"

    @property
    def public_origin(self) -> str:
        if not self.enabled:
            return ""
        return f"https://{self.hostname}:{self.tls_port}"

    def allowed_hosts(self) -> str:
        hosts = [self.hostname, *[item for item in self.ip_addresses if item]]
        return ",".join(dict.fromkeys(hosts))


@dataclass(slots=True)
class WizardResult:
    env_path: Path
    certificate_error: str = ""
    certificate_command: tuple[str, ...] = ()
    instructions_path: Path | None = None
    messages: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.certificate_error


def normalize_hostname(value: str) -> str:
    """Akzeptiert ``smemo.lan``, ``https://smemo.lan:8443`` oder Leerzeichen."""
    text = (value or "").strip().lower()
    if "://" in text:
        text = text.split("://", 1)[1]
    text = text.split("/", 1)[0]
    text = text.split(":", 1)[0]
    return text.strip(".")


def validate_hostname(value: str) -> str:
    host = normalize_hostname(value)
    if not host:
        raise ValueError("Bitte einen Hostnamen angeben, z. B. smemo.lan")
    if not HOST_RE.match(host):
        raise ValueError("Ungültiger Hostname (nur Buchstaben, Ziffern, '.' und '-').")
    return host


def parse_ip_list(value: str) -> tuple[str, ...]:
    """Kommagetrennte IP-Adressen (leere Einträge werden verworfen)."""
    items = [item.strip() for item in (value or "").replace(";", ",").split(",")]
    return tuple(item for item in items if item)


def build_env_values(lan: LanSettings) -> dict[str, str]:
    """Die ``.env``-Werte, die der Assistent setzt (keine Geheimnisse)."""
    values = {
        "SMEMO_LAN_BIND": lan.bind_address,
        "SMEMO_TLS_PORT": str(lan.tls_port),
        "SMEMO_PUBLIC_HOST": lan.hostname,
        "SMEMO_PUBLIC_ORIGIN": lan.public_origin,
        "SMEMO_ALLOWED_HOSTS": lan.allowed_hosts() if lan.enabled else "",
        "SMEMO_COOKIE_SECURE": "always" if lan.enabled else "auto",
        "SMEMO_HSTS_SECONDS": str(HSTS_ONE_YEAR if lan.enabled else 0),
        "SMEMO_ALLOW_INSECURE": "false",
        "SMEMO_GATE_MODE": "explain",
    }
    if lan.disable_break_glass:
        values["SMEMO_BREAK_GLASS"] = "false"
    return values


def backend_python(root: Path | None = None) -> Path:
    """Python des Backend-Environments (dort ist ``cryptography`` installiert)."""
    base = Path(root) if root is not None else project_root()
    candidates = (
        base / ".venv" / "Scripts" / "python.exe",
        base / ".venv" / "bin" / "python",
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return Path(sys.executable)


def certificate_arguments(lan: LanSettings, out_dir: Path) -> list[str]:
    """Argumente für ``python -m app.certificates`` (ohne Programmnamen)."""
    args = [
        "-m",
        "app.certificates",
        "--host",
        lan.hostname,
        "--out",
        str(out_dir),
        "--pfx-password",
        lan.pfx_password or DEFAULT_PFX_PASSWORD,
        "--print-install-help",
    ]
    for address in lan.ip_addresses:
        args.extend(["--ip", address])
    return args


def create_certificates(
    lan: LanSettings,
    *,
    root: Path | None = None,
    python: Path | None = None,
    force: bool = False,
) -> tuple[CommandResult, Path]:
    """Erzeugt CA + Server-Zertifikat im Backend-Environment und schreibt die Anleitung."""
    base = Path(root) if root is not None else project_root()
    cert_dir = base / "certs"
    cert_dir.mkdir(parents=True, exist_ok=True)
    args = certificate_arguments(lan, cert_dir)
    if force:
        args.append("--force")
    command = [str(python or backend_python(base)), *args]
    env = {**os.environ, "PYTHONPATH": str(base / "backend"), "PYTHONIOENCODING": "utf-8"}
    result = run_capture(command, cwd=base, env=env, timeout=120)

    instructions = cert_dir / "INSTALL.txt"
    lines = [
        "Smemo – Vertrauen der lokalen CA herstellen",
        f"Host: https://{lan.hostname}:{lan.tls_port}",
        "",
        result.text,
    ]
    try:
        instructions.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:  # pragma: no cover - Dateisystem voll/gesperrt
        instructions = cert_dir
    return result, instructions


def apply_lan_settings(
    lan: LanSettings,
    *,
    root: Path | None = None,
    python: Path | None = None,
    create_certs: bool = True,
    force_certs: bool = False,
) -> WizardResult:
    """Schreibt die ``.env``-Werte und (im LAN-Modus) die Zertifikate."""
    base = Path(root) if root is not None else project_root()
    env_path = base / ".env"
    settings, messages = ensure_env(env_path)
    merged = {**settings, **read_env(env_path), **build_env_values(lan)}
    if not merged.get("SMEMO_API_TOKEN", "").strip():
        raise ValueError(
            "Kein Pre-Secret erzeugt – bitte den Launcher neu starten oder "
            "SMEMO_API_TOKEN manuell in .env setzen."
        )
    write_env(merged, env_path)

    result = WizardResult(env_path=env_path, messages=list(messages))
    if lan.enabled and create_certs:
        command_result, instructions = create_certificates(
            lan, root=base, python=python, force=force_certs
        )
        result.certificate_command = command_result.command
        result.instructions_path = instructions
        if not command_result.ok:
            result.certificate_error = (
                command_result.text.strip()
                or "Zertifikate konnten nicht erzeugt werden."
            )
        else:
            result.messages.append(f"Zertifikate erzeugt: {base / 'certs'}")
    return result


def apply_model_values(
    values: dict[str, object], *, root: Path | None = None
) -> Path:
    """Modell-Empfehlung (Hardware) in ``config.json`` schreiben.

    Nur bekannte Einstellungen werden übernommen – so kann die Empfehlung nichts
    kaputt machen, was der Launcher nicht kennt.
    """
    base = Path(root) if root is not None else project_root()
    current = load_config(base)
    for key, value in values.items():
        if key in DEFAULTS:
            current[key] = value
    return save_config(current, base)


def apply_database_settings(
    settings: DatabaseSettings, *, root: Path | None = None
) -> Path:
    """Datenbank-Auswahl in die ``.env`` schreiben (Passwort nur dort)."""
    base = Path(root) if root is not None else project_root()
    env_path = base / ".env"
    ensure_env(env_path)
    merged = {**read_env(env_path), **database_env_values(settings)}
    write_env(merged, env_path)
    return env_path


__all__ = [
    "DEFAULT_LAN_HOST",
    "DEFAULT_PFX_PASSWORD",
    "DEFAULT_TLS_PORT",
    "LanSettings",
    "WizardResult",
    "apply_database_settings",
    "apply_lan_settings",
    "apply_model_values",
    "backend_python",
    "build_env_values",
    "certificate_arguments",
    "create_certificates",
    "normalize_hostname",
    "parse_ip_list",
    "validate_hostname",
]
