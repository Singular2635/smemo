#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
./scripts/podman.sh start
if [[ ! -x .venv-client/bin/python ]]; then
  echo "Lege .venv-client an und installiere den Aufnahme-Client (einmalig) ..."
  if ! python3 -m venv .venv-client; then
    echo "FEHLER: venv konnte nicht angelegt werden." >&2
    echo "  Debian/Ubuntu: sudo apt install python3-venv python3-tk" >&2
    echo "  Oder alles auf einmal: ./scripts/pre-install.sh" >&2
    exit 1
  fi
  ClientSource="${SMEMO_CLIENT_SOURCE:-}"
  if [[ -z "$ClientSource" ]]; then
    if [[ -f client/pyproject.toml ]]; then ClientSource="client"
    elif [[ -f ../smemo-client/client/pyproject.toml ]]; then ClientSource="../smemo-client/client"
    else ClientSource="client"; fi
  fi
  .venv-client/bin/python -m pip install -e "${ClientSource}[mic]"
fi
exec .venv-client/bin/python -m smemo_client.gui
