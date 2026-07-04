#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${PORT:-8787}"
HOST="${HOST:-127.0.0.1}"

if command -v lsof >/dev/null 2>&1; then
  EXISTING_PID="$(lsof -ti tcp:${PORT} 2>/dev/null | head -n 1 || true)"
  if [[ -n "${EXISTING_PID}" ]]; then
    echo "Stopping existing process on ${HOST}:${PORT} (pid ${EXISTING_PID})"
    kill "${EXISTING_PID}" || true
    sleep 1
  fi
fi

cd "${ROOT_DIR}"

if [[ -d ".venv" ]]; then
  # shellcheck disable=SC1091
  source ".venv/bin/activate"
fi

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

echo "Starting Crimson Live Producer on http://${HOST}:${PORT}"
exec python3 -m services.api.server --host "${HOST}" --port "${PORT}"
