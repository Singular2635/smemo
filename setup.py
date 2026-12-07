#!/usr/bin/env python3
"""Smemo Setup-Assistent (CLI). Aufruf:  python setup.py

Fuehrt durch die wichtigsten Einstellungen (Token, Admin-Passwort, Betriebsart,
TLS/HTTP, Zertifikat) und schreibt die ``.env``. Zertifikate werden - wenn
moeglich - ueber ``python -m app.certificates`` (backend/.venv) erzeugt; die
Installationshinweise je Betriebssystem werden am Ende ausgegeben.
"""
from __future__ import annotations

import secrets
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CERTS = ROOT / "certs"
_TOKEN_ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def ask(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    raw = input(f"{label}{suffix}: ").strip()
    return raw or default


def ask_yes(label: str, default: bool = True) -> bool:
    raw = input(f"{label} (j/n) [{'j' if default else 'n'}]: ").strip().lower()
    if not raw:
        return default
    return raw.startswith("j") or raw.startswith("y")


def ask_choice(label: str, options: list[str], default: str) -> str:
    print(label)
    for index, option in enumerate(options, 1):
        mark = " (Standard)" if option == default else ""
        print(f"  {index}) {option}{mark}")
    while True:
        raw = ask("Auswahl", str(options.index(default) + 1))
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        print("  Bitte eine Zahl aus der Liste eingeben.")


def new_token(length: int = 48) -> str:
    return "".join(secrets.choice(_TOKEN_ALPHABET) for _ in range(max(16, length)))


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def write_env(values: dict[str, str], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(f"{k}={v}" for k, v in values.items()) + "\n", encoding="utf-8")
    return path


def backend_python() -> Path | None:
    """Python des Backend-Environments (dort ist ``cryptography`` installiert)."""
    for candidate in (
        ROOT / ".venv" / "Scripts" / "python.exe",
        ROOT / ".venv" / "bin" / "python",
    ):
        if candidate.is_file():
            return candidate
    return None


def gen_certificate(host: str, ips: list[str]) -> None:
    """Lokale CA + Server-Zertifikat erzeugen (ueber app.certificates) + Anleitung ausgeben."""
    python = backend_python()
    if python is None:
        print("\n[!] Kein backend/.venv gefunden - Zertifikat bitte so erzeugen:")
        extra = "".join(f" --ip {ip}" for ip in ips)
        print(f"    python -m app.certificates --host {host}{extra} --out certs --print-install-help")
        print("    (Backend-Env anlegen: python -m venv .venv && .venv-Installation, siehe README)")
        return
    args = [str(python), "-m", "app.certificates", "--host", host, "--out", str(CERTS), "--print-install-help"]
    for ip in ips:
        args += ["--ip", ip]
    print("\n[i] Erzeuge Zertifikat ...")
    code = subprocess.call(args, cwd=str(ROOT / "backend"))
    if code != 0:
        print("[!] Zertifikatserzeugung fehlgeschlagen (Ausgabe oben; cryptography im .venv vorhanden?).")


def write_acme_caddyfile(email: str, host: str) -> None:
    """Caddyfile fuer Let's-Encrypt (ACME) schreiben (Caddy holt das Zert selbst)."""
    content = (
        "{\n"
        f"\temail {email}\n"
        "\tadmin off\n"
        "}\n\n"
        f"https://{host} {{\n"
        "\tencode zstd gzip\n"
        "\treverse_proxy api:8080 {\n"
        "\t\theader_up X-Forwarded-Proto https\n"
        "\t\theader_up X-Forwarded-Host {host}\n"
        "\t}\n"
        "\theader {\n\t\t-Server\n\t}\n"
        "}\n"
    )
    path = ROOT / "Caddyfile.letsencrypt"
    path.write_text(content, encoding="utf-8")
    print(f"\n[i] Let's-Encrypt-Caddyfile geschrieben: {path}")
    print("    Als ./Caddyfile verwenden; Caddy holt das Zert automatisch.")
    print("    Voraussetzung: oeffentliche Domain + Ports 80 und 443 erreichbar.")


def per_os_help() -> None:
    print("\n=== CA auf den Geraeten installieren (nur bei lokaler CA noetig) ===")
    print("Windows: certs\\smemo-ca.crt doppelklicken -> Vertrauenswuerdige Stammzertifizierungsstellen")
    print("         oder: certutil -addstore -f Root certs\\smemo-ca.crt")
    print("Linux:   sudo cp certs/smemo-ca.crt /usr/local/share/ca-certificates/ && sudo update-ca-certificates")
    print("macOS:   Schluesselbund -> Immer vertrauen (alternative: security add-trusted-cert ...)")
    print("Android: certs/smemo-ca.cer als 'CA-Zertifikat' installieren")
    print("iOS:     certs/smemo-ca.cer als Profil -> Einstellungen -> Zertifikatsvertrauen aktivieren")


def main() -> int:
    print("== Smemo Setup-Assistent (CLI) ==")
    env_path = ROOT / ".env"
    env = read_env(env_path)

    token = env.get("SMEMO_API_TOKEN", "").strip()
    if not token:
        token = new_token(48)
        print(f"[i] Neuer API-Token erzeugt: {token}")
    else:
        print("[i] Vorhandener API-Token bleibt erhalten.")
    env["SMEMO_API_TOKEN"] = token

    env["SMEMO_ADMIN_INITIAL_PASSWORD"] = ask(
        "Admin-Startpasswort (leer = Standard admin/admin)", env.get("SMEMO_ADMIN_INITIAL_PASSWORD", "")
    )
    port = ask("Port der Oberflaeche", env.get("SMEMO_PORT", "8080"))
    env["SMEMO_PORT"] = port

    mode = ask_choice(
        "Betriebsart", ["nur lokal (Loopback)", "LAN/Netz mit TLS"], "LAN/Netz mit TLS"
    )
    lan = mode.startswith("LAN")
    http_extra = ask_yes("Zusaetzlich unverschluesseltes HTTP erlauben (nur Debug)?", False)

    host = env.get("SMEMO_PUBLIC_HOST", "smemo.lan")
    ips: list[str] = []
    if lan:
        host = ask("Hostname (z. B. smemo.lan)", host)
        raw_ips = ask("Weitere IP-Adressen (kommagetrennt, leer = keine)", "")
        ips = [item.strip() for item in raw_ips.replace(";", ",").split(",") if item.strip()]
        tls_port = ask("TLS-Port", env.get("SMEMO_TLS_PORT", "8443"))
        cert_mode = ask_choice(
            "Zertifikat",
            ["lokale CA (klassisch)", "Let's Encrypt (ACME)", "eigenes Zertifikat"],
            "lokale CA (klassisch)",
        )
        env["SMEMO_LAN_BIND"] = "0.0.0.0"
        env["SMEMO_TLS_PORT"] = tls_port
        env["SMEMO_PUBLIC_HOST"] = host
        env["SMEMO_PUBLIC_ORIGIN"] = f"https://{host}:{tls_port}"
        env["SMEMO_ALLOWED_HOSTS"] = ",".join([host, *ips])
        env["SMEMO_COOKIE_SECURE"] = "always"
        env["SMEMO_HSTS_SECONDS"] = "31536000"
    else:
        cert_mode = "lokal"
        env["SMEMO_LAN_BIND"] = "127.0.0.1"
        env["SMEMO_PUBLIC_ORIGIN"] = ""
        env["SMEMO_ALLOWED_HOSTS"] = ""
        env["SMEMO_COOKIE_SECURE"] = "auto"
        env["SMEMO_HSTS_SECONDS"] = "0"

    if http_extra:
        env["SMEMO_BIND_ADDRESS"] = "0.0.0.0"
        if not lan:
            env["SMEMO_COOKIE_SECURE"] = "auto"
        current_hosts = [h for h in env.get("SMEMO_ALLOWED_HOSTS", "").split(",") if h]
        for extra_host in ["127.0.0.1", *ips]:
            if extra_host:
                current_hosts.append(extra_host)
        env["SMEMO_ALLOWED_HOSTS"] = ",".join(dict.fromkeys(current_hosts))

    write_env(env, env_path)
    print(f"\n[ok] .env geschrieben: {env_path}")

    if lan:
        CERTS.mkdir(parents=True, exist_ok=True)
        if cert_mode.startswith("lokale"):
            gen_certificate(host, ips)
            per_os_help()
        elif cert_mode.startswith("Let"):
            write_acme_caddyfile(ask("E-Mail fuer Let's Encrypt", ""), host)
        else:
            print("\n[i] Eigenes Zertifikat: lege certs/server.crt und certs/server.key ab (PEM inkl. Kette).")
            print("    Der Name muss zu SMEMO_PUBLIC_HOST passen.")

    addr = f"https://{host}:{env.get('SMEMO_TLS_PORT', '8443')}" if lan else f"http://127.0.0.1:{port}"
    print("\n== Fertig ==")
    print(f"  Adresse: {addr}")
    print("  Start:   docker compose up -d --build   (bzw. ./smemo.sh)")
    if http_extra:
        print(f"  HTTP (Debug): http://<ip>:{port}  -> Host in SMEMO_ALLOWED_HOSTS, SMEMO_COOKIE_SECURE=auto")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nAbgebrochen.")
        raise SystemExit(1)
