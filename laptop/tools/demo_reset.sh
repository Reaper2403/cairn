#!/usr/bin/env bash
# Reset the CAIRN demo in one go: forget all cases (archived), free teams, restart the sim, tell phones to wipe.
# Usage: laptop/tools/demo_reset.sh [host:port]   (default 127.0.0.1:8001)
set -euo pipefail
HOST="${1:-127.0.0.1:8001}"
curl -fsS -X POST "http://$HOST/api/op" -H 'Content-Type: application/json' -d '{"op":"demo_reset"}' && echo " demo reset done ($HOST)"
