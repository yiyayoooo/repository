"""OpenAI-compatible speech adapters. Unconfigured or failing calls return None."""

import base64
import binascii
import http.client
import json
import os
import urllib.error
import urllib.request
import uuid

ASR_TIMEOUT_SECONDS = 20
TTS_TIMEOUT_SECONDS = 20
MAX_AUDIO_BYTES = 8 * 1024 * 1024
MAX_TEXT_CHARS = 400


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def asr_config() -> tuple[str, str, str] | None:
    url = _env("VOICE_ASR_URL")
    key = _env("VOICE_ASR_KEY")
    if not (url and key):
        return None
    return url, key, _env("VOICE_ASR_MODEL") or "whisper-1"


def tts_config() -> tuple[str, str, str, str] | None:
    url = _env("VOICE_TTS_URL")
    key = _env("VOICE_TTS_KEY")
    if not (url and key):
        return None
    return (
        url,
        key,
        _env("VOICE_TTS_MODEL") or "tts-1",
        _env("VOICE_TTS_VOICE") or "alloy",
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
        },
    }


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


def transcribe(audio: bytes, mime: str = "audio/webm", language: str | None = None) -> dict | None:
    config = asr_config()
    if config is None:
        return None
    url, key, model = config
    fields = {"model": model, "response_format": "json"}
    if language:
        fields["language"] = language
    body, content_type = _multipart(fields, [("file", "audio.webm", mime or "audio/webm", audio)])
    request = urllib.request.Request(
        url=url,
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            "Content-Type": content_type,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=ASR_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
        return None
    text = payload.get("text") if isinstance(payload, dict) else None
    if not isinstance(text, str) or not text.strip():
        return None
    return {"text": text.strip()}


def speak(text: str) -> dict | None:
    config = tts_config()
    if config is None:
        return None
    url, key, model, voice = config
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
    return {"audio": audio, "mime": content_type.split(";")[0].strip() or "audio/mpeg"}
