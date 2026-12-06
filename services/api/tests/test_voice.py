import base64
import json
import threading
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

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        StubProvider.last_body = self.rfile.read(length)
        StubProvider.last_auth = self.headers.get("Authorization", "")
        StubProvider.last_user_agent = self.headers.get("User-Agent", "")
        if self.path == "/asr":
            payload = json.dumps({"text": " I went hiking with friends. "}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
        elif self.path == "/tts":
            payload = b"ID3\x04fake-mp3"
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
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
