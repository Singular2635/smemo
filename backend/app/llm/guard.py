"""Local-Only-Guard für LLM-Endpunkte.

Smemo soll zu 100 % lokal arbeiten. Deshalb wird eine Ollama-URL nur akzeptiert,
wenn sie auf Loopback, ein privates Netz, einen Container-Servicenamen oder
``host.docker.internal`` zeigt. Externe Hosts erfordern ein bewusstes Opt-in
(``SMEMO_ALLOW_REMOTE_LLM=true``) – dann kann Datenabfluss stattfinden.
"""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

LOCAL_HOSTNAMES = {"localhost", "127.0.0.1", "::1", "ollama", "host.docker.internal"}


def is_local_llm_url(url: str, *, allow_remote: bool = False) -> tuple[bool, str]:
    """Gibt ``(erlaubt, begründung)`` zurück."""
    if allow_remote:
        return True, "Remote-Endpunkte sind explizit erlaubt (SMEMO_ALLOW_REMOTE_LLM=true)."
    parsed = urlparse(url or "")
    if parsed.scheme not in {"http", "https"}:
        return False, "Nur http(s)-URLs werden unterstützt."
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "URL ohne Host."
    if host in LOCAL_HOSTNAMES:
        return True, "Lokaler Endpunkt."
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None:
        if address.is_loopback or address.is_private:
            return True, "Loopback/privates Netz."
        return False, (
            "Öffentliche IP-Adressen sind blockiert. Für Remote-Ollama "
            "SMEMO_ALLOW_REMOTE_LLM=true setzen."
        )
    if "." not in host:
        # z. B. Docker-Servicename "ollama" in einem Compose-Netz
        return True, "Interner Container-Hostname."
    return False, (
        "Externe Hostnamen sind blockiert. Für Remote-Ollama "
        "SMEMO_ALLOW_REMOTE_LLM=true setzen."
    )
