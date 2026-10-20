#!/usr/bin/env bash
# Speak script.json into assets/voice/ and write src/timeline.json.
# Unchanged lines are reused; pass --force to re-speak all of them.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -x .venv/bin/python ] || { echo "run 'npm run setup' first"; exit 1; }
.venv/bin/python scripts/voice.py "$@"
