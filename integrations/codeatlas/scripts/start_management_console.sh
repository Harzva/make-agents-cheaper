#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${PORT:-7861}"
BACKEND="${BACKEND:-http://127.0.0.1:8000}"
HOST="${HOST:-127.0.0.1}"
URL="http://127.0.0.1:${PORT}"

cd "$ROOT_DIR"

if curl -fsS "${URL}/api/health" >/dev/null 2>&1; then
  echo "CodeAtlas management console is already running:"
  echo "  ${URL}"
  echo "Backend:"
  echo "  ${BACKEND}"
  exit 0
fi

echo "Starting CodeAtlas management console..."
echo "  URL:     ${URL}"
echo "  Backend: ${BACKEND}"
echo "  Host:    ${HOST}"
echo

exec python scripts/management_console.py --host "$HOST" --port "$PORT" --backend "$BACKEND"
