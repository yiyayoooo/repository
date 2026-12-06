# YiYaYo LiveKit voice agent

LiveKit Agents worker for realtime speaking practice:

```text
microphone -> Silero VAD -> Groq whisper-large-v3-turbo -> /api/tutor/turn -> TTS -> room
```

The worker joins the room assigned by LiveKit, waits for the client's short-lived
`api_token`, and publishes transcript/latency events on the `yiyayo` data topic.
It does not store audio or transcripts on disk.

## Configuration

Copy `.env.example` to `.env` and fill the LiveKit, Groq, and TTS values. Never
commit real keys.

Required:

- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`
- `GROQ_API_KEY` (ASR)
- `VOICE_TTS_KEY` and either `VOICE_TTS_BASE_URL` or the full
  `VOICE_TTS_URL` (the `/audio/speech` suffix is stripped automatically)
- `YIYAYO_API_URL` (defaults to `http://127.0.0.1:12001`)

Optional: `VOICE_ASR_BASE_URL`, `VOICE_ASR_MODEL`, `VOICE_TTS_MODEL`,
`VOICE_TTS_VOICE`, `TUTOR_PERSONA` (`sam` / `alex` / `mia`), `TUTOR_STAGE`,
`AGENT_API_TOKEN` (local smoke only), `AUTH_TIMEOUT_SECONDS`,
`TUTOR_TIMEOUT_SECONDS`, `LOG_LEVEL`.

If required configuration is missing, the process logs a single
`voice agent disabled: ...` message and exits with code 2. If the client never
sends auth, the job logs the expected data message and shuts down instead of
crashing the worker.

## Run locally

```bash
cd services/voice-agent
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt

# API on 12001, LiveKit and TTS configured in the environment.
python agent.py dev
```

For a container:

```bash
docker compose --profile voice-agent up --build voice-agent
```

## Client protocol

After joining the room, the client publishes this reliable data message on topic
`yiyayo`:

```json
{"type":"auth","api_token":"<short-lived bearer token>"}
```

The token is the `api_token` returned by `POST /api/realtime/token`. It is also
present in the LiveKit token metadata, so the agent can start without a race;
the data message covers reconnects and older room tokens.

The agent publishes JSON events on the same topic:

```json
{"type":"transcript","role":"user","text":"I go yesterday.","final":true,"ts":"..."}
{"type":"transcript","role":"assistant","text":"Nice try. Use went here.","final":true,"ts":"..."}
{"type":"latency","asr_ms":420,"tutor_ms":610,"tts_ms":180,"total_ms":1210,"ts":"..."}
```

Latency fields are milliseconds. `asr_ms` comes from the STT transcription
delay, `tutor_ms` is measured around `/api/tutor/turn`, `tts_ms` is the TTS
first-byte delay, and `total_ms` is measured from the final user transcript.
Missing metric values are reported as `0`.

## Interruptions and failures

`AgentSession` runs with VAD interruption enabled, so new user speech stops the
current TTS playback. Tutor API failures return a short English fallback line
and do not crash the session. A failed data publish is logged without transcript
content.

## Smoke test

1. Start the API with LiveKit, Groq, and TTS environment variables.
2. Get a room token and API token:

   ```bash
   curl -s -X POST http://127.0.0.1:12001/api/realtime/token \
     -H "Authorization: Bearer $YIYAYO_API_TOKEN"
   ```

3. Start the worker with `python agent.py dev`.
4. Connect a LiveKit client with the returned `url`/`token`, join `room`, and
   send the `auth` message above on topic `yiyayo`.
5. Speak one sentence. Confirm the client receives a `transcript` for the user,
   a `transcript` for the assistant, and a `latency` event; confirm audio plays.
6. Speak while the assistant is talking and confirm playback stops.

Sandbox check performed for this change:

```bash
python -m pytest services/voice-agent/tests -q
# 17 passed
python -m py_compile services/voice-agent/agent.py
# exit 0
env -u LIVEKIT_URL -u LIVEKIT_API_KEY -u LIVEKIT_API_SECRET \
  -u GROQ_API_KEY -u VOICE_TTS_KEY -u VOICE_TTS_URL -u VOICE_TTS_BASE_URL \
  python services/voice-agent/agent.py start
# voice agent disabled: missing required environment: ...; exit 2
```

A full LiveKit room smoke needs project credentials and a browser/WebRTC client;
it was not possible in this sandbox. The unit tests exercise config parsing,
tutor HTTP success/error branches, data-message parsing, event construction,
token timeout, and the tutor fallback.
