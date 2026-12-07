"""Docker-Befehle mit den nötigen Rechten ausführen (Linux: Gruppe ``docker``).

Nach ``sudo usermod -aG docker $USER`` steht der Benutzer zwar in ``/etc/group``,
die **laufende Sitzung** kennt die Gruppe aber erst nach einer neuen Anmeldung.
Bis dahin scheitert ``docker info`` mit „permission denied“, obwohl der Daemon
läuft.

Die Entscheidung trifft **``scripts/docker-access.sh``** – dasselbe Skript nutzen
auch ``scripts/pre-install.sh`` und ``scripts/preinstall.py``. Damit ist das
Verhalten überall gleich und es gibt nur *eine* Stelle zu pflegen. Dieses Modul
fragt dort ``prefix`` ab und baut die Befehle (``sg docker -c "…"``,
``sudo -n …`` oder direkt). Fehlt das Skript, greift eine Python-Ersatzlogik mit
denselben Regeln.
"""

from __future__ import annotations

import getpass
import os
import shlex
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

GROUP = "docker"

DIRECT = "direct"
GROUP_ACCESS = "sg"
SUDO = "sudo"
DENIED = "denied"
STOPPED = "stopped"
MISSING = "none"
#: Zustände, mit denen Smemo arbeiten kann.
USABLE = (DIRECT, GROUP_ACCESS, SUDO)
#: Meldungen des Daemons, wenn der Socket nicht zugänglich ist.
DENIED_MARKERS = (
    "permission denied",
    "zugriff verweigert",
    "access is denied",
)

#: ``probe(["docker", "info"]) -> (Rückgabecode, Ausgabe)``.
Probe = Callable[[Sequence[str]], tuple[int, str]]


@dataclass(frozen=True, slots=True)
class Access:
    """Ergebnis der Zugriffsprüfung."""

    kind: str = MISSING
    group: str = GROUP

    @property
    def usable(self) -> bool:
        return self.kind in USABLE


def permission_denied(text: str) -> bool:
    """Steckt in der Ausgabe „kein Zugriff auf den Docker-Socket“?"""
    lowered = (text or "").lower()
    return any(marker in lowered for marker in DENIED_MARKERS)


def script_path(root: Path | str | None = None) -> Path:
    """Pfad zu ``scripts/docker-access.sh`` (Projektordner)."""
    base = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    return base / "scripts" / "docker-access.sh"


def parse(text: str) -> Access | None:
    """Ausgabe von ``docker-access.sh prefix`` lesen (``None`` = unbrauchbar)."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if not lines:
        return None
    value = lines[-1]
    if value in (DIRECT, SUDO, DENIED, STOPPED, MISSING):
        return Access(value)
    if value.startswith(f"{GROUP_ACCESS}:"):
        return Access(GROUP_ACCESS, value.split(":", 1)[1].strip() or GROUP)
    return None


def resolve(probe: Probe, *, script: Path | None = None, root: Path | None = None) -> Access:
    """Docker-Zugriff bestimmen: Skript fragen, sonst Python-Ersatzlogik.

    Das Skript wird **relativ** zum Projektordner aufgerufen (``bash
    scripts/docker-access.sh prefix``): Windows-Pfade wie ``C:\\…`` versteht
    eine POSIX-Shell (Git Bash/WSL) nicht. ``probe`` muss daher mit
    ``cwd=<Projektordner>`` ausgeführt werden.
    """
    base = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    path = Path(script) if script is not None else script_path(base)
    if path.is_file() and shutil.which("bash"):
        try:
            argument = path.relative_to(base).as_posix()
        except ValueError:
            argument = str(path)
        code, text = probe(["bash", argument, "prefix"])
        access = parse(text)
        if access is not None and (access.usable or code != 127):
            return access
    return _resolve_fallback(probe)


def _resolve_fallback(probe: Probe) -> Access:
    """Gleiche Regeln wie ``docker-access.sh`` – ohne bash/Projektordner."""
    if probe(["docker", "--version"])[0] != 0:
        return Access(MISSING)
    code, text = probe(["docker", "info"])
    if code == 0:
        return Access(DIRECT)
    if not permission_denied(text):
        return Access(STOPPED)
    if not group_active() and member_of_group():
        if sg_available() and probe(["sg", GROUP, "-c", "docker info"])[0] == 0:
            return Access(GROUP_ACCESS, GROUP)
    if sudo_available() and probe(["sudo", "-n", "docker", "info"])[0] == 0:
        return Access(SUDO)
    return Access(DENIED)


def command(args: Sequence[str], access: Access) -> list[str]:
    """Befehl mit dem passenden Prefix bauen."""
    argv = [str(part) for part in args]
    if access.kind == GROUP_ACCESS:
        return ["sg", access.group or GROUP, "-c", shlex.join(argv)]
    if access.kind == SUDO:
        return ["sudo", "-n", *argv]
    return argv


def pending_note() -> str:
    """Hinweis, wenn die Gruppe erst nach der Anmeldung greift."""
    return (
        "Die Gruppe „docker“ ist eingetragen, in dieser Sitzung aber noch nicht "
        "aktiv – Smemo nutzt sie automatisch (ohne Abmelden)."
    )


def explain(access: Access) -> str:
    """Kurztext für Protokoll/Statuszeile."""
    if access.kind == DIRECT:
        return "Docker-Zugriff: direkt"
    if access.kind == GROUP_ACCESS:
        return f"Docker-Zugriff: über die Gruppe „{access.group}“ (ohne Neuanmeldung)"
    if access.kind == SUDO:
        return "Docker-Zugriff: über „sudo -n“"
    if access.kind == STOPPED:
        return "Docker-Daemon läuft nicht"
    if access.kind == MISSING:
        return "Docker ist nicht installiert"
    return "Docker-Socket verweigert den Zugriff"


# -- Ersatzlogik (nur wenn ``scripts/docker-access.sh`` fehlt) ----------------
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
    """Gehört die Gruppe ``docker`` **diesem** Prozess schon?"""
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
    """Ist ``sg`` vorhanden (Paket ``login``/``shadow-utils``)?"""
    return shutil.which("sg") is not None


def sudo_available() -> bool:
    """Ist ``sudo`` vorhanden?"""
    return shutil.which("sudo") is not None
