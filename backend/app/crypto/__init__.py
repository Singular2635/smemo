"""Verschlüsselung: Master-Key, Schlüsselhierarchie und Feld-/Datei-Sealing.

Aufbau (Envelope-Verschlüsselung):

* **Master-Key** (32 Byte) liegt *außerhalb* der Datenbank – standardmäßig in
  ``<data>/keys/master.key`` (Dateirechte 0600) oder als Docker-Secret über
  ``SMEMO_MASTER_KEY_FILE``.
* **KEK** = HKDF(SHA-256) aus dem Master-Key.
* **DEK** = zufälliger 32-Byte-Datenschlüssel **je Benutzer**, mit dem KEK
  verpackt (AES-256-GCM) in ``users.dek_wrapped`` gespeichert.

Damit sind Passwort-Reset, Schlüsselrotation und spätere Datei-/Feld-
verschlüsselung ohne Neuverschlüsselung aller Daten möglich.
"""

from .files import is_sealed_file, open_bytes, open_file, seal_bytes, seal_file
from .keys import CryptoError, Keyring
from .sealing import is_envelope, open_text, seal_text

__all__ = [
    "CryptoError",
    "Keyring",
    "is_envelope",
    "is_sealed_file",
    "open_bytes",
    "open_file",
    "open_text",
    "seal_bytes",
    "seal_file",
    "seal_text",
]
