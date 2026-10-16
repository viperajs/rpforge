#!/usr/bin/env bash
# Fake-AI RP Forge backend for the promo capture (see demo_server.py). Port 8010, throwaway SQLite.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="${PROMO60_WORK:-$HERE/work}"; mkdir -p "$WORK"
export JWT_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
export DATABASE_URL="sqlite:///$WORK/demo.db" RPFORGE_ENV=development
exec "${PYTHON:-$WORK/venv/bin/python}" "$HERE/demo_server.py"
