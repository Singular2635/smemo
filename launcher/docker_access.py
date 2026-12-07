"""Docker-Befehle mit den nötigen Rechten ausführen (Linux: Gruppe ``docker``).

Nach ``sudo usermod -aG docker $USER`` steht der Benutzer zwar in ``/etc/group``,
die **laufende Sitzung** kennt die Gruppe aber erst nach einer neuen Anmeldung.
Bis dahin scheitert ``docker info`` mit „permission denied“, obwohl der Daemon
läuft.

Damit Smemo trotzdem sofort startet, wird der Docker-Befehl bei Bedarf über
``sg docker -c "…"`` ausgeführt: Das fragt kein Passwort (der Benutzer ist ja
bereits eingetragen) und verschafft dem Prozess die Gruppe. Die Vorinstallation
nutzt zusätzlich ``sudo -n``, wenn (noch) kein Gruppeneintrag existiert.

Der Launcher und die Vorinstallation nutzen dieselbe Erkennung, damit nach dem
Installieren **kein** Ab- und Anmelden nötig ist.
"""

from __future__ import annotations

import getpass
import os
import shlex
import shutil
from collections.abc import Sequence

GROUP = "docker"
#: ``sg docker -c "<Befehl>"`` – braucht eine Shell-Zeile, keine Argumentliste.
GROUP_PREFIX: tuple[str, ...] = ("sg", GROUP, "-c")
#: Meldungen des Daemons, wenn der Socket nicht zugänglich ist.
DENIED_MARKERS = ("permission denied", "zugriff verweigert")


def permission_denied(text: str) -> bool:
    """Steckt in der Ausgabe „kein Zugriff auf den Docker-Socket“?"""
    lowered = (text or "").lower()
    return any(marker in lowered for marker in DENIED_MARKERS)


def group_gid() -> int | None:
    """GID der Gruppe ``docker`` (``None``, wenn es sie nicht gibt)."""
    try:
        import grp
    except ImportError:  # Windows/macOS ohne grp
        return None
    try:
        return int(grp.getgrnam(GROUP).gr_gid)
    except KeyError:
        return None


def group_active() -> bool:
    """Gehört die Gruppe ``docker`` **diesem** Prozess schon (Sitzung aktuell)?"""
    gid = group_gid()
    if gid is None:
        return False
    try:
        return gid == os.getgid() or gid in os.getgroups()
    except (AttributeError, OSError):
        return False


def user_name() -> str:
    """Benutzername (für den Eintrag in ``/etc/group``)."""
    for source in (os.environ.get("USER"), os.environ.get("LOGNAME")):
        if source:
            return str(source)
    try:
        return getpass.getuser()
    except Exception:  # noqa: BLE001 - kein Benutzer ermittelbar
        return ""


def member_of_group(user: str | None = None) -> bool:
    """Steht der Benutzer in ``/etc/group`` bei der Gruppe ``docker``?"""
    try:
        import grp
    except ImportError:
        return False
    try:
        entry = grp.getgrnam(GROUP)
    except KeyError:
        return False
    name = user or user_name()
    return bool(name) and name in entry.gr_mem


def sg_available() -> bool:
    """Ist ``sg`` vorhanden (Paket ``login``/``shadow``)?"""
    return shutil.which("sg") is not None


def wrap(command: Sequence[str], prefix: Sequence[str] = ()) -> list[str]:
    """Befehl mit Prefix bauen (``sg docker -c`` erwartet **eine** Zeile)."""
    argv = [str(part) for part in command]
    if not prefix:
        return argv
    if tuple(prefix[-1:]) == ("-c",):
        return [*prefix, shlex.join(argv)]
    return [*prefix, *argv]


def pending_note() -> str:
    """Kurzer Hinweis, wenn die Gruppe erst nach der Anmeldung greift."""
    return (
        "Die Gruppe „docker“ ist eingetragen, in dieser Sitzung aber noch nicht aktiv – "
        "Smemo nutzt sie automatisch (ohne Abmelden)."
    )
