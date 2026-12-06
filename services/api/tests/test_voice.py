import base64
import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

from app import voice
from app.main import app

ENV_KEYS = [
    "GROQ_API_KEY",
    "VOICE_ASR_URL",
    "VOICE_ASR_KEY",
    "VOICE_ASR_MODEL",
    "VOICE_TTS_URL",
    "VOICE_TTS_KEY",
    "VOICE_TTS_MODEL",
    "VOICE_TTS_VOICE",
]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def reset_tts_cache():
    voice.clear_tts_cache()
    yield
    voice.clear_tts_cache()


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def make_user(client):
    email = f"voice-{uuid.uuid4().hex[:8]}@yiyayo.app"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "password123", "name": "语音测试"},
    )
    return response.json()["token"]


def clear_env(monkeypatch):
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


class StubProvider(BaseHTTPRequestHandler):
    last_body = b""
    last_auth = ""
    last_user_agent = ""
    hits: dict[str, int] = {}

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        StubProvider.last_body = self.rfile.read(length)
        StubProvider.last_auth = self.headers.get("Authorization", "")
        StubProvider.last_user_agent = self.headers.get("User-Agent", "")
        StubProvider.hits[self.path] = StubProvider.hits.get(self.path, 0) + 1
        if self.path == "/asr-429-always" or (
            self.path == "/asr-429" and StubProvider.hits[self.path] == 1
        ):
            self.send_response(429)
            self.send_header("Retry-After", "0")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path in {"/asr", "/asr-429", "/asr-empty"}:
            text = "  " if self.path == "/asr-empty" else " I went hiking with friends. "
            payload = json.dumps({"text": text}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
        elif self.path == "/tts":
            payload = b"ID3\x04fake-mp3"
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
        elif self.path == "/tts-fail":
            self.send_response(500)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


@pytest.fixture()
def stub_provider():
    StubProvider.hits.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), StubProvider)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


def test_voice_status_defaults_to_unconfigured(client, monkeypatch):
    clear_env(monkeypatch)
    token = make_user(client)
    body = client.get("/api/voice/status", headers=auth(token)).json()
    assert body["asr"]["configured"] is False
    assert body["tts"]["configured"] is False


def test_transcribe_and_tts_with_provider(client, monkeypatch, stub_provider):
    clear_env(monkeypatch)
    monkeypatch.setenv("VOICE_ASR_URL", f"{stub_provider}/asr")
    monkeypatch.setenv("VOICE_ASR_KEY", "test-key")
    monkeypatch.setenv("VOICE_TTS_URL", f"{stub_provider}/tts")
    monkeypatch.setenv("VOICE_TTS_KEY", "test-key")
    token = make_user(client)

    status = client.get("/api/voice/status", headers=auth(token)).json()
    assert status["asr"]["configured"] is True
    assert status["tts"]["configured"] is True

    audio = base64.b64encode(b"fake-webm-audio").decode()
    transcript = client.post(
        "/api/voice/transcribe",
        json={"audio_base64": audio, "mime": "audio/webm", "language": "en"},
        headers=auth(token),
    )
    assert transcript.status_code == 200
    body = transcript.json()
    assert body["text"] == "I went hiking with friends."
    assert body["source"] == "provider"
    assert body["latency_ms"] >= 0

    speech = client.post(
        "/api/voice/tts", json={"text": "Hello there."}, headers=auth(token)
    )
    assert speech.status_code == 200
    spoken = speech.json()
    assert base64.b64decode(spoken["audio_base64"]) == b"ID3\x04fake-mp3"
    assert spoken["mime"] == "audio/mpeg"
    assert spoken["source"] == "provider"


def test_voice_errors(client, monkeypatch, stub_provider):
    clear_env(monkeypatch)
    token = make_user(client)

    unconfigured = client.post(
        "/api/voice/transcribe",
        json={"audio_base64": base64.b64encode(b"x").decode()},
        headers=auth(token),
    )
    assert unconfigured.status_code == 503
    assert client.post("/api/voice/tts", json={"text": "hi"}, headers=auth(token)).status_code == 503

    monkeypatch.setenv("VOICE_ASR_URL", f"{stub_provider}/asr")
    monkeypatch.setenv("VOICE_ASR_KEY", "test-key")
    monkeypatch.setenv("VOICE_TTS_URL", f"{stub_provider}/tts")
    monkeypatch.setenv("VOICE_TTS_KEY", "test-key")

    bad_audio = client.post(
        "/api/voice/transcribe",
        json={"audio_base64": "not-base64!"},
        headers=auth(token),
    )
    assert bad_audio.status_code == 400
    assert client.post("/api/voice/tts", json={"text": "  "}, headers=auth(token)).status_code == 400
    assert (
        client.post("/api/voice/tts", json={"text": "x" * 401}, headers=auth(token)).status_code
        == 400
    )

    monkeypatch.setenv("VOICE_ASR_URL", "http://127.0.0.1:1/asr")
    failed = client.post(
        "/api/voice/transcribe",
        json={"audio_base64": base64.b64encode(b"x").decode()},
        headers=auth(token),
    )
    assert failed.status_code == 502


def test_groq_asr_defaults_from_groq_key(client, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "groq-test")
    token = make_user(client)
    body = client.get("/api/voice/status", headers=auth(token)).json()
    assert body["asr"] == {"configured": True, "model": "whisper-large-v3-turbo"}
    assert body["tts"]["configured"] is False


def test_groq_asr_call_uses_turbo_model(client, monkeypatch, stub_provider):
    clear_env(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "groq-test")
    monkeypatch.setattr(voice, "GROQ_ASR_URL", f"{stub_provider}/asr")
    token = make_user(client)

    response = client.post(
        "/api/voice/transcribe",
        json={
            "audio_base64": base64.b64encode(b"fake-webm-audio").decode(),
            "mime": "audio/webm;codecs=opus",
        },
        headers=auth(token),
    )
    assert response.status_code == 200
    assert response.json()["text"] == "I went hiking with friends."
    assert b'name="model"\r\n\r\nwhisper-large-v3-turbo' in StubProvider.last_body
    assert b'filename="audio.webm"' in StubProvider.last_body
    assert b"Content-Type: audio/webm" in StubProvider.last_body
    assert StubProvider.last_auth == "Bearer groq-test"
    assert StubProvider.last_user_agent == voice.USER_AGENT


def test_asr_config_explicit_provider_overrides_groq(monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "groq-test")
    monkeypatch.setenv("VOICE_ASR_URL", "http://127.0.0.1:12002/v1/audio/transcriptions")
    monkeypatch.setenv("VOICE_ASR_KEY", "local")
    monkeypatch.setenv("VOICE_ASR_MODEL", "whisper-tiny.en")
    assert voice.asr_config() == (
        "http://127.0.0.1:12002/v1/audio/transcriptions",
        "local",
        "whisper-tiny.en",
    )


def test_asr_config_groq_url_reuses_groq_key(monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "groq-test")
    monkeypatch.setenv("VOICE_ASR_URL", voice.GROQ_ASR_URL)
    assert voice.asr_config() == (voice.GROQ_ASR_URL, "groq-test", "whisper-large-v3-turbo")


def test_asr_config_custom_url_without_key_does_not_reuse_groq_key(monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "groq-test")
    monkeypatch.setenv("VOICE_ASR_URL", "http://127.0.0.1:12002/v1/audio/transcriptions")
    assert voice.asr_config() is None


def test_audio_filename_normalizes_mime():
    assert voice.audio_filename("audio/webm;codecs=opus") == "audio.webm"
    assert voice.audio_filename("audio/mp4") == "audio.mp4"
    assert voice.audio_filename("audio/m4a") == "audio.m4a"
    assert voice.audio_filename("") == "audio.webm"


def _transcribe(client, token):
    return client.post(
        "/api/voice/transcribe",
        json={
            "audio_base64": base64.b64encode(b"fake-webm-audio").decode(),
            "mime": "audio/webm",
        },
        headers=auth(token),
    )


def test_transcribe_retries_once_on_rate_limit(client, monkeypatch, stub_provider):
    clear_env(monkeypatch)
    monkeypatch.setenv("VOICE_ASR_URL", f"{stub_provider}/asr-429")
    monkeypatch.setenv("VOICE_ASR_KEY", "test-key")

    response = _transcribe(client, make_user(client))
    assert response.status_code == 200
    assert response.json()["text"] == "I went hiking with friends."
    assert StubProvider.hits["/asr-429"] == 2


def test_transcribe_surfaces_persistent_rate_limit(client, monkeypatch, stub_provider):
    clear_env(monkeypatch)
    monkeypatch.setenv("VOICE_ASR_URL", f"{stub_provider}/asr-429-always")
    monkeypatch.setenv("VOICE_ASR_KEY", "test-key")

    response = _transcribe(client, make_user(client))
    assert response.status_code == 429
    assert "繁忙" in response.json()["detail"]
    assert StubProvider.hits["/asr-429-always"] == 2


def test_transcribe_rejects_empty_result(client, monkeypatch, stub_provider):
    clear_env(monkeypatch)
    monkeypatch.setenv("VOICE_ASR_URL", f"{stub_provider}/asr-empty")
    monkeypatch.setenv("VOICE_ASR_KEY", "test-key")

    response = _transcribe(client, make_user(client))
    assert response.status_code == 422
    assert "没有识别到语音" in response.json()["detail"]


def test_tts_config_defaults_voice(monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("VOICE_TTS_URL", "http://127.0.0.1:12002/v1/audio/speech")
    monkeypatch.setenv("VOICE_TTS_KEY", "local")

    assert voice.tts_config()[3] == "alloy"

    monkeypatch.setenv("VOICE_TTS_VOICE", "nova")
    assert voice.tts_config()[3] == "nova"


def test_voice_status_reports_tts_voices(client, monkeypatch):
    clear_env(monkeypatch)
    token = make_user(client)

    body = client.get("/api/voice/status", headers=auth(token)).json()["tts"]
    assert body["configured"] is False
    assert body["model"] is None
    assert body["voice"] is None
    assert body["default_voice"] == "alloy"
    assert "alloy" in body["voices"]

    monkeypatch.setenv("VOICE_TTS_URL", "http://127.0.0.1:12002/v1/audio/speech")
    monkeypatch.setenv("VOICE_TTS_KEY", "local")
    body = client.get("/api/voice/status", headers=auth(token)).json()["tts"]
    assert body["configured"] is True
    assert body["model"] == "tts-1"
    assert body["voice"] == "alloy"
    assert body["default_voice"] == "alloy"

    monkeypatch.setenv("VOICE_TTS_VOICE", "nova")
    body = client.get("/api/voice/status", headers=auth(token)).json()["tts"]
    assert body["voice"] == "nova"
    assert body["default_voice"] == "alloy"
    assert body["voices"] == list(voice.TTS_VOICES)


def test_tts_cache_reuses_successful_response(client, monkeypatch, stub_provider):
    clear_env(monkeypatch)
    monkeypatch.setenv("VOICE_TTS_URL", f"{stub_provider}/tts")
    monkeypatch.setenv("VOICE_TTS_KEY", "test-key")
    token = make_user(client)

    def tts(text):
        return client.post("/api/voice/tts", json={"text": text}, headers=auth(token))

    assert tts("Hello cache.").status_code == 200
    assert tts("Hello cache.").status_code == 200
    assert StubProvider.hits["/tts"] == 1

    assert tts("Different text.").status_code == 200
    assert StubProvider.hits["/tts"] == 2

    monkeypatch.setenv("VOICE_TTS_VOICE", "nova")
    assert tts("Hello cache.").status_code == 200
    assert StubProvider.hits["/tts"] == 3
    assert json.loads(StubProvider.last_body)["voice"] == "nova"

    assert tts("Hello cache.").status_code == 200
    assert StubProvider.hits["/tts"] == 3


def test_tts_failure_is_not_cached(client, monkeypatch, stub_provider):
    clear_env(monkeypatch)
    monkeypatch.setenv("VOICE_TTS_URL", f"{stub_provider}/tts-fail")
    monkeypatch.setenv("VOICE_TTS_KEY", "test-key")
    token = make_user(client)

    for _ in range(2):
        response = client.post("/api/voice/tts", json={"text": "Hello."}, headers=auth(token))
        assert response.status_code == 502

    assert StubProvider.hits["/tts-fail"] == 2


def test_tts_cache_is_bounded(monkeypatch, stub_provider):
    clear_env(monkeypatch)
    monkeypatch.setenv("VOICE_TTS_URL", f"{stub_provider}/tts")
    monkeypatch.setenv("VOICE_TTS_KEY", "test-key")

    for index in range(voice.TTS_CACHE_MAX_ENTRIES + 1):
        assert voice.speak(f"cache text {index}") is not None

    assert StubProvider.hits["/tts"] == voice.TTS_CACHE_MAX_ENTRIES + 1
    assert len(voice._tts_cache) == voice.TTS_CACHE_MAX_ENTRIES
    assert ("tts-1", "alloy", "cache text 0") not in voice._tts_cache


def test_tts_cache_expires(monkeypatch, stub_provider):
    clear_env(monkeypatch)
    monkeypatch.setenv("VOICE_TTS_URL", f"{stub_provider}/tts")
    monkeypatch.setenv("VOICE_TTS_KEY", "test-key")
    monkeypatch.setattr(voice, "TTS_CACHE_TTL_SECONDS", 0.05)

    assert voice.speak("expiring text") is not None
    assert voice.speak("expiring text") is not None
    assert StubProvider.hits["/tts"] == 1

    time.sleep(0.1)
    assert voice.speak("expiring text") is not None
    assert StubProvider.hits["/tts"] == 2
