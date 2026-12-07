#!/usr/bin/env bash
# Smemo-Launcher (Backend, Frontend, Aufnahme, Einrichtung) für Linux/macOS.
# Doppelklick: smemo.pyw (einmalig `chmod +x smemo.pyw`).
set -e
cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
  PYTHON=python3
elif command -v python >/dev/null 2>&1; then
  PYTHON=python
else
  echo "Python 3.10+ wurde nicht gefunden." >&2
  exit 1
fi

exec "$PYTHON" smemo.pyw "$@"
