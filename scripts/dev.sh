#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

cleanup() {
  if [[ -n "${API_PID:-}" ]]; then
    kill "$API_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

cd "$ROOT/services/api"
python3 -m uvicorn app.main:app --host 127.0.0.1 --port 12001 &
API_PID=$!

cd "$ROOT/apps/web"
npm run dev
