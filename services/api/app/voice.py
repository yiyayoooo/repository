"""OpenAI-compatible speech adapters. Unconfigured or failing calls return None.

ASR defaults to Groq's whisper-large-v3-turbo when GROQ_API_KEY is set; explicit
VOICE_ASR_* variables override it with any OpenAI-compatible provider.
"""

import base64
import binascii
import http.client
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import OrderedDict

ASR_TIMEOUT_SECONDS = 20
TTS_TIMEOUT_SECONDS = 20
MAX_AUDIO_BYTES = 8 * 1024 * 1024
MAX_TEXT_CHARS = 400

DEFAULT_TTS_VOICE = "alloy"
TTS_VOICES = ("alloy", "echo", "fable", "onyx", "nova", "shimmer")
TTS_CACHE_MAX_ENTRIES = 64
TTS_CACHE_TTL_SECONDS = 30 * 60

# (model, voice, text) -> (expires_at, audio, mime)
_tts_cache: OrderedDict[tuple[str, str, str], tuple[float, bytes, str]] = OrderedDict()
_tts_cache_lock = threading.Lock()


class AsrError(Exception):
    """Provider failure with a user-facing message and HTTP status."""

    def __init__(self, detail: str, status: int = 502) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status = status


# Groq sits behind Cloudflare, which rejects Python-urllib's default User-Agent.
USER_AGENT = "yiyayo-api/1.3"
GROQ_ASR_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_ASR_MODEL = "whisper-large-v3-turbo"

AUDIO_FILENAMES = {
    "audio/webm": "audio.webm",
    "audio/ogg": "audio.ogg",
    "audio/mp4": "audio.mp4",
    "audio/m4a": "audio.m4a",
    "audio/x-m4a": "audio.m4a",
    "audio/mpeg": "audio.mp3",
    "audio/wav": "audio.wav",
    "audio/x-wav": "audio.wav",
    "audio/flac": "audio.flac",
}


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def _is_groq(url: str) -> bool:
    return urllib.parse.urlsplit(url).hostname == "api.groq.com"


def asr_config() -> tuple[str, str, str] | None:
    url = _env("VOICE_ASR_URL")
    key = _env("VOICE_ASR_KEY")
    model = _env("VOICE_ASR_MODEL")
    if not url:
        if key:
            return None
        key = _env("GROQ_API_KEY")
        if not key:
            return None
        return GROQ_ASR_URL, key, model or GROQ_ASR_MODEL
    if not key and _is_groq(url):
        key = _env("GROQ_API_KEY")
    if not key:
        return None
    return url, key, model or (GROQ_ASR_MODEL if _is_groq(url) else "whisper-1")


def audio_filename(mime: str) -> str:
    base = (mime or "").split(";")[0].strip().lower()
    return AUDIO_FILENAMES.get(base, "audio.webm")


def tts_config() -> tuple[str, str, str, str] | None:
    url = _env("VOICE_TTS_URL")
    key = _env("VOICE_TTS_KEY")
    if not (url and key):
        return None
    return (
        url,
        key,
        _env("VOICE_TTS_MODEL") or "tts-1",
        _env("VOICE_TTS_VOICE") or DEFAULT_TTS_VOICE,
    )


def status() -> dict:
    asr = asr_config()
    tts = tts_config()
    return {
        "asr": {"configured": bool(asr), "model": asr[2] if asr else None},
        "tts": {
            "configured": bool(tts),
            "model": tts[2] if tts else None,
            "voice": tts[3] if tts else None,
            "default_voice": DEFAULT_TTS_VOICE,
            "voices": list(TTS_VOICES),
        },
    }


def clear_tts_cache() -> None:
    with _tts_cache_lock:
        _tts_cache.clear()


def _tts_cache_get(cache_key: tuple[str, str, str]) -> tuple[bytes, str] | None:
    now = time.monotonic()
    with _tts_cache_lock:
        entry = _tts_cache.get(cache_key)
        if entry is None:
            return None
        expires_at, audio, mime = entry
        if expires_at <= now:
            del _tts_cache[cache_key]
            return None
        _tts_cache.move_to_end(cache_key)
        return audio, mime


def _tts_cache_set(cache_key: tuple[str, str, str], audio: bytes, mime: str) -> None:
    expires_at = time.monotonic() + TTS_CACHE_TTL_SECONDS
    with _tts_cache_lock:
        _tts_cache[cache_key] = (expires_at, audio, mime)
        _tts_cache.move_to_end(cache_key)
        while len(_tts_cache) > TTS_CACHE_MAX_ENTRIES:
            _tts_cache.popitem(last=False)


def decode_audio(data: str) -> bytes:
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("invalid base64 audio") from exc
    if not raw:
        raise ValueError("empty audio")
    if len(raw) > MAX_AUDIO_BYTES:
        raise ValueError("audio too large")
    return raw


def encode_audio(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _multipart(
    fields: dict[str, str], files: list[tuple[str, str, str, bytes]]
) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"'
                f"\r\n\r\n{value}\r\n"
            ).encode()
        )
    for name, filename, mime, data in files:
        chunks.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{name}";'
                f' filename="{filename}"\r\nContent-Type: {mime}\r\n\r\n'
            ).encode()
            + data
            + b"\r\n"
        )
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _retry_delay(exc: urllib.error.HTTPError, attempt: int) -> float:
    value = exc.headers.get("Retry-After") if exc.headers else None
    try:
        delay = float(value) if value is not None else 0.4 * (attempt + 1)
    except ValueError:
        delay = 0.4 * (attempt + 1)
    return min(max(delay, 0.0), 2.0)


def transcribe(audio: bytes, mime: str = "audio/webm", language: str | None = None) -> dict | None:
    config = asr_config()
    if config is None:
        return None
    url, key, model = config
    fields = {"model": model, "response_format": "json"}
    if language:
        fields["language"] = language
    content_mime = (mime or "audio/webm").split(";")[0].strip().lower() or "audio/webm"
    body, content_type = _multipart(
        fields, [("file", audio_filename(content_mime), content_mime, audio)]
    )
    request = urllib.request.Request(
        url=url,
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            "Content-Type": content_type,
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    payload = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=ASR_TIMEOUT_SECONDS) as response:
                payload = json.loads(response.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            if exc.code in {429, 500, 502, 503, 504} and attempt == 0:
                time.sleep(_retry_delay(exc, attempt))
                continue
            if exc.code == 429:
                raise AsrError("语音识别服务繁忙，请稍后重试", 429) from exc
            raise AsrError("语音识别失败，请重试") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise AsrError("语音识别超时，请重试", 504) from exc
            raise AsrError("语音识别失败，请重试") from exc
        except TimeoutError as exc:
            raise AsrError("语音识别超时，请重试", 504) from exc
        except (http.client.HTTPException, OSError, ValueError) as exc:
            raise AsrError("语音识别失败，请重试") from exc
    if payload is None:
        raise AsrError("语音识别失败，请重试")
    text = payload.get("text") if isinstance(payload, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise AsrError("没有识别到语音，请再说一次", 422)
    return {"text": text.strip()}


def speak(text: str) -> dict | None:
    config = tts_config()
    if config is None:
        return None
    url, key, model, voice = config
    cache_key = (model, voice, text)
    cached = _tts_cache_get(cache_key)
    if cached is not None:
        audio, mime = cached
        return {"audio": audio, "mime": mime}
    body = json.dumps(
        {
            "model": model,
            "input": text,
            "voice": voice,
            "response_format": "mp3",
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url=url,
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TTS_TIMEOUT_SECONDS) as response:
            audio = response.read()
            content_type = response.headers.get("Content-Type", "audio/mpeg")
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
        return None
    if not audio:
        return None
    mime = content_type.split(";")[0].strip() or "audio/mpeg"
    _tts_cache_set(cache_key, audio, mime)
    return {"audio": audio, "mime": mime}
