# v1.0 API contracts

Backend work in progress. Frontend can build against these shapes.

## Auth additions

`User` gains: `email_verified: boolean`, `role: "learner" | "admin"`.

```
POST   /api/auth/verify/request   (auth)                  -> {sent: true, dev_token?: string}
POST   /api/auth/verify           {token}                 -> {user}
POST   /api/auth/forgot           {email}                 -> {sent: true}
POST   /api/auth/reset            {token, password}       -> {ok: true}
GET    /api/auth/sessions         (auth)                  -> {sessions: [{created_at, expires_at, current}]}
DELETE /api/auth/sessions         (auth, ?keep_current=1) -> {revoked: number}
POST   /api/auth/change-password  {current_password, new_password} -> {ok: true}
```

Errors: 400 invalid input/token, 401 bad credentials, 409 email taken, 429 rate limited.

## Admin content

Admin role required (403 otherwise).

```
GET    /api/admin/lessons                 -> {lessons: LessonAdmin[]}
POST   /api/admin/lessons    {lesson}     -> {lesson: LessonAdmin}
PUT    /api/admin/lessons/{id} {lesson}   -> {lesson: LessonAdmin}
POST   /api/admin/lessons/{id}/publish {published: boolean} -> {lesson: LessonAdmin}
DELETE /api/admin/lessons/{id}            -> {ok: true}   // drafts only, 409 if published
```

```ts
type LessonAdmin = {
  id: string;
  track: "kaoyan" | "workplace" | "travel" | "daily";
  title: string;
  subtitle: string;
  cefr: string;
  minutes: number;
  sort: number;
  status: "draft" | "published";
  objectives: string[];
  activities: Activity[];
};
```

Activity types: `choice {prompt, options[], answer: number, explain}`,
`fill {prompt, answer: string[], explain}`, `order {prompt, items[], answer: string[], explain}`,
`retell {prompt, keywords[], min_hits, explain}`.

## Tutor

`POST /api/tutor/turn` response gains `source: "llm" | "script"`.

## Health

`GET /api/health` gains `db: "sqlite" | "postgresql"`.

## Voice (v1.1)

`GET /api/voice/status` → `{asr: {configured, model}, tts: {configured, model, voice}}`.

`POST /api/voice/transcribe` body `{audio_base64, mime?, language?}` →
`{text, latency_ms, source: "provider"}`. `503` when `VOICE_ASR_URL/KEY` is unset,
`502` when the provider fails, `400` for invalid base64 or audio over 8 MB.

`POST /api/voice/tts` body `{text}` (max 400 chars) →
`{audio_base64, mime, latency_ms, source: "provider"}`. `503` when unset, `502` on failure.

Both endpoints require a bearer token. Client falls back to browser Web Speech when
the corresponding provider is not configured.

## Voice (v1.3)

ASR defaults to Groq `whisper-large-v3-turbo` when `GROQ_API_KEY` is set. Explicit
`VOICE_ASR_URL` / `VOICE_ASR_KEY` / `VOICE_ASR_MODEL` still override it with any
OpenAI-compatible provider. `GET /api/voice/status` shape is unchanged; `asr.model`
reports the active model. Transcribed audio filenames follow the request mime
(`audio/webm`, `audio/mp4`, `audio/mpeg`, ...) for provider compatibility.

Transient ASR provider failures (429/5xx) are retried once. Exhausted rate limits
return 429, timeouts 504, empty transcripts 422, and other provider failures 502;
`detail` is user-facing Chinese text.

## Voice (v1.4)

Server TTS defaults to voice `alloy` when `VOICE_TTS_VOICE` is unset; an explicit
value overrides it. `GET /api/voice/status` now returns
`tts: {configured, model, voice, default_voice, voices[]}`. `voices` lists the
discoverable provider voices (`alloy`, `echo`, `fable`, `onyx`, `nova`, `shimmer`)
and `default_voice` is always `alloy`; `voice` still reports the configured voice
or `null` when TTS is unconfigured.

Successful TTS audio is cached in-process: at most 64 entries with a 30-minute
TTL, keyed by model, voice, and text. A cache hit skips the provider call. Failed
or empty responses are not cached, and the cache is per process, so multiple
replicas do not share entries. Unconfigured TTS still returns `null`, preserving
the browser speech fallback.

## Realtime (v1.4)

`GET /api/realtime/status` → `{configured, url, token_ttl_seconds}`. `url` is
`null` when `LIVEKIT_URL` / `LIVEKIT_API_KEY` / `LIVEKIT_API_SECRET` are unset.
`POST /api/realtime/token` returns
`{url, token, room, identity, expires_at, api_token, api_token_expires_at}`.
`token` is a LiveKit JWT with a 10-minute TTL, `roomJoin` / `canPublish` /
`canSubscribe` / `canPublishData` grants, and no admin grant. `room` and
`identity` are unique per request and scoped to the authenticated user.
`api_token` is a separate 1-hour API bearer token for the voice agent. The API
secret is never returned. Unconfigured LiveKit returns `503`.

## Voice sessions (v1.4)

`POST /api/voice/sessions` records one realtime conversation for the authenticated
user. Body:

```json
{
  "room": "yiyayo-2-...",
  "started_at": "2026-01-01T10:00:00+00:00",
  "ended_at": "2026-01-01T10:05:00+00:00",
  "turns": 4,
  "asr_ms": 420,
  "llm_ms": 610,
  "tts_ms": 180,
  "total_ms": 1210,
  "error": null,
  "transcript": "Hello, I want to practice English."
}
```

Only `room` is required. Missing `started_at` defaults to server time; missing
`ended_at` stays `null`. The server clips `room` to 200 characters, `transcript`
to 500, `error` to 300, `turns` to 0..10000, and each latency to
0..86,400,000 ms. `id` is `vs_<random>` and responses are
`{"session": {...}}`.

`GET /api/voice/sessions?limit=20` returns
`{"sessions": [...]}` for the current user only, newest first. `limit` is
clamped to 1..100.

`GET /api/admin/stats` adds `voice_sessions` (total count) and
`voice: {sessions, avg_ms, p95_ms}`, where `avg_ms` and `p95_ms` each contain
`asr_ms`, `llm_ms`, `tts_ms`, and `total_ms`. Averages are rounded to the
nearest millisecond; p95 uses the nearest-rank method over all stored sessions.

## LiveKit client (v1.4)

`/voice` obtains a token from `POST /api/realtime/token`, connects with
`livekit-client`, publishes the microphone, and plays subscribed Agent audio.
The page shows `未连接 / 连接中 / 已连接 / 重连中 / 已断开`, supports mute and
hang-up, and re-publishes the auth data message after reconnect. If the token
endpoint returns `503` or the room connection fails, the page keeps the existing
recording-upload flow available and shows the reason. If browser autoplay is
blocked, `Room.canPlaybackAudio` triggers a visible "点击恢复声音" button that
calls `Room.startAudio()` from a user gesture.

On hang-up or an unexpected disconnect, the client posts a `voice_sessions`
record with the room, start/end time, turn count, summed segment latencies, and
a short transcript summary. Zero-turn sessions without an error are not posted.

## Observability (Platform)

Every response carries `X-Request-ID`; a valid client-supplied value is
propagated, otherwise a new one is generated. API logs are JSON objects with
`request_id`, `user_id` (when authenticated), `method`, `path`, `status`, and
`latency_ms`. Request bodies, passwords, bearer tokens, audio payloads, and
transcripts are not logged.

`GET /api/admin/metrics` (admin only) returns in-process provider metrics:
`{providers: {asr|llm|tts: {count, success, failure, avg_latency_ms, p95_latency_ms}}, request_id_header}`.
Metrics are per process and reset on restart.

## Daily plan (v1.5)

`GET /api/growth/today` adds `plan: {tasks, source: "rules", goal, cefr}`.
`tasks` contains `review` when due review items exist, then `lesson`, then
`tutor`. Each task has `id`, `kind`, `title`, `reason`, and `href`; review adds
`count`, lesson adds `lesson_id`, tutor adds `persona`. Rules are deterministic:
target track from `goal`, closest CEFR uncompleted lesson (or the lowest recent
score when all are completed), and persona from goal. With no lessons the lesson
task links to `/learn`; with no due items the review task is omitted. Existing
`tasks`, counts, and XP are unchanged.

## Listening and shadowing (v1.5)

`listen` activities carry `audio` (English text) and a nested `question` of type
`choice` or `fill`. The client plays `audio` with server TTS when configured,
otherwise browser speech, then submits the nested answer to `/answer`.

`shadow` activities carry an English `prompt` and `keywords` (plus optional
`min_hits`). The client records with server ASR when configured, otherwise the
browser SpeechRecognition API or a textarea. Scoring combines keyword hit ratio
(70%) and text similarity to the prompt (30%); an empty transcript scores 0.
Both types can be skipped; skipped activities are not included in the lesson
score. Existing activity types are unchanged.

## Weekly report (v1.5)

`GET /api/growth/weekly` returns a UTC-day report for the authenticated user.
Periods are rolling: `this_week` is today and the previous 6 days; `last_week`
is the 7 days before that. Both period objects contain `start`, `end`,
`lessons`, `answers`, `tutor_turns`, `xp`, `study_days`, `streak`,
`weakest_track`, `weakest_track_name`, `weakest_track_avg`, and
`weakest_track_attempts`.

`study_days` counts days with any lesson, answer, tutor turn, or XP activity.
`streak` is the longest consecutive active-day run inside that period;
top-level `streak`/`current_streak` is the user's global streak.
`weakest_track` is the track with the lowest average score among attempts in
the period, or `null` when there are no scored attempts. `delta` compares this
week minus last week for `lessons`, `answers`, `tutor_turns`, `xp`, and
`study_days`. Empty periods return zeros, `has_data: false`, and a Chinese
`message` instead of an error.

`/report` renders the comparison and draws a 1080×1350 share card with the
Canvas 2D API; the download button uses `canvas.toBlob()` and a local blob URL,
so no external image service is involved.

## Billing and subscriptions (v1.6)

Billing is behind a provider interface. `BILLING_PROVIDER=mock` is the only
implemented provider; it creates a local checkout and never charges a card.
Other provider names return 501 until an adapter is added. The webhook shared
secret comes from `BILLING_WEBHOOK_SECRET`.

`POST /api/subscribe` no longer changes a paid plan directly:

```json
{"mode": "checkout", "plan": "plus", "checkout_id": "cs_...", "checkout_url": "/billing/checkout/cs_...", "provider": "mock", "expires_at": "..."}
```

`free` is an immediate switch and returns `mode: "immediate"`. A paid checkout
is confirmed with `POST /api/billing/checkout/{checkout_id}/confirm`, which
creates a 30-day `subscriptions` row and updates `users.plan`. Confirming the
same checkout twice is idempotent. `GET /api/billing/checkout/{checkout_id}`
returns its plan, provider, status, and expiry.

`GET /api/billing/subscription` returns the latest subscription with
`plan`, `status`, `started_at`, `expires_at`, `cancel_at_period_end`,
`provider`, `active`, and `days_left`. `POST /api/billing/cancel` marks the
latest subscription `cancelled` and keeps benefits through `expires_at`;
`POST /api/billing/resume` clears the cancellation before expiry. Expired
subscriptions are downgraded to `free` on the next authenticated request.

`POST /api/billing/webhook` accepts the raw JSON body, an
`X-Billing-Signature` header containing `sha256=<hex>` (HMAC-SHA256 with the
shared secret), and an optional `X-Billing-Event-Id`. Event IDs are stored in
`billing_events`, so retries return `{"ok": true, "duplicate": true}` without
reapplying the change. Supported events are `checkout.completed`,
`subscription.cancelled`, `subscription.resumed`, and `subscription.updated`.

## Free quota (v1.6)

Free-plan limits are enforced by the API, not only the UI: one completed lesson
and 180 seconds of AI usage per UTC day. `admin`, `plus`, and `pro` are
unlimited. The counters live in `daily_activity.lessons` and
`daily_activity.ai_seconds`; the day rolls over at 00:00 UTC.

`GET /api/quota` returns the current usage:

```json
{
  "day": "2026-12-06",
  "plan": "free",
  "role": "learner",
  "unlimited": false,
  "lessons_used": 0,
  "lessons_limit": 1,
  "lessons_remaining": 1,
  "ai_seconds_used": 0,
  "ai_seconds_limit": 180,
  "ai_seconds_remaining": 180,
  "upgrade_url": "/pricing"
}
```

`lessons_limit`, `lessons_remaining`, `ai_seconds_limit`, and
`ai_seconds_remaining` are `null` for unlimited users.

`POST /api/lessons/{id}/complete` consumes one lesson before recording the
attempt. `POST /api/tutor/turn`, `POST /api/voice/transcribe`, and
`POST /api/voice/tts` accept an optional `duration_ms` and consume
`ceil(duration_ms / 1000)` AI seconds. The web client sends the recorded audio
duration for transcription and the elapsed time between tutor turns; the
realtime voice agent sends the time since its previous turn.

When a limit would be exceeded the API returns HTTP 402 with the same object
both at the top level and under `detail`:

```json
{
  "code": "quota",
  "resource": "lesson",
  "limit": 1,
  "used": 1,
  "upgrade_url": "/pricing",
  "message": "免费版每天最多完成 1 节课，升级后不限课程。",
  "detail": {"code": "quota", "resource": "lesson", "limit": 1, "used": 1, "upgrade_url": "/pricing", "message": "免费版每天最多完成 1 节课，升级后不限课程。"}
}
```

The web UI shows remaining quota on `/learn`, `/tutor`, `/voice`, and
`/pricing`, and renders a quota notice with an upgrade link when the API
returns 402.

## LiveKit voice agent (v1.4)

`POST /api/realtime/token` returns `url`, `token`, `room`, `identity`,
`expires_at`, `api_token`, and `api_token_expires_at`. The LiveKit token joins
the room; `api_token` is a short-lived API bearer used by the voice agent.

The LiveKit token metadata includes `user_id`, `room`, and `api_token`; the
voice agent uses it to call `/api/tutor/turn`. The client also publishes a
reliable JSON data message on topic `yiyayo` after joining (and after
reconnecting), which covers rooms created before this metadata change:

```json
{"type": "auth", "api_token": "<api_token>"}
```

The voice agent publishes events on the same topic:

```json
{"type": "transcript", "role": "user", "text": "I go yesterday.", "final": true, "ts": "<ISO-8601>"}
{"type": "transcript", "role": "assistant", "text": "Nice try. Use went here.", "final": true, "ts": "<ISO-8601>"}
{"type": "latency", "asr_ms": 420, "tutor_ms": 610, "tts_ms": 180, "total_ms": 1210, "ts": "<ISO-8601>"}
```

Latency values are milliseconds. `asr_ms` is the STT transcription delay,
`tutor_ms` is measured around `/api/tutor/turn`, `tts_ms` is the TTS first-byte
delay, and `total_ms` runs from the final user transcript. Unavailable metrics
are `0`. The agent does not log audio, transcripts, or tokens. If no auth
message arrives within `AUTH_TIMEOUT_SECONDS`, the job shuts down with a clear
log; tutor failures produce an English fallback line and do not crash the
worker.

## Admin funnel and retention (v1.6)

`GET /api/admin/funnel?days=30` (admin only) returns the acquisition funnel for
registered users created in the window. `days` is clamped to 1..365.

```json
{
  "days": 30,
  "start": "2026-11-09",
  "end": "2026-12-08",
  "steps": [
    {"key": "registered", "name": "registered", "label": "注册", "count": 120, "rate": 1.0, "overall": 1.0, "conversion": 1.0},
    {"key": "placement", "name": "placement", "label": "完成定级", "count": 84, "rate": 0.7, "overall": 0.7, "conversion": 0.7},
    {"key": "first_lesson", "name": "first_lesson", "label": "完成首课", "count": 66, "rate": 0.55, "overall": 0.55, "conversion": 0.7857},
    {"key": "first_tutor", "name": "first_tutor", "label": "首次陪练/语音", "count": 31, "rate": 0.2583, "overall": 0.2583, "conversion": 0.4697},
    {"key": "paid", "name": "paid", "label": "付费", "count": 9, "rate": 0.075, "overall": 0.075, "conversion": 0.2903}
  ],
  "counts": {"registered": 120, "placement": 84, "first_lesson": 66, "first_tutor": 31, "paid": 9}
}
```

`rate`/`overall` divide by registered users; `conversion` divides by the
previous step. The same counts are also returned at the top level. A user is
counted as placed when `users.placement_completed_at` is set or their CEFR is
not the default `B1`; first tutor includes tutor turns in `daily_activity` and
voice sessions; paid uses `users.plan` (`plus`/`pro`).

`GET /api/admin/retention?days=56` (admin only) returns registration-day
cohorts for the last 8 weeks by default. D1/D7 retention requires an activity
row with a non-zero counter (`lessons`, `answers`, `tutor_turns`, `xp`, or
`ai_seconds`) on the next day / day 7.

```json
{
  "days": 56,
  "start": "2026-10-14",
  "end": "2026-12-08",
  "cohorts": [
    {"date": "2026-12-01", "cohort": "2026-12-01", "size": 12, "users": 12, "d1": 6, "d1_users": 6, "d1_rate": 0.5, "d7": 2, "d7_users": 2, "d7_rate": 0.1667}
  ],
  "summary": {"cohorts": 1, "users": 12, "d1": 6, "d1_rate": 0.5, "d7": 2, "d7_rate": 0.1667}
}
```

Empty windows return `steps` with zero counts, `cohorts: []`, and zeroed
`summary`. Rates are fractions in `0..1`.

`POST /api/placement {cefr, goal?}` records a completed placement test for the
current user and updates `users.cefr`, `users.goal`, and
`users.placement_completed_at`.
