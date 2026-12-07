#!/usr/bin/env bash
# Zentrale Docker-Zugriffslogik für Smemo (Linux/macOS).
#
# Nach "sudo usermod -aG docker $USER" kennt die laufende Sitzung die Gruppe erst
# nach einer neuen Anmeldung – "docker info" scheitert dann mit
# "permission denied", obwohl der Daemon läuft. Dieses Skript ist die EINZIGE
# Stelle, die entscheidet, wie Docker-Befehle ausgeführt werden; Launcher
# (Python) und alle .sh-Skripte nutzen es, damit das Verhalten überall gleich ist.
#
#   ./scripts/docker-access.sh check       # Diagnose (Exitcode 0 = nutzbar)
#   ./scripts/docker-access.sh prefix      # direct | sg:<gruppe> | sudo | denied | stopped | none
#   ./scripts/docker-access.sh run …       # docker … mit passendem Zugriff
#   ./scripts/docker-access.sh fix         # einrichten + verifizieren (braucht sudo)
#
# fix-Optionen: --group-only (kein sudoers-Drop-in), --user NAME (Zielbenutzer),
#               --dry-run (nur zeigen).
set -euo pipefail

SELF="${BASH_SOURCE[0]}"
ROOT="$(cd "$(dirname "$SELF")/.." && pwd)"
DOCKER="${DOCKER:-docker}"
GROUP_ONLY=0
DRY_RUN=0
FIX_USER="${FIX_USER:-}"

say()  { printf '%s\n' "$*"; }
ok()   { printf '[ok]   %s\n' "$*"; }
warn() { printf '[!!]   %s\n' "$*"; }
bad()  { printf '[xx]   %s\n' "$*" >&2; }

# Gruppe/sg/sudo gibt es nur auf Unix – auf Windows (Git Bash/WSL-Pfade) nicht.
case "$(uname -s 2>/dev/null || echo unknown)" in
  Linux | Darwin) IS_UNIX=1 ;;
  *) IS_UNIX=0 ;;
esac
# docker info darf nicht ewig hängen (Daemon aus, Pipe antwortet nicht).
DOCKER_TIMEOUT="${DOCKER_TIMEOUT:-10}"
_TIMEOUT_OUT="$(mktemp)"
trap 'rm -f "$_TIMEOUT_OUT"' EXIT

# Befehl mit Zeitlimit ausführen; Ausgabe (stdout+stderr) landet in
# $_TIMEOUT_OUT – Rückgabecode ist der des Befehls (124/137 bei Abbruch).
# stdin ist /dev/null: "sg"/"sudo" dürfen nie auf eine Passworteingabe warten.
with_timeout() {
  : >"$_TIMEOUT_OUT"
  if command -v timeout >/dev/null 2>&1; then
    timeout "$DOCKER_TIMEOUT" "$@" >"$_TIMEOUT_OUT" 2>&1 </dev/null
    return $?
  fi
  "$@" >"$_TIMEOUT_OUT" 2>&1 </dev/null &
  local pid=$! watcher code=0
  (sleep "$DOCKER_TIMEOUT"; kill -9 "$pid" 2>/dev/null) >/dev/null 2>&1 &
  watcher=$!
  wait "$pid" 2>/dev/null || code=$?
  kill "$watcher" 2>/dev/null || true
  return $code
}

usage() { sed -n '2,19p' "$SELF" | sed 's/^# \{0,1\}//'; }

# --- Grundlagen -------------------------------------------------------------
socket_path() {
  if [[ -n "${DOCKER_SOCKET:-}" ]]; then printf '%s' "$DOCKER_SOCKET"; return 0; fi
  case "${DOCKER_HOST:-}" in
    unix://*) printf '%s' "${DOCKER_HOST#unix://}"; return 0 ;;
    "") ;;
    *) printf '%s' ""; return 0 ;;  # tcp:// o. ä. – keine Datei
  esac
  printf '%s' "/var/run/docker.sock"
}

socket_group() {
  local path
  path="$(socket_path)"
  [[ -n "$path" && -e "$path" ]] || return 1
  stat -c '%G' "$path" 2>/dev/null || stat -f '%Sg' "$path" 2>/dev/null || return 1
}

socket_info() {
  local path
  path="$(socket_path)"
  [[ -n "$path" && -e "$path" ]] || return 1
  stat -c '%A %U:%G' "$path" 2>/dev/null || stat -f '%Sp %Su:%Sg' "$path" 2>/dev/null || return 1
}

docker_works() { with_timeout "$DOCKER" info; }

docker_info_error() {
  with_timeout "$DOCKER" info || true
  cat "$_TIMEOUT_OUT" 2>/dev/null || true
}

is_denied() {
  printf '%s' "$1" | grep -qi 'permission denied\|zugriff verweigert\|access is denied'
}

# sg_run_as USER GRUPPE cmd args… – als Benutzer mit der Gruppe ausführen
# (Argumente sauber quoten, sg erwartet eine Shell-Zeile).
sg_run_as() {
  local user="$1" group="$2"
  shift 2
  sudo -u "$user" sg "$group" -c "$(printf '%q ' "$@")" </dev/null
}

sudoers_file() { printf '%s' "/etc/sudoers.d/smemo-docker"; }

# --- Auflösung --------------------------------------------------------------
# Ausgabe: direct | sg:<gruppe> | sudo | denied | stopped | none
resolve_access() {
  if ! command -v "$DOCKER" >/dev/null 2>&1; then printf 'none\n'; return 0; fi
  if docker_works; then printf 'direct\n'; return 0; fi
  local error
  error="$(docker_info_error)"
  if ! is_denied "$error"; then printf 'stopped\n'; return 0; fi
  local group=""
  if [[ "$IS_UNIX" == "1" ]]; then
    group="$(socket_group || true)"
    # "sg" nur, wenn der Benutzer in der Gruppe steht – sonst fragt es nach
    # einem Gruppenpasswort und blockiert (CI, GUI, Skripte ohne Terminal).
    if [[ -n "$group" ]] && command -v sg >/dev/null 2>&1 &&
      id -nG 2>/dev/null | tr ' ' '\n' | grep -qx "$group"; then
      if with_timeout sg "$group" -c "$DOCKER info"; then
        printf 'sg:%s\n' "$group"
        return 0
      fi
    fi
    if command -v sudo >/dev/null 2>&1 && with_timeout sudo -n "$DOCKER" info; then
      printf 'sudo\n'
      return 0
    fi
  fi
  printf 'denied\n'
}

# --- check ------------------------------------------------------------------
cmd_check() {
  local problem=0 access path group
  if ! command -v "$DOCKER" >/dev/null 2>&1; then
    bad "Docker-CLI fehlt (Befehl „docker“ nicht gefunden)."
    say "       Installieren: ./scripts/pre-install.sh   (oder: sudo apt install docker.io)"
    return 1
  fi
  ok "Docker-CLI: $("$DOCKER" --version 2>/dev/null || echo vorhanden)"
  if "$DOCKER" compose version >/dev/null 2>&1; then
    ok "docker compose: $("$DOCKER" compose version 2>/dev/null | head -n 1)"
  else
    warn "docker compose fehlt (Compose-Plugin installieren)"
  fi

  path="$(socket_path)"
  if [[ -n "$path" && -e "$path" ]]; then
    say "       Socket: $path ($(socket_info || echo '?'))"
  elif [[ -n "$path" ]]; then
    warn "Socket-Datei fehlt: $path"
  fi
  [[ -n "${DOCKER_HOST:-}" ]] && say "       DOCKER_HOST=$DOCKER_HOST"
  say "       Benutzer: $(id -un 2>/dev/null || echo '?') – Gruppen: $(id -nG 2>/dev/null | tr ' ' ',' || echo '?')"

  group=""
  [[ "$IS_UNIX" == "1" ]] && group="$(socket_group || true)"
  group="${group:-unknown}"
  if [[ "$group" != "unknown" ]]; then
    if id -nG 2>/dev/null | tr ' ' '\n' | grep -qx "$group"; then
      ok "Gruppe „$group“: Benutzer ist eingetragen"
    elif id -un 2>/dev/null | grep -qx root; then
      ok "Gruppe „$group“: nicht nötig (Ausführung als root)"
    else
      warn "Gruppe „$group“: Benutzer ist NICHT eingetragen (sudo usermod -aG $group $(id -un 2>/dev/null))"
    fi
  fi

  access="$(resolve_access)"
  case "$access" in
    direct)
      ok "Docker-Daemon: erreichbar"
      ;;
    sg:*)
      ok "Docker-Zugriff: über Gruppe „${access#sg:}“ – ohne Neuanmeldung nutzbar"
      ;;
    sudo)
      ok "Docker-Zugriff: über „sudo -n“"
      ;;
    stopped)
      warn "Docker-Daemon läuft nicht – starten: sudo systemctl start docker"
      problem=1
      ;;
    denied)
      bad "Docker-Daemon läuft, aber ohne Zugriff auf ${path:-den Socket}"
      say "       Reparieren: ./scripts/docker-access.sh fix"
      problem=1
      ;;
    *)
      bad "Docker nicht nutzbar"
      problem=1
      ;;
  esac
  return $problem
}

# --- fix --------------------------------------------------------------------
target_user() {
  if [[ -n "$FIX_USER" ]]; then printf '%s' "$FIX_USER"; return 0; fi
  local name
  for name in "${SUDO_USER:-}" "${USER:-}" "$(logname 2>/dev/null || true)"; do
    if [[ -n "$name" && "$name" != "root" ]]; then printf '%s' "$name"; return 0; fi
  done
  printf '%s' "root"
}

# Gilt der Zugriff für den Zielbenutzer bereits (ohne neue Anmeldung)?
verify_group_access() {
  local user="$1" group="$2"
  command -v sg >/dev/null 2>&1 || return 1
  sg_run_as "$user" "$group" "$DOCKER" info
}

verify_sudo_access() {
  local user="$1" binary="$2"
  sudo -u "$user" sudo -n "$binary" info >/dev/null 2>&1
}

write_sudoers() {
  local user="$1" binary="$2" file tmp
  file="$(sudoers_file)"
  tmp="$(mktemp)"
  printf '%s ALL=(root) NOPASSWD: %s\n' "$user" "$binary" >"$tmp"
  if ! visudo -cf "$tmp" >/dev/null 2>&1; then
    rm -f "$tmp"
    warn "visudo hat die Regel abgelehnt – kein sudoers-Eintrag geschrieben"
    return 1
  fi
  install -m 0440 "$tmp" "$file"
  rm -f "$tmp"
  ok "sudo-Regel angelegt: $file"
}

cmd_fix() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --group-only) GROUP_ONLY=1; shift ;;
      --user) FIX_USER="${2:?--user braucht einen Wert}"; shift 2 ;;
      --dry-run) DRY_RUN=1; shift ;;
      -h|--help) usage; exit 0 ;;
      *) bad "Unbekannte Option: $1"; exit 2 ;;
    esac
  done

  if [[ "$(id -u)" != "0" ]]; then
    if command -v sudo >/dev/null 2>&1; then
      say "Braucht root-Rechte – starte mit sudo neu …"
      exec sudo "$SELF" fix "$@"
    fi
    bad "Braucht root-Rechte: sudo $SELF fix"
    return 1
  fi

  local user group binary
  user="$(target_user)"
  group="$(socket_group || true)"
  group="${group:-docker}"
  binary="$(command -v "$DOCKER" || true)"

  say "Ziel-Benutzer: $user"
  say "Ziel-Gruppe:   $group (Eigentümer des Docker-Sockets)"

  if ! getent group "$group" >/dev/null 2>&1; then
    if [[ "$DRY_RUN" == "1" ]]; then
      say "       würde ausführen: groupadd -r $group"
    else
      groupadd -r "$group"
      ok "Gruppe „$group“ angelegt"
    fi
  fi

  if id -nG "$user" 2>/dev/null | tr ' ' '\n' | grep -qx "$group"; then
    ok "„$user“ ist bereits in „$group“ eingetragen"
  elif [[ "$DRY_RUN" == "1" ]]; then
    say "       würde ausführen: usermod -aG $group $user"
  elif usermod -aG "$group" "$user" 2>/dev/null; then
    ok "„$user“ zu „$group“ hinzugefügt"
  else
    warn "usermod ist fehlgeschlagen (Netzwerk-/LDAP-Konto?)"
  fi

  if [[ "$DRY_RUN" == "1" ]]; then
    say "       würde prüfen: sudo -u $user sg $group -c '$DOCKER info'"
    return 0
  fi
  if verify_group_access "$user" "$group"; then
    ok "Fertig: Docker funktioniert sofort – ohne Ab- und Anmelden."
    return 0
  fi

  if [[ "$GROUP_ONLY" == "1" ]]; then
    bad "Gruppe allein reicht nicht (Socket gehört evtl. root) – sudoers-Drop-in abgeschaltet"
    return 1
  fi
  if [[ -z "$binary" ]]; then
    bad "Docker-Binär nicht gefunden – ./scripts/pre-install.sh"
    return 1
  fi

  warn "Gruppenzugriff reicht nicht – richte „sudo -n“ für $binary ein"
  write_sudoers "$user" "$binary" || return 1
  if verify_sudo_access "$user" "$binary"; then
    ok "Fertig: Docker funktioniert sofort – ohne Ab- und Anmelden (über sudo -n)."
    return 0
  fi
  bad "Docker-Zugriff weiterhin nicht möglich – Diagnose:"
  cmd_check >&2 || true
  return 1
}

# --- prefix / run -----------------------------------------------------------
cmd_prefix() { resolve_access; }

cmd_run() {
  local access
  access="$(resolve_access)"
  case "$access" in
    direct) exec "$DOCKER" "$@" ;;
    sg:*)   exec sg "${access#sg:}" -c "$(printf '%q ' "$DOCKER" "$@")" ;;
    sudo)   exec sudo -n "$DOCKER" "$@" ;;
    stopped)
      bad "Docker-Daemon läuft nicht – starten: sudo systemctl start docker"
      exit 1
      ;;
    denied)
      bad "Kein Zugriff auf den Docker-Socket – reparieren: ./scripts/docker-access.sh fix"
      exit 1
      ;;
    *)
      bad "Docker nicht gefunden – ./scripts/pre-install.sh"
      exit 1
      ;;
  esac
}

# --- Hauptablauf ------------------------------------------------------------
command="${1:-check}"
[[ $# -gt 0 ]] && shift
case "$command" in
  check) cmd_check ;;
  prefix) cmd_prefix ;;
  run) cmd_run "$@" ;;
  fix) cmd_fix "$@" ;;
  -h | --help | help) usage ;;
  *)
    bad "Unbekannter Befehl: $command (check|prefix|run|fix)"
    exit 2
    ;;
esac
