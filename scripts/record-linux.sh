#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
./scripts/podman.sh start
if [[ ! -x .venv-client/bin/python ]]; then
  python3 -m venv .venv-client
  .venv-client/bin/python -m pip install -e 'client[mic]'
fi
exec .venv-client/bin/python -m smemo_client.gui
