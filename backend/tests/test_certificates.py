"""Lokale CA + Server-Zertifikat (Setup-Assistent/LAN-Betrieb)."""

from __future__ import annotations

import ipaddress
from pathlib import Path

from cryptography import x509
from cryptography.x509.oid import ExtendedKeyUsageOID

from app.certificates import (
    CA_CERT_NAME,
    CA_DER_NAME,
    PFX_NAME,
    CertificateError,
    CertificateRequest,
    certificate_covers,
    install_instructions,
    issue_server_certificate,
)


def _san(bundle) -> x509.SubjectAlternativeName:
    """SAN-Erweiterung des tatsächlich geschriebenen Server-Zertifikats."""
    certificate = x509.load_pem_x509_certificate(bundle.server_cert.read_bytes())
    return certificate.extensions.get_extension_for_class(
        x509.SubjectAlternativeName
    ).value


def test_certificate_bundle_has_ca_and_sans(tmp_path: Path) -> None:
    bundle = issue_server_certificate(
        tmp_path / "certs",
        CertificateRequest(hostname="smemo.lan", ip_addresses=("192.168.1.20",)),
    )
    assert bundle.ca_cert.is_file()
    assert bundle.ca_der.is_file()
    assert bundle.server_cert.is_file()
    assert bundle.server_key.is_file()
    assert bundle.pfx.is_file()
    assert bundle.ca_created is True

    ca = x509.load_pem_x509_certificate(bundle.ca_cert.read_bytes())
    constraints = ca.extensions.get_extension_for_class(x509.BasicConstraints)
    assert constraints.value.ca is True

    server = x509.load_pem_x509_certificate(bundle.server_cert.read_bytes())
    san = server.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert "smemo.lan" in san.get_values_for_type(x509.DNSName)
    addresses = san.get_values_for_type(x509.IPAddress)
    assert ipaddress.ip_address("192.168.1.20") in addresses

    usages = server.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert ExtendedKeyUsageOID.SERVER_AUTH in usages
    # Das Server-Zertifikat ist von der lokalen CA signiert.
    assert server.issuer == ca.subject
    assert server.not_valid_after_utc > ca.not_valid_before_utc


def test_ca_is_reused_and_certificate_reissued(tmp_path: Path) -> None:
    directory = tmp_path / "certs"
    request = CertificateRequest(hostname="smemo.lan")
    first = issue_server_certificate(directory, request)
    ca_bytes = first.ca_cert.read_bytes()
    first_cert = first.server_cert.read_bytes()

    second = issue_server_certificate(directory, request)
    assert second.ca_created is False
    assert second.ca_cert.read_bytes() == ca_bytes
    # Gültiges Zertifikat wird wiederverwendet (nicht neu ausgestellt).
    assert second.server_cert.read_bytes() == first_cert

    third = issue_server_certificate(directory, request, force=True)
    assert third.server_cert.read_bytes() != first_cert
    assert third.ca_cert.read_bytes() == ca_bytes


def test_invalid_ip_is_rejected(tmp_path: Path) -> None:
    try:
        issue_server_certificate(
            tmp_path / "certs", CertificateRequest(hostname="smemo.lan", ip_addresses=("999.1.1.1",))
        )
    except CertificateError as exc:
        assert "Ungültige IP-Adresse" in str(exc)
    else:  # pragma: no cover - darf nicht passieren
        raise AssertionError("Ungültige IP-Adresse wurde akzeptiert")


def test_install_instructions_cover_all_platforms(tmp_path: Path) -> None:
    bundle = issue_server_certificate(tmp_path / "certs", CertificateRequest(hostname="smemo.lan"))
    texts = install_instructions(bundle)
    assert set(texts) == {"windows", "linux", "macos", "android", "ios"}
    for text in texts.values():
        assert CA_CERT_NAME in text or CA_DER_NAME in text
    assert PFX_NAME in texts["windows"]
    assert "update-ca-certificates" in texts["linux"]
    assert "Zertifikatsvertrauen" in texts["ios"]


def test_changed_ip_reissues_certificate(tmp_path: Path) -> None:
    """Regression: Eine im Assistenten neu angegebene IP muss im Zertifikat landen.

    Vorher blieb ein vorhandenes, noch gültiges Zertifikat liegen – Domain/IP
    fehlten anschließend, obwohl der Assistent sie angegeben hatte.
    """
    directory = tmp_path / "certs"
    first = issue_server_certificate(directory, CertificateRequest(hostname="smemo.lan"))
    first_bytes = first.server_cert.read_bytes()

    second = issue_server_certificate(
        directory,
        CertificateRequest(hostname="smemo.lan", ip_addresses=("192.168.1.20",)),
    )
    assert second.server_cert.read_bytes() != first_bytes
    addresses = _san(second).get_values_for_type(x509.IPAddress)
    assert ipaddress.ip_address("192.168.1.20") in addresses
    # Die Ausgabe spiegelt das Zertifikat, nicht den Wunsch.
    assert "192.168.1.20" in second.ip_addresses


def test_changed_hostname_reissues_certificate(tmp_path: Path) -> None:
    directory = tmp_path / "certs"
    issue_server_certificate(directory, CertificateRequest(hostname="smemo.lan"))

    bundle = issue_server_certificate(
        directory, CertificateRequest(hostname="smemo.example.org")
    )
    dns_names = _san(bundle).get_values_for_type(x509.DNSName)
    assert "smemo.example.org" in dns_names
    assert bundle.hostname == "smemo.example.org"


def test_certificate_covers_loopback_for_caddy(tmp_path: Path) -> None:
    """Caddy liefert dasselbe Zertifikat auch für localhost/127.0.0.1 aus."""
    bundle = issue_server_certificate(
        tmp_path / "certs", CertificateRequest(hostname="smemo.lan")
    )
    san = _san(bundle)
    assert "localhost" in san.get_values_for_type(x509.DNSName)
    addresses = san.get_values_for_type(x509.IPAddress)
    assert ipaddress.ip_address("127.0.0.1") in addresses
    assert ipaddress.ip_address("::1") in addresses


def test_certificate_covers_reports_missing_entries(tmp_path: Path) -> None:
    """Nur ein Zertifikat mit passenden SANs darf wiederverwendet werden."""
    bundle = issue_server_certificate(
        tmp_path / "certs", CertificateRequest(hostname="smemo.lan")
    )
    certificate = x509.load_pem_x509_certificate(bundle.server_cert.read_bytes())
    assert certificate_covers(certificate, "smemo.lan", ())
    assert certificate_covers(certificate, "SMEMO.LAN", ("127.0.0.1",))
    assert not certificate_covers(certificate, "andere.lan", ())
    assert not certificate_covers(certificate, "smemo.lan", ("192.168.1.20",))
