#!/usr/bin/env bash
# Start Unclash on the private Tailscale address only.  ./run.sh [port]
set -euo pipefail
cd "$(dirname "$0")"
port="${1:-4750}"
ip="$(tailscale ip -4)"
name="$(tailscale status --json | python3 -c "import json,sys;print(json.load(sys.stdin)['Self']['DNSName'].rstrip('.'))")"
exec nice .venv/bin/python -m unclash.server --host "$ip" --port "$port" --also "$name" "${name%%.*}"
