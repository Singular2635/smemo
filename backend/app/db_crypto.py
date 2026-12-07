"""Feld-Verschlüsselung für SQLite-Texte (Stufe 3).

Versiegelt werden **inhaltliche** Spalten (Transkripte, Analysen, Titel,
Sprecher-Labels, Profilnamen, Prompt-Texte, Ereignis-Meldungen). Technische
Spalten (IDs, Status, Zeitstempel, Pfade, Zahlen) bleiben Klartext – sonst wären
Queries, Sortierung und Diagnose unmöglich.

* **AAD** bindet an Tabelle und Spalte (``db:<tabelle>:<spalte>``): ein
  Ciphertext lässt sich nicht in eine andere Spalte kopieren. Ein zeilenweises
  Vertauschen innerhalb derselben Spalte erkennt das Format nicht – wer die
  SQLite-Datei schreiben darf, hat ohnehin Vollzugriff (dokumentiertes Restrisiko).
* **Klartext-Altbestand** bleibt lesbar (``open_text`` liefert ihn unverändert),
  neue/aktualisierte Werte werden versiegelt.
* Abschaltbar über ``encrypt_fields`` (config.json / ``SMEMO_ENCRYPT_FIELDS``).
"""

from __future__ import annotations

from .crypto import is_envelope, open_text, seal_text

SEALED_COLUMNS: dict[str, tuple[str, ...]] = {
    "sessions": ("title",),
    "segments": ("text", "speaker_label"),
    "speaker_clusters": ("label",),
    "voice_profiles": ("name",),
    "analyses": ("content",),
    "events": ("message",),
    "custom_prompts": ("title", "description", "body"),
}


def sealed_columns(table: str) -> tuple[str, ...]:
    """Spalten, die für ``table`` versiegelt werden."""
    return SEALED_COLUMNS.get(table, ())


class FieldCodec:
    """Versiegelt/entsiegelt Textspalten mit dem aus dem Master-Key abgeleiteten Schlüssel."""

    __slots__ = ("key", "key_id", "enabled")

    def __init__(self, key: bytes, *, key_id: str = "", enabled: bool = True) -> None:
        self.key = key
        self.key_id = key_id
        self.enabled = bool(enabled) and len(key) == 32

    @classmethod
    def disabled(cls) -> "FieldCodec":
        """Codec ohne Wirkung (Tests, Werkzeuge, ``encrypt_fields=false``)."""
        return cls(b"\x00" * 32, enabled=False)

    @staticmethod
    def aad(table: str, column: str) -> str:
        return f"db:{table}:{column}"

    def seal(self, table: str, column: str, value: object) -> object:
        """Versiegelt ``value`` (idempotent: Envelopes bleiben unverändert)."""
        if not self.enabled or not isinstance(value, str) or not value:
            return value
        if is_envelope(value):
            return value
        return seal_text(
            self.key, value, aad=self.aad(table, column), key_id=self.key_id
        )

    def open(self, table: str, column: str, value: object) -> object:
        """Entschlüsselt ``value``; Klartext (Altbestand) kommt unverändert zurück."""
        if not self.enabled or not isinstance(value, str) or not value:
            return value
        if not is_envelope(value):
            return value
        return open_text(self.key, value, aad=self.aad(table, column))


__all__ = ["FieldCodec", "SEALED_COLUMNS", "sealed_columns"]
