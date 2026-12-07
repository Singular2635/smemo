"""Setup-Assistent: Einstellungen, Hostnamen und Zertifikats-Kommando."""

from __future__ import annotations

from pathlib import Path

import pytest

from launcher.config import read_env
from launcher.wizard import (
    LanSettings,
    apply_lan_settings,
    build_env_values,
    certificate_arguments,
    normalize_hostname,
    parse_ip_list,
    validate_hostname,
)


def test_normalize_and_validate_hostname() -> None:
    assert normalize_hostname("https://Smemo.LAN:8443/") == "smemo.lan"
    assert normalize_hostname("  smemo.lan.  ") == "smemo.lan"
    assert validate_hostname("smemo.lan") == "smemo.lan"
    with pytest.raises(ValueError):
        validate_hostname("")
    with pytest.raises(ValueError):
        validate_hostname("smemo lan")


def test_parse_ip_list() -> None:
    assert parse_ip_list("192.168.1.20, 10.0.0.5;") == ("192.168.1.20", "10.0.0.5")
    assert parse_ip_list("") == ()


def test_env_values_local_mode() -> None:
    values = build_env_values(LanSettings(enabled=False))
    assert values["SMEMO_LAN_BIND"] == "127.0.0.1"
    assert values["SMEMO_PUBLIC_ORIGIN"] == ""
    assert values["SMEMO_COOKIE_SECURE"] == "auto"
    assert values["SMEMO_HSTS_SECONDS"] == "0"
    assert values["SMEMO_ALLOW_INSECURE"] == "false"


def test_env_values_lan_mode_enforces_tls() -> None:
    lan = LanSettings(
        enabled=True,
        hostname="smemo.lan",
        ip_addresses=("192.168.1.20",),
        tls_port=8443,
        disable_break_glass=True,
    )
    values = build_env_values(lan)
    assert values["SMEMO_LAN_BIND"] == "0.0.0.0"
    assert values["SMEMO_PUBLIC_ORIGIN"] == "https://smemo.lan:8443"
    assert values["SMEMO_ALLOWED_HOSTS"] == "smemo.lan,192.168.1.20"
    assert values["SMEMO_COOKIE_SECURE"] == "always"
    assert values["SMEMO_HSTS_SECONDS"] == "31536000"
    assert values["SMEMO_BREAK_GLASS"] == "false"


def test_certificate_arguments_include_host_and_ips(tmp_path: Path) -> None:
    lan = LanSettings(enabled=True, hostname="smemo.lan", ip_addresses=("192.168.1.20",))
    args = certificate_arguments(lan, tmp_path / "certs")
    assert args[:3] == ["-m", "app.certificates", "--host"]
    assert "smemo.lan" in args
    assert "--ip" in args and "192.168.1.20" in args
    assert "--print-install-help" in args


def test_apply_lan_settings_writes_env(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / ".env").write_text(
        "SMEMO_API_TOKEN=test-token-123\nSMEMO_PORT=8080\n", encoding="utf-8"
    )
    result = apply_lan_settings(
        LanSettings(enabled=True, hostname="smemo.lan", ip_addresses=("192.168.1.20",)),
        root=root,
        create_certs=False,
    )
    assert result.ok
    values = read_env(root / ".env")
    assert values["SMEMO_API_TOKEN"] == "test-token-123"
    assert values["SMEMO_PUBLIC_ORIGIN"] == "https://smemo.lan:8443"
    assert values["SMEMO_LAN_BIND"] == "0.0.0.0"
    assert values["SMEMO_PORT"] == "8080"
