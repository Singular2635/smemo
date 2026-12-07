#!/usr/bin/env bash
# Smemo-Vorinstallation (Linux/macOS): Systempakete installieren, danach alles
# Projektlokale anlegen (siehe scripts/preinstall.py) und das Backend starten.
#
#   ./scripts/pre-install.sh                 # Docker + Tkinter + ffmpeg + Projekt + Start
#   ./scripts/pre-install.sh --runtime podman
#   ./scripts/pre-install.sh --skip-system   # nur der Projekt-Teil
#   ./scripts/pre-install.sh --skip start    # ohne Backend-Start
#   ./scripts/pre-install.sh --fix-access    # nur den Docker-Zugriff einrichten
#   ./scripts/pre-install.sh --dry-run       # nur zeigen, nichts ändern
#   ./scripts/pre-install.sh --check         # nur prüfen
#
# Nach dem Lauf startet ./smemo.sh den Launcher – ohne Ab- und Anmelden, auch
# wenn die Gruppe "docker" in dieser Sitzung noch nicht aktiv ist (dafür sorgt
# scripts/docker-access.sh). Alles, was nicht hier steht (z. B. --skip models),
# geht an preinstall.py.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
ROOT="$PWD"

ASSUME_YES=0
SKIP_SYSTEM=0
DRY_RUN=0
NO_BUILD_TOOLS=0
NO_ACCESS_FIX=0
FIX_ACCESS_ONLY=0
RUNTIME="auto"       # auto | docker | podman | none
EXTRA=""             # Weitergabe an preinstall.py

usage() {
  sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -y|--yes) ASSUME_YES=1; shift ;;
    --skip-system) SKIP_SYSTEM=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --no-build-tools) NO_BUILD_TOOLS=1; shift ;;
    --no-access-fix) NO_ACCESS_FIX=1; shift ;;
    --fix-access) FIX_ACCESS_ONLY=1; shift ;;
    --runtime) RUNTIME="${2:?--runtime braucht einen Wert}"; shift 2 ;;
    --check) SKIP_SYSTEM=1; EXTRA="$EXTRA --check"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) EXTRA="$EXTRA $1"; shift ;;
  esac
done

say()  { printf '%s\n' "$*"; }
head() { printf '\n== %s ==\n' "$*"; }
warn() { printf '[!!]   %s\n' "$*"; }
die()  { printf '[xx]   %s\n' "$*" >&2; exit 1; }

run() {
  if [[ "$DRY_RUN" == "1" ]]; then
    printf '       $ %s\n' "$*"
    return 0
  fi
  printf '       $ %s\n' "$*"
  "$@"
}

ACCESS_SCRIPT="$ROOT/scripts/docker-access.sh"

# --fix-access: nur den Docker-Zugriff einrichten (braucht sudo, richtet die
# Gruppe ein und verifiziert sie – ohne Ab- und Anmelden).
if [[ "$FIX_ACCESS_ONLY" == "1" ]]; then
  [[ -f "$ACCESS_SCRIPT" ]] || die "scripts/docker-access.sh fehlt"
  exec bash "$ACCESS_SCRIPT" fix
fi

# --- Python mit venv finden -------------------------------------------------
find_python() {
  local candidate version
  for candidate in ${PYTHON:-} python3 python3.13 python3.12 python3.11 python3.10 python; do
    command -v "$candidate" >/dev/null 2>&1 || continue
    version=$("$candidate" -c 'import sys, venv; print("%d.%d" % sys.version_info[:2])' 2>/dev/null) || continue
    case "$version" in
      3.1[0-9]|3.[2-9][0-9]) printf '%s' "$candidate"; return 0 ;;
    esac
  done
  return 1
}

# --- Distribution und Pakete erkennen ---------------------------------------
detect_pm() {
  if [[ "$(uname -s)" == "Darwin" ]]; then PM=brew
  elif command -v apt-get >/dev/null 2>&1; then PM=apt
  elif command -v dnf >/dev/null 2>&1; then PM=dnf
  elif command -v yum >/dev/null 2>&1; then PM=yum
  elif command -v pacman >/dev/null 2>&1; then PM=pacman
  elif command -v zypper >/dev/null 2>&1; then PM=zypper
  else PM=""; fi
}

SUDO=""
if [[ "$(id -u)" != "0" ]] && command -v sudo >/dev/null 2>&1; then SUDO="sudo"; fi

# Ziel-Benutzer für Dateirechte: bei "sudo ./scripts/pre-install.sh" ist das der
# aufrufende Benutzer (SUDO_USER), nicht root.
OWNER_UID="$(id -u)"
OWNER_GID="$(id -g)"
if [[ -n "${SUDO_USER:-}" && "$SUDO_USER" != "root" ]]; then
  OWNER_UID="$(id -u "$SUDO_USER" 2>/dev/null || echo "$OWNER_UID")"
  OWNER_GID="$(id -g "$SUDO_USER" 2>/dev/null || echo "$OWNER_GID")"
fi

install_packages() {
  local build_pkgs=""
  if [[ "$NO_BUILD_TOOLS" != "1" ]]; then
    case "$PM" in
      apt) build_pkgs="python3-dev build-essential" ;;
      dnf|yum|zypper) build_pkgs="gcc python3-devel" ;;
      pacman) build_pkgs="base-devel" ;;
    esac
  fi
  case "$PM" in
    apt)
      run $SUDO apt-get update -y
      # build-essential/python3-dev nur, falls ein Paket ohne Wheel gebaut werden muss.
      # shellcheck disable=SC2086
      run $SUDO apt-get install -y --no-install-recommends python3 python3-venv python3-pip python3-tk ffmpeg ca-certificates curl $build_pkgs
      ;;
    dnf)  run $SUDO dnf install -y python3 python3-pip python3-tkinter ffmpeg ca-certificates curl $build_pkgs ;;
    yum)  run $SUDO yum install -y python3 python3-pip python3-tkinter ffmpeg ca-certificates curl $build_pkgs ;;
    pacman) run $SUDO pacman -S --needed --noconfirm python tk ffmpeg ca-certificates curl $build_pkgs ;;
    zypper) run $SUDO zypper --non-interactive install python3 python3-tk ffmpeg ca-certificates curl $build_pkgs ;;
    brew) run brew install python@3.12 ffmpeg ;;
    *) die "Kein bekannter Paketmanager gefunden. Bitte python3, python3-venv, python3-tk, ffmpeg und Docker manuell installieren." ;;
  esac
}

install_runtime() {
  [[ "$RUNTIME" == "none" ]] && { warn "Container-Laufzeit übersprungen (--runtime none)"; return 0; }
  say "Container-Laufzeit: $RUNTIME"
  case "$PM" in
    apt)
      run $SUDO apt-get install -y --no-install-recommends docker.io || warn "docker.io nicht installierbar – bitte Docker-Doku nutzen"
      run $SUDO apt-get install -y --no-install-recommends docker-compose-v2 || \
        run $SUDO apt-get install -y --no-install-recommends docker-compose-plugin || \
        warn "Compose-Plugin fehlt – ggf. Docker-Repository einrichten"
      ;;
    dnf)   run $SUDO dnf install -y docker docker-compose-plugin || warn "Docker nicht installierbar" ;;
    yum)   run $SUDO yum install -y docker || warn "Docker nicht installierbar" ;;
    pacman) run $SUDO pacman -S --needed --noconfirm docker docker-compose || warn "Docker nicht installierbar" ;;
    zypper) run $SUDO zypper --non-interactive install docker docker-compose || warn "Docker nicht installierbar" ;;
    brew)  warn "Docker Desktop für macOS bitte manuell installieren: brew install --cask docker" ;;
  esac
}

# --- Hauptablauf -------------------------------------------------------------
head "Systempakete"
detect_pm
say "Paketmanager: ${PM:-unbekannt}"

if [[ "$SKIP_SYSTEM" == "1" ]]; then
  say "übersprungen (--skip-system)"
elif [[ -z "$PM" ]]; then
  die "Kein Paketmanager gefunden. Bitte manuell installieren: python3, python3-venv, python3-tk, ffmpeg, Docker."
else
  install_packages
  install_runtime
fi

# Docker-Dienst starten. Rechte, Gruppe und Verifikation regelt ausschließlich
# scripts/docker-access.sh – dieselbe Logik nutzen Launcher und preinstall.py
# (deshalb funktioniert es sofort, ohne Ab- und Anmelden).
if [[ "$(uname -s)" == "Linux" && "$SKIP_SYSTEM" != "1" ]] && command -v systemctl >/dev/null 2>&1; then
  run $SUDO systemctl enable --now docker 2>/dev/null || warn "docker-Dienst konnte nicht gestartet werden"
fi

head "Docker-Zugriff"
if ! command -v docker >/dev/null 2>&1 && ! command -v podman >/dev/null 2>&1; then
  warn "Weder docker noch podman gefunden – Backend kann nur lokal laufen"
elif [[ ! -f "$ACCESS_SCRIPT" ]]; then
  warn "scripts/docker-access.sh fehlt – Docker-Zugriff wird nicht geprüft"
elif [[ "$DRY_RUN" == "1" ]]; then
  say "würde ausführen: bash $ACCESS_SCRIPT check && bash $ACCESS_SCRIPT fix"
elif [[ "$NO_ACCESS_FIX" == "1" ]]; then
  bash "$ACCESS_SCRIPT" check || warn "Docker-Zugriff noch nicht nutzbar (--no-access-fix)"
else
  # check = Ist-Zustand, fix = Gruppe/Socket-Rechte einrichten und verifizieren
  bash "$ACCESS_SCRIPT" check || true
  run bash "$ACCESS_SCRIPT" fix || warn "Docker-Zugriff konnte nicht automatisch eingerichtet werden"
fi

# Bind-Mounts ./data und ./models: Der Container läuft mit deiner UID/GID
# (SMEMO_RUN_UID/SMEMO_RUN_GID in .env). Dateien aus früheren Läufen können dem
# Image-Benutzer 10001 gehören – dann scheitert der Start mit „Permission denied“.
if [[ "$(uname -s)" == "Linux" && "$DRY_RUN" != "1" ]]; then
  for folder in data models; do
    [[ -d "$folder" ]] || continue
    if [[ -n "$(find "$folder" ! -user "$OWNER_UID" -print -quit 2>/dev/null)" ]]; then
      warn "$folder enthält Dateien eines anderen Benutzers – übernehme sie auf $OWNER_UID:$OWNER_GID"
      if run $SUDO chown -R "$OWNER_UID:$OWNER_GID" "$folder"; then
        say "  Rechte angepasst: $folder"
      else
        warn "  chown fehlgeschlagen – bitte manuell: sudo chown -R $OWNER_UID:$OWNER_GID $folder"
      fi
    fi
  done
fi

# PyPI erreichbar? Sonst scheitert gleich die Client-Installation.
if command -v curl >/dev/null 2>&1; then
  if curl -fsS --max-time 8 -o /dev/null https://pypi.org/simple/ 2>/dev/null; then
    say "PyPI: erreichbar"
  else
    warn "PyPI nicht erreichbar – Proxy/Internet prüfen (HTTPS_PROXY) oder anderen Index nutzen:"
    warn "  ./scripts/pre-install.sh --pip-index https://pypi.local/simple"
  fi
fi
if [[ -n "${PIP_INDEX_URL:-}" ]]; then
  say "pip-Index aus PIP_INDEX_URL: $PIP_INDEX_URL"
  EXTRA="$EXTRA --pip-index $PIP_INDEX_URL"
fi

head "Python und Tkinter prüfen"
PYTHON_BIN="$(find_python)" || die "Kein Python 3.10+ mit venv-Modul gefunden.
Hilfe: python3-venv installieren (Debian/Ubuntu) bzw. 'brew install python' (macOS)."
say "Python: $PYTHON_BIN ($("$PYTHON_BIN" --version 2>&1))"
PY_MINOR_VER="$("$PYTHON_BIN" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null)"
case "$PY_MINOR_VER" in
  3.1[0-3]) ;;
  *) warn "Python $PY_MINOR_VER ist neuer als 3.13 – fertige Pakete (numpy, soundcard) fehlen oft."
     warn "  Empfehlung: sudo apt install python3.12 python3.12-venv python3-tk" ;;
esac

# Das Modul 'venv' ist auch ohne 'ensurepip' importierbar (Debian!). Getestet wird
# deshalb die echte Erzeugung – aber OHNE pip: das klappt auch ohne
# python3.X-venv. pip wird beim Projekt-Schritt über ensurepip/get-pip nachgezogen.
verify_venv() {
  local tmp
  tmp="$(mktemp -d 2>/dev/null)" || return 1
  if "$1" -m venv --without-pip "$tmp/probe" >/dev/null 2>&1; then
    rm -rf "$tmp"
    return 0
  fi
  rm -rf "$tmp"
  return 1
}

has_ensurepip() {
  "$1" -c 'import ensurepip' >/dev/null 2>&1 || return 1
  "$1" -m ensurepip --version >/dev/null 2>&1 || return 1
  return 0
}

if ! verify_venv "$PYTHON_BIN"; then
  PY_MINOR="$("$PYTHON_BIN" -c 'import sys; print(sys.version_info[1])' 2>/dev/null)"
  VENV_PKG="python3.${PY_MINOR}-venv"
  warn "venv lässt sich gar nicht anlegen (Paket python3-venv fehlt)."
  if [[ "$SKIP_SYSTEM" != "1" && -n "$PM" ]]; then
    say "Installiere venv-Paket nach (${VENV_PKG} / python3-venv) ..."
    case "$PM" in
      apt) run $SUDO apt-get install -y --no-install-recommends "$VENV_PKG" python3-venv || true ;;
      dnf|yum) run $SUDO dnf install -y python3-pip || true ;;
      pacman) run $SUDO pacman -S --needed --noconfirm python || true ;;
      zypper) run $SUDO zypper --non-interactive install python3-pip || true ;;
      brew) run brew install python || true ;;
    esac
  fi
  verify_venv "$PYTHON_BIN" || die "venv lässt sich nicht anlegen.
Hilfe:
  * Debian/Ubuntu: sudo apt install python3-venv ${VENV_PKG}
  * Fedora:        sudo dnf install python3 python3-pip
  * Arch:          sudo pacman -S python
  * Prüfen:        \"$PYTHON_BIN\" -m venv /tmp/probe && rm -rf /tmp/probe"
  say "venv: funktioniert jetzt"
else
  say "venv: Erzeugung funktioniert"
fi

# ensurepip ist nur für pip nötig. Fehlt es, zieht preinstall.py pip über
# get-pip.py nach (braucht Internet) – deshalb hier nur ein Hinweis, kein Abbruch.
PY_MINOR="${PY_MINOR:-$("$PYTHON_BIN" -c 'import sys; print(sys.version_info[1])' 2>/dev/null)}"
VENV_PKG="${VENV_PKG:-python3.${PY_MINOR}-venv}"
if has_ensurepip "$PYTHON_BIN"; then
  say "pip: ensurepip vorhanden"
else
  warn "ensurepip fehlt – pip wird beim Projekt-Schritt über get-pip.py nachgezogen"
  warn "  offline? dann vorher: sudo apt install python3-venv ${VENV_PKG}"
fi

if "$PYTHON_BIN" -c 'import tkinter' >/dev/null 2>&1; then
  say "Tkinter: vorhanden"
else
  warn "Tkinter fehlt – Paket nachinstallieren:"
  case "$PM" in
    apt) warn "  sudo apt-get install -y python3-tk" ;;
    dnf|yum) warn "  sudo dnf install -y python3-tkinter" ;;
    pacman) warn "  sudo pacman -S tk" ;;
    zypper) warn "  sudo zypper install python3-tk" ;;
    brew) warn "  brew install python-tk@3.12" ;;
  esac
fi

head "Projekt vorbereiten"
PY_ARGS=""
[[ "$DRY_RUN" == "1" ]] && PY_ARGS="--dry-run"
# PY_ARGS/EXTRA sind absichtlich ungequotet: sie enthalten weitere Argumente.
# shellcheck disable=SC2086
exec "$PYTHON_BIN" "$ROOT/scripts/preinstall.py" $PY_ARGS $EXTRA
