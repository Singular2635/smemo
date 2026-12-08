"""Lokale CA + Server-Zertifikat für den LAN-Betrieb erzeugen und exportieren.

Smemo ist für den lokalen Rechner gebaut; im LAN wird TLS benötigt. Dieses Modul
erzeugt eine **lokale CA** (nur für Smemo) und ein **Server-Zertifikat** mit den
gewünschten DNS-/IP-SANs. Exportiert werden:

* ``smemo-ca.crt``   – PEM der Root-CA (Windows/Linux/macOS importieren)
* ``smemo-ca.cer``   – DER-Variante (Android/iOS)
* ``server.crt`` / ``server.key`` – Zertifikat + Schlüssel (für Caddy)
* ``smemo-server.pfx`` – PKCS#12 inkl. CA-Kette (Windows-Import mit Passwort)

CLI (aus dem Backend-Environment, dort ist ``cryptography`` installiert)::

    python -m app.certificates --host smemo.lan --ip 192.168.1.20 --out certs
    python -m app.certificates --print-install-help
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

CA_CERT_NAME = "smemo-ca.crt"
CA_DER_NAME = "smemo-ca.cer"
CA_KEY_NAME = "smemo-ca.key"
SERVER_CERT_NAME = "server.crt"
SERVER_KEY_NAME = "server.key"
PFX_NAME = "smemo-server.pfx"
DEFAULT_DAYS = 825
# Adressen, unter denen Caddy dasselbe Zertifikat ausliefert (Caddyfile).
LOOPBACK_HOSTS: tuple[str, ...] = ("localhost", "127.0.0.1", "::1")


class CertificateError(RuntimeError):
    """Zertifikat konnte nicht erzeugt/gelesen werden."""


@dataclass(slots=True)
class CertificateRequest:
    hostname: str = "smemo.lan"
    ip_addresses: tuple[str, ...] = ()
    days: int = DEFAULT_DAYS
    organization: str = "Smemo (lokal)"
    pfx_password: str = "smemo"


@dataclass(slots=True)
class CertificateBundle:
    directory: Path
    ca_cert: Path
    ca_der: Path
    ca_key: Path
    server_cert: Path
    server_key: Path
    pfx: Path
    hostname: str
    ip_addresses: tuple[str, ...] = ()
    not_after: datetime | None = None
    ca_created: bool = False

    def as_dict(self) -> dict[str, object]:
        return {
            "directory": str(self.directory),
            "ca_cert": str(self.ca_cert),
            "ca_der": str(self.ca_der),
            "server_cert": str(self.server_cert),
            "server_key": str(self.server_key),
            "pfx": str(self.pfx),
            "hostname": self.hostname,
            "ip_addresses": list(self.ip_addresses),
            "not_after": self.not_after.date().isoformat() if self.not_after else "",
            "ca_created": self.ca_created,
        }


def _write_private(path: Path, data: bytes) -> None:
    path.write_bytes(data)
    try:  # Windows kennt keine 0600-Rechte – best effort.
        os.chmod(path, 0o600)
    except OSError:  # pragma: no cover - Windows/Container
        pass


def _new_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=3072)


def _san_names(hostname: str, ip_addresses: tuple[str, ...]) -> list[x509.GeneralName]:
    """DNS-/IP-SANs des Server-Zertifikats – inklusive Loopback.

    Caddy bedient neben ``SMEMO_PUBLIC_HOST`` auch ``https://localhost:443`` und
    ``https://127.0.0.1:443`` (siehe ``Caddyfile``). Fehlen diese Namen im
    Zertifikat, meldet der Browser dort einen Zertifikatsfehler, obwohl der
    Aufruf über HTTPS läuft.
    """
    # Nutzerangaben strikt prüfen: eine kaputte IP soll sofort auffallen und
    # nicht als DNS-Name im Zertifikat landen.
    requested: list[str] = []
    for raw in ip_addresses:
        value = (raw or "").strip()
        if not value:
            continue
        try:
            ipaddress.ip_address(value)
        except ValueError as exc:
            raise CertificateError(f"Ungültige IP-Adresse: {value}") from exc
        requested.append(value)

    names: list[x509.GeneralName] = []
    seen_dns = {hostname.lower()}
    seen_ips: set[str] = set()
    names.append(x509.DNSName(hostname))
    for value in (*LOOPBACK_HOSTS, *requested):
        try:
            address = ipaddress.ip_address(value)
        except ValueError:
            if value.lower() in seen_dns:
                continue
            seen_dns.add(value.lower())
            names.append(x509.DNSName(value))
            continue
        text = str(address)
        if text in seen_ips:
            continue
        seen_ips.add(text)
        names.append(x509.IPAddress(address))
    return names


def certificate_sans(
    certificate: x509.Certificate,
) -> tuple[set[str], set[str]]:
    """Tatsächliche SANs eines Zertifikats als (DNS-Namen, IP-Adressen)."""
    try:
        san = certificate.extensions.get_extension_for_class(
            x509.SubjectAlternativeName
        ).value
    except x509.ExtensionNotFound:
        return set(), set()
    dns = {str(name).lower() for name in san.get_values_for_type(x509.DNSName)}
    addresses = {str(item) for item in san.get_values_for_type(x509.IPAddress)}
    return dns, addresses


def certificate_covers(
    certificate: x509.Certificate,
    hostname: str,
    ip_addresses: tuple[str, ...],
) -> bool:
    """Deckt das Zertifikat Hostname und **alle** gewünschten IPs ab?

    Grundlage für die Wiederverwendung: ein vorhandenes Zertifikat darf nur
    dann bleiben, wenn es die aktuellen Eingaben aus dem Setup-Assistenten
    wirklich enthält. Sonst fehlen Domain/IP im Zertifikat, obwohl der
    Assistent sie angegeben hat.
    """
    dns, addresses = certificate_sans(certificate)
    if hostname.strip().lower() not in dns:
        return False
    for raw in ip_addresses:
        value = (raw or "").strip()
        if not value:
            continue
        try:
            wanted = str(ipaddress.ip_address(value))
        except ValueError:
            return False
        if wanted not in addresses:
            return False
    return True


def load_or_create_ca(
    directory: Path, request: CertificateRequest
) -> tuple[x509.Certificate, rsa.RSAPrivateKey, bool]:
    """Lädt die lokale CA oder legt sie einmalig an (idempotent)."""
    cert_path = directory / CA_CERT_NAME
    key_path = directory / CA_KEY_NAME
    if cert_path.is_file() and key_path.is_file():
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
        if not isinstance(key, rsa.RSAPrivateKey):
            raise CertificateError(f"CA-Schlüssel in {key_path} ist kein RSA-Schlüssel.")
        return cert, key, False

    key = _new_key()
    now = datetime.now(timezone.utc)
    subject = x509.Name(
        [
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, request.organization),
            x509.NameAttribute(NameOID.COMMON_NAME, "Smemo lokal CA"),
        ]
    )
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=max(365, request.days * 4)))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False
        )
        .sign(private_key=key, algorithm=hashes.SHA256())
    )
    directory.mkdir(parents=True, exist_ok=True)
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    _write_private(
        key_path,
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ),
    )
    return cert, key, True


def issue_server_certificate(
    directory: Path, request: CertificateRequest, *, force: bool = False
) -> CertificateBundle:
    """Erzeugt (oder erneuert) das Server-Zertifikat samt Exporten."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    ca_cert, ca_key, ca_created = load_or_create_ca(directory, request)

    server_cert_path = directory / SERVER_CERT_NAME
    if server_cert_path.is_file() and not force and not ca_created:
        existing = x509.load_pem_x509_certificate(server_cert_path.read_bytes())
        # Nur wiederverwenden, wenn das vorhandene Zertifikat die aktuellen
        # Eingaben (Hostname UND alle IPs) wirklich enthält. Sonst fehlen im
        # Zertifikat Domain/IP, obwohl der Setup-Assistent sie angegeben hat.
        still_valid = existing.not_valid_after_utc > datetime.now(
            timezone.utc
        ) + timedelta(days=30)
        if still_valid and certificate_covers(
            existing, request.hostname, request.ip_addresses
        ):
            return _bundle(directory, request, existing, ca_created)

    key = _new_key()
    now = datetime.now(timezone.utc)
    subject = x509.Name(
        [
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, request.organization),
            x509.NameAttribute(NameOID.COMMON_NAME, request.hostname),
        ]
    )
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=max(1, request.days)))
        .add_extension(
            x509.SubjectAlternativeName(_san_names(request.hostname, request.ip_addresses)),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=True,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_cert.public_key()),
            critical=False,
        )
    )
    certificate = builder.sign(private_key=ca_key, algorithm=hashes.SHA256())

    server_cert_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    _write_private(
        directory / SERVER_KEY_NAME,
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ),
    )
    return _bundle(directory, request, certificate, ca_created)


def _bundle(
    directory: Path,
    request: CertificateRequest,
    certificate: x509.Certificate,
    ca_created: bool,
) -> CertificateBundle:
    """Schreibt CA-Exporte (PEM/DER) und die PFX-Datei."""
    ca_cert_path = directory / CA_CERT_NAME
    ca_cert = x509.load_pem_x509_certificate(ca_cert_path.read_bytes())
    der_path = directory / CA_DER_NAME
    der_path.write_bytes(ca_cert.public_bytes(serialization.Encoding.DER))

    server_cert_path = directory / SERVER_CERT_NAME
    server_key_path = directory / SERVER_KEY_NAME
    server_cert = x509.load_pem_x509_certificate(server_cert_path.read_bytes())
    server_key = serialization.load_pem_private_key(
        server_key_path.read_bytes(), password=None
    )
    if not isinstance(server_key, rsa.RSAPrivateKey):
        raise CertificateError(
            f"Serverschlüssel in {server_key_path} ist kein RSA-Schlüssel."
        )

    pfx_path = directory / PFX_NAME
    _write_private(
        pfx_path,
        pkcs12.serialize_key_and_certificates(
            name=request.hostname.encode("utf-8"),
            key=server_key,
            cert=server_cert,
            cas=[ca_cert],
            encryption_algorithm=serialization.BestAvailableEncryption(
                (request.pfx_password or "smemo").encode("utf-8")
            ),
        ),
    )

    return CertificateBundle(
        directory=directory,
        ca_cert=ca_cert_path,
        ca_der=der_path,
        ca_key=directory / CA_KEY_NAME,
        server_cert=server_cert_path,
        server_key=server_key_path,
        pfx=pfx_path,
        # Aus dem Zertifikat gelesen (nicht aus dem Wunsch-Request): so kann die
        # Ausgabe/INSTALL.txt nie SANs behaupten, die nicht im Zertifikat stehen.
        hostname=_bundle_hostname(server_cert, request.hostname),
        ip_addresses=tuple(sorted(certificate_sans(server_cert)[1])),
        not_after=certificate.not_valid_after_utc,
        ca_created=ca_created,
    )


def _bundle_hostname(certificate: x509.Certificate, fallback: str) -> str:
    """Hostname des Bundles aus dem Zertifikat (Fallback: Wunsch-Hostname)."""
    dns_names, _ = certificate_sans(certificate)
    wanted = (fallback or "").strip()
    if wanted.lower() in dns_names:
        return wanted
    return sorted(dns_names)[0] if dns_names else wanted


def install_instructions(bundle: CertificateBundle) -> dict[str, str]:
    """Kurz-Anleitung je Plattform (die CA muss vertrauenswürdig sein)."""
    ca = bundle.ca_cert.name
    der = bundle.ca_der.name
    pfx = bundle.pfx.name
    host = bundle.hostname
    return {
        "windows": (
            f"1) {ca} doppelklicken -> \"Zertifikat installieren\".\n"
            "2) Speicherort \"Lokaler Computer\" -> \"Alle Zertifikate in folgendem Speicher speichern\".\n"
            "3) Durchsuchen -> \"Vertrauenswuerdige Stammzertifizierungsstellen\" -> Weiter -> Fertig.\n"
            "   Alternativ in der Eingabeaufforderung (als Administrator):\n"
            f"   certutil -addstore -f Root {ca}\n"
            f"4) Browser neu starten und https://{host}:8443 oeffnen.\n"
            f"   (Optional: {pfx} importieren, Passwort aus dem Setup.)"
        ),
        "linux": (
            f"1) CA kopieren:  sudo cp {ca} /usr/local/share/ca-certificates/smemo-ca.crt\n"
            "2) Aktivieren:   sudo update-ca-certificates\n"
            f"3) Testen:       curl --cacert {ca} https://{host}:8443/api/health\n"
            f"   Firefox/Chromium nutzen teils eigene Speicher: dort {ca} importieren."
        ),
        "macos": (
            f"1) {ca} doppelklicken -> Schluesselbundverwaltung -> System -> importieren.\n"
            "2) Zertifikat doppelklicken -> \"Vertrauen\" -> \"Immer vertrauen\".\n"
            "   Alternativ: sudo security add-trusted-cert -d -r trustRoot "
            f"-k /Library/Keychains/System.keychain {ca}\n"
            f"3) Browser neu starten und https://{host}:8443 oeffnen."
        ),
        "android": (
            f"1) {der} auf das Geraet kopieren (Kabel, Cloud, Mail).\n"
            "2) Einstellungen -> Sicherheit -> Verschluesselung & Anmeldedaten -> "
            "Zertifikat installieren -> \"CA-Zertifikat\".\n"
            f"3) {der} auswaehlen und bestaetigen (Geraetesperre noetig).\n"
            f"4) In der Smemo-App Serveradresse https://{host}:8443 eintragen.\n"
            "   Hinweis: Apps vertrauen Nutzer-CAs nur mit network_security_config."
        ),
        "ios": (
            f"1) {der} per AirDrop/Dateien auf das Geraet uebertragen und antippen -> "
            "\"Profil geladen\".\n"
            "2) Einstellungen -> Allgemein -> VPN & Geraeteverwaltung -> Profil -> Installieren.\n"
            "3) Einstellungen -> Allgemein -> Info -> Zertifikatsvertrauen -> "
            "\"Smemo lokal CA\" aktivieren.\n"
            f"4) In der Smemo-App Serveradresse https://{host}:8443 eintragen."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Smemo: lokale CA + Server-Zertifikat für den LAN-Betrieb erzeugen."
    )
    parser.add_argument("--host", default="smemo.lan", help="DNS-Name (Default: smemo.lan)")
    parser.add_argument(
        "--ip",
        action="append",
        default=[],
        help="IP-Adresse als SAN (mehrfach möglich), z. B. --ip 192.168.1.20",
    )
    parser.add_argument("--out", type=Path, default=Path("certs"), help="Zielordner (Default: certs)")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS, help="Gültigkeit in Tagen")
    parser.add_argument("--pfx-password", default="smemo", help="Passwort für die PFX-Datei")
    parser.add_argument("--force", action="store_true", help="Server-Zertifikat neu ausstellen")
    parser.add_argument(
        "--print-install-help", action="store_true", help="Installationsanleitung ausgeben"
    )
    args = parser.parse_args(argv)

    request = CertificateRequest(
        hostname=args.host,
        ip_addresses=tuple(args.ip),
        days=args.days,
        pfx_password=args.pfx_password,
    )
    bundle = issue_server_certificate(args.out, request, force=args.force)

    print(f"CA:      {bundle.ca_cert}  (neu angelegt: {bundle.ca_created})")
    print(f"Server:  {bundle.server_cert}")
    print(f"Key:     {bundle.server_key}")
    print(f"PFX:     {bundle.pfx}   (Passwort: {args.pfx_password})")
    print(f"Host:    {bundle.hostname}")
    if bundle.ip_addresses:
        print(f"IPs:     {', '.join(bundle.ip_addresses)}  (inkl. Loopback für Caddy)")
    if bundle.not_after:
        print(f"Gültig bis: {bundle.not_after.date().isoformat()}")
    if args.print_install_help:
        print()
        for platform, text in install_instructions(bundle).items():
            print(f"[{platform}]\n{text}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
