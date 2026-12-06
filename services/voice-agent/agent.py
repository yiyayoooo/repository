"""LiveKit voice agent for YiYaYo.

Pipeline: Silero VAD -> Groq whisper-large-v3-turbo -> /api/tutor/turn -> TTS.
The agent joins the room assigned by LiveKit, reads the client's API bearer
token from room metadata or the data channel, and publishes transcript/latency
events back.

LiveKit and its plugins are imported lazily so the pure helpers can be unit
tested without the heavy runtime dependencies.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Protocol

logger = logging.getLogger("yiyayo.voice-agent")

DATA_TOPIC = "yiyayo"
FALLBACK_REPLY = "Sorry, I lost the connection. Please try again."
PERSONAS = {"sam", "alex", "mia"}
DEFAULT_ASR_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_ASR_MODEL = "whisper-large-v3-turbo"
DEFAULT_TTS_MODEL = "tts-1"
DEFAULT_TTS_VOICE = "alloy"
DEFAULT_API_URL = "http://127.0.0.1:12001"


class ConfigError(ValueError):
    """Invalid or incomplete voice-agent configuration."""


class TutorError(RuntimeError):
    """Tutor API failure that should not crash the agent."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def _env(env: Mapping[str, str], name: str, default: str = "") -> str:
    return str(env.get(name, default) or "").strip()


def normalize_tts_base_url(value: str) -> str:
    """Accept either an OpenAI base URL or the full /audio/speech endpoint."""
    url = value.strip().rstrip("/")
    suffix = "/audio/speech"
    if url.endswith(suffix):
        return url[: -len(suffix)]
    return url


@dataclass(frozen=True)
class Settings:
    livekit_url: str
    livekit_api_key: str = field(repr=False)
    livekit_api_secret: str = field(repr=False)
    groq_api_key: str = field(repr=False)
    asr_base_url: str
    asr_model: str
    tts_base_url: str
    tts_api_key: str = field(repr=False)
    tts_model: str
    tts_voice: str
    api_url: str
    persona: str
    stage: int
    api_token: str = field(repr=False)
    auth_timeout_seconds: float
    tutor_timeout_seconds: float
    log_level: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        values = os.environ if env is None else env
        missing = [
            name
            for name in (
                "LIVEKIT_URL",
                "LIVEKIT_API_KEY",
                "LIVEKIT_API_SECRET",
                "GROQ_API_KEY",
                "VOICE_TTS_KEY",
            )
            if not _env(values, name)
        ]
        tts_url = _env(values, "VOICE_TTS_BASE_URL") or _env(values, "VOICE_TTS_URL")
        if not tts_url:
            missing.append("VOICE_TTS_BASE_URL")
        if missing:
            raise ConfigError("missing required environment: " + ", ".join(missing))

        try:
            stage = int(_env(values, "TUTOR_STAGE", "0"))
        except ValueError as exc:
            raise ConfigError("TUTOR_STAGE must be an integer") from exc
        try:
            auth_timeout = float(_env(values, "AUTH_TIMEOUT_SECONDS", "15"))
            tutor_timeout = float(_env(values, "TUTOR_TIMEOUT_SECONDS", "20"))
        except ValueError as exc:
            raise ConfigError(
                "AUTH_TIMEOUT_SECONDS and TUTOR_TIMEOUT_SECONDS must be numbers"
            ) from exc
        if auth_timeout <= 0 or tutor_timeout <= 0:
            raise ConfigError("timeouts must be positive")

        persona = _env(values, "TUTOR_PERSONA", "alex").lower()
        if persona not in PERSONAS:
            raise ConfigError(f"TUTOR_PERSONA must be one of {sorted(PERSONAS)}")

        return cls(
            livekit_url=_env(values, "LIVEKIT_URL"),
            livekit_api_key=_env(values, "LIVEKIT_API_KEY"),
            livekit_api_secret=_env(values, "LIVEKIT_API_SECRET"),
            groq_api_key=_env(values, "GROQ_API_KEY"),
            asr_base_url=_env(values, "VOICE_ASR_BASE_URL", DEFAULT_ASR_BASE_URL),
            asr_model=_env(values, "VOICE_ASR_MODEL", DEFAULT_ASR_MODEL),
            tts_base_url=normalize_tts_base_url(tts_url),
            tts_api_key=_env(values, "VOICE_TTS_KEY"),
            tts_model=_env(values, "VOICE_TTS_MODEL", DEFAULT_TTS_MODEL),
            tts_voice=_env(values, "VOICE_TTS_VOICE", DEFAULT_TTS_VOICE),
            api_url=_env(values, "YIYAYO_API_URL", DEFAULT_API_URL).rstrip("/"),
            persona=persona,
            stage=stage,
            api_token=_env(values, "AGENT_API_TOKEN"),
            auth_timeout_seconds=auth_timeout,
            tutor_timeout_seconds=tutor_timeout,
            log_level=_env(values, "LOG_LEVEL", "INFO").upper(),
        )


def build_tutor_payload(text: str, persona: str, stage: int, duration_ms: int = 0) -> dict[str, Any]:
    clean = text.strip()
    if not clean:
        raise ValueError("empty transcript")
    if persona not in PERSONAS:
        raise ValueError(f"unknown persona: {persona}")
    payload = {"text": clean, "persona": persona, "stage": int(stage)}
    if duration_ms > 0:
        payload["duration_ms"] = int(duration_ms)
    return payload


@dataclass(frozen=True)
class TutorReply:
    reply: str
    stage: int
    done: bool = False
    tip: str | None = None


class TutorClient:
    def __init__(self, base_url: str, api_token: str, timeout: float = 20.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_token = api_token
        self._timeout = timeout

    def __repr__(self) -> str:
        return f"TutorClient(base_url={self._base_url!r})"

    def turn(self, text: str, persona: str, stage: int, duration_ms: int = 0) -> TutorReply:
        payload = build_tutor_payload(text, persona, stage, duration_ms)
        request = urllib.request.Request(
            url=f"{self._base_url}/api/tutor/turn",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._api_token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "yiyayo-voice-agent/1.4",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise TutorError(f"tutor api returned HTTP {exc.code}", exc.code) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise TutorError("tutor api unavailable") from exc

        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise TutorError("invalid tutor response") from exc
        reply = data.get("reply") if isinstance(data, dict) else None
        if not isinstance(reply, str) or not reply.strip():
            raise TutorError("empty tutor reply")
        try:
            next_stage = int(data.get("stage", stage))
        except (TypeError, ValueError) as exc:
            raise TutorError("invalid tutor stage") from exc
        return TutorReply(
            reply=reply.strip(),
            stage=next_stage,
            done=bool(data.get("done", False)),
            tip=data.get("tip") if isinstance(data.get("tip"), str) else None,
        )


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def transcript_event(role: str, text: str, final: bool = True) -> dict[str, Any]:
    if role not in {"user", "assistant"}:
        raise ValueError(f"invalid transcript role: {role}")
    clean = str(text).strip()
    if not clean:
        raise ValueError("transcript text is empty")
    return {
        "type": "transcript",
        "role": role,
        "text": clean,
        "final": bool(final),
        "ts": _iso_now(),
    }


def latency_event(
    *,
    asr_ms: int,
    tutor_ms: int,
    tts_ms: int,
    total_ms: int,
) -> dict[str, Any]:
    def _ms(value: Any) -> int:
        try:
            return max(0, int(round(float(value))))
        except (TypeError, ValueError):
            return 0

    return {
        "type": "latency",
        "asr_ms": _ms(asr_ms),
        "tutor_ms": _ms(tutor_ms),
        "tts_ms": _ms(tts_ms),
        "total_ms": _ms(total_ms),
        "ts": _iso_now(),
    }


def parse_auth_payload(data: bytes | str) -> str | None:
    try:
        payload = json.loads(data.decode("utf-8") if isinstance(data, bytes) else data)
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError):
        return None
    if not isinstance(payload, dict) or payload.get("type") != "auth":
        return None
    token = payload.get("api_token")
    if not isinstance(token, str):
        return None
    token = token.strip()
    return token or None


def metadata_api_token(metadata: str | None) -> str | None:
    if not metadata:
        return None
    try:
        payload = json.loads(metadata)
    except (TypeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    token = payload.get("api_token")
    return token.strip() if isinstance(token, str) and token.strip() else None


def last_user_text(messages: Iterable[Any]) -> str:
    for message in reversed(list(messages)):
        if getattr(message, "role", None) != "user":
            continue
        text = getattr(message, "text_content", None)
        if isinstance(text, str) and text.strip():
            return text.strip()
    return ""


class Publisher(Protocol):
    async def publish(self, payload: dict[str, Any]) -> None: ...


class EventPublisher:
    """Publish JSON events on the LiveKit data channel without blocking callbacks."""

    def __init__(self, room: Any) -> None:
        self._room = room
        self._tasks: set[asyncio.Task[None]] = set()

    async def publish(self, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        try:
            await self._room.local_participant.publish_data(
                data, reliable=True, topic=DATA_TOPIC
            )
        except Exception:
            logger.warning("failed to publish %s event", payload.get("type"))

    def publish_soon(self, payload: dict[str, Any]) -> None:
        task = asyncio.create_task(self.publish(payload))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)


try:  # pragma: no cover - exercised only when the LiveKit runtime is installed
    from livekit.agents import Agent as _LiveKitAgent
except ImportError:  # pragma: no cover

    class _LiveKitAgent:  # type: ignore[no-redef]
        def __init__(self, **_: Any) -> None:
            pass


class TutorAgent(_LiveKitAgent):
    def __init__(
        self,
        *,
        tutor: TutorClient,
        publisher: Publisher,
        persona: str,
        stage: int,
    ) -> None:
        super().__init__(
            instructions=(
                "You are a concise English speaking tutor. Reply in English, "
                "correct at most two mistakes per turn, and keep the conversation moving."
            )
        )
        self.tutor = tutor
        self.publisher = publisher
        self.persona = persona
        self.stage = stage
        self.last_tutor_ms = 0
        self.last_tip: str | None = None
        self.last_turn_at = time.monotonic()

    async def llm_node(self, chat_ctx: Any, tools: Any, model_settings: Any):
        text = last_user_text(chat_ctx.messages())
        if not text:
            return
        started = time.monotonic()
        duration_ms = min(60_000, max(0, round((started - self.last_turn_at) * 1000)))
        self.last_turn_at = started
        try:
            reply = await asyncio.to_thread(
                lambda: self.tutor.turn(text, self.persona, self.stage, duration_ms=duration_ms)
            )
        except TutorError as exc:
            logger.warning("tutor turn failed: %s", exc)
            await self.publisher.publish(transcript_event("assistant", FALLBACK_REPLY))
            return
        except Exception:
            logger.exception("unexpected tutor failure")
            await self.publisher.publish(transcript_event("assistant", FALLBACK_REPLY))
            return
        self.last_tutor_ms = round((time.monotonic() - started) * 1000)
        self.stage = reply.stage
        self.last_tip = reply.tip
        yield reply.reply


async def resolve_api_token(room: Any, settings: Settings) -> str | None:
    token = metadata_api_token(getattr(room, "metadata", None)) or settings.api_token
    if token:
        return token

    loop = asyncio.get_running_loop()
    future: asyncio.Future[str] = loop.create_future()

    def on_data(packet: Any) -> None:
        found = parse_auth_payload(getattr(packet, "data", b""))
        if found and not future.done():
            future.set_result(found)

    room.on("data_received", on_data)
    try:
        return await asyncio.wait_for(future, timeout=settings.auth_timeout_seconds)
    except asyncio.TimeoutError:
        return None
    finally:
        try:
            room.off("data_received", on_data)
        except Exception:
            pass


def _metric_ms(metrics: Mapping[str, Any], key: str) -> int:
    try:
        return max(0, int(round(float(metrics.get(key, 0) or 0) * 1000)))
    except (TypeError, ValueError):
        return 0


async def run_agent(ctx: Any, settings: Settings) -> None:
    # Lazy imports keep the unit-testable helpers importable without LiveKit.
    from livekit.agents import AgentSession
    from livekit.plugins import openai, silero

    await ctx.connect()
    publisher = EventPublisher(ctx.room)
    token = await resolve_api_token(ctx.room, settings)
    if not token:
        logger.error(
            "no api_token received within %.0fs; client must send "
            '{"type":"auth","api_token":"..."} on the data channel',
            settings.auth_timeout_seconds,
        )
        ctx.shutdown("missing api_token")
        return

    tutor = TutorClient(settings.api_url, token, timeout=settings.tutor_timeout_seconds)
    agent = TutorAgent(
        tutor=tutor,
        publisher=publisher,
        persona=settings.persona,
        stage=settings.stage,
    )
    session = AgentSession(
        vad=silero.VAD.load(),
        stt=openai.STT(
            base_url=settings.asr_base_url,
            api_key=settings.groq_api_key,
            model=settings.asr_model,
            language="en",
        ),
        tts=openai.TTS(
            base_url=settings.tts_base_url,
            api_key=settings.tts_api_key,
            model=settings.tts_model,
            voice=settings.tts_voice,
        ),
        turn_handling={"interruption": {"enabled": True}},
    )

    last_user_at = 0.0

    def on_user_transcribed(event: Any) -> None:
        nonlocal last_user_at
        if not getattr(event, "is_final", False):
            return
        text = getattr(event, "transcript", "")
        if not text.strip():
            return
        last_user_at = time.monotonic()
        publisher.publish_soon(transcript_event("user", text))

    def on_conversation_item(event: Any) -> None:
        item = getattr(event, "item", None)
        if getattr(item, "role", None) != "assistant":
            return
        text = getattr(item, "text_content", None)
        if not isinstance(text, str) or not text.strip():
            return
        publisher.publish_soon(transcript_event("assistant", text))
        metrics = getattr(item, "metrics", {}) or {}
        total_ms = (
            round((time.monotonic() - last_user_at) * 1000) if last_user_at else agent.last_tutor_ms
        )
        publisher.publish_soon(
            latency_event(
                asr_ms=_metric_ms(metrics, "transcription_delay"),
                tutor_ms=agent.last_tutor_ms,
                tts_ms=_metric_ms(metrics, "tts_node_ttfb"),
                total_ms=total_ms,
            )
        )

    session.on("user_input_transcribed", on_user_transcribed)
    session.on("conversation_item_added", on_conversation_item)
    await session.start(room=ctx.room, agent=agent)


def make_entrypoint(settings: Settings):
    async def entrypoint(ctx: Any) -> None:
        try:
            await run_agent(ctx, settings)
        except Exception:
            logger.exception("voice agent job failed")
            ctx.shutdown("agent error")

    return entrypoint


def main() -> None:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        logger.error("voice agent disabled: %s", exc)
        raise SystemExit(2) from exc

    logging.getLogger().setLevel(settings.log_level)
    try:
        from livekit.agents import WorkerOptions, cli
    except ImportError as exc:  # pragma: no cover
        logger.error("livekit-agents is not installed: %s", exc)
        raise SystemExit(2) from exc

    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=make_entrypoint(settings),
            ws_url=settings.livekit_url,
            api_key=settings.livekit_api_key,
            api_secret=settings.livekit_api_secret,
            log_level=settings.log_level,
        )
    )


if __name__ == "__main__":
    main()
