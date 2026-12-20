#!/usr/bin/env bash
# Start the ranRCA verification UI.
#   ./start_ui.sh                 # http://127.0.0.1:8765
#   ./start_ui.sh 8766            # another port
#   HOST=0.0.0.0 ./start_ui.sh    # reachable from other machines on the network
set -euo pipefail

cd "$(dirname "$0")"
PORT="${1:-${PORT:-8765}}"
HOST="${HOST:-127.0.0.1}"
URL="http://${HOST}:${PORT}"

if [[ ! -x .venv/bin/python ]]; then
  echo "No .venv found. Set it up first:"
  echo "  python -m venv .venv && .venv/bin/pip install -r requirements.txt"
  exit 1
fi

if curl -s -o /dev/null "http://127.0.0.1:${PORT}/"; then
  echo "Something is already serving on port ${PORT}: open ${URL}"
  echo "(to restart: kill it, e.g. 'fuser -k ${PORT}/tcp', then run this again)"
  exit 0
fi

if ! ls data/generated/*/ >/dev/null 2>&1; then
  echo "Warning: no generated networks in data/generated/ - the UI will be mostly empty."
  echo "  .venv/bin/python -m generator.ranrca_gen --out data/generated/net1 --seed 7"
fi

echo "ranRCA UI on ${URL}  (Ctrl+C to stop)"
exec env PYTHONPATH=. .venv/bin/python ui/server.py --host "$HOST" --port "$PORT"
