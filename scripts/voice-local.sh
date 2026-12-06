#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
cd services/voice-local
exec python3 -m uvicorn server:app --host 127.0.0.1 --port "${VOICE_LOCAL_PORT:-12002}"
