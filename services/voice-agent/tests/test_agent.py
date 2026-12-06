import asyncio
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent  # noqa: E402

BASE_ENV = {
    "LIVEKIT_URL": "wss://livekit.example.test",
    "LIVEKIT_API_KEY": "lk-key",
    "LIVEKIT_API_SECRET": "lk-secret",
    "GROQ_API_KEY": "groq-key",
    "VOICE_TTS_BASE_URL": "https://tts.example.test/v1",
    "VOICE_TTS_KEY": "tts-key",
}


def test_settings_defaults_and_tts_base_url():
    settings = agent.Settings.from_env(BASE_ENV)
    assert settings.livekit_url == "wss://livekit.example.test"
    assert settings.asr_model == "whisper-large-v3-turbo"
    assert settings.asr_base_url == "https://api.groq.com/openai/v1"
    assert settings.tts_base_url == "https://tts.example.test/v1"
    assert settings.tts_model == "tts-1"
    assert settings.tts_voice == "alloy"
    assert settings.persona == "alex"
    assert settings.stage == 0
    assert settings.api_url == "http://127.0.0.1:12001"
    assert "groq-key" not in repr(settings)
    assert "tts-key" not in repr(settings)


def test_settings_accepts_full_tts_endpoint_and_overrides():
    env = {
        **BASE_ENV,
        "VOICE_TTS_URL": "https://tts.example.test/v1/audio/speech",
        "VOICE_TTS_MODEL": "tts-1-hd",
        "VOICE_TTS_VOICE": "nova",
        "TUTOR_PERSONA": "mia",
        "TUTOR_STAGE": "2",
        "YIYAYO_API_URL": "http://api:12001/",
    }
    env.pop("VOICE_TTS_BASE_URL")
    settings = agent.Settings.from_env(env)
    assert settings.tts_base_url == "https://tts.example.test/v1"
    assert settings.tts_model == "tts-1-hd"
    assert settings.tts_voice == "nova"
    assert settings.persona == "mia"
    assert settings.stage == 2
    assert settings.api_url == "http://api:12001"


def test_settings_missing_required_names():
    env = {**BASE_ENV}
    env.pop("GROQ_API_KEY")
    env.pop("VOICE_TTS_KEY")
    with pytest.raises(agent.ConfigError) as exc:
        agent.Settings.from_env(env)
    message = str(exc.value)
    assert "GROQ_API_KEY" in message
    assert "VOICE_TTS_KEY" in message


def test_settings_rejects_bad_stage_and_persona():
    with pytest.raises(agent.ConfigError):
        agent.Settings.from_env({**BASE_ENV, "TUTOR_STAGE": "two"})
    with pytest.raises(agent.ConfigError):
        agent.Settings.from_env({**BASE_ENV, "TUTOR_PERSONA": "nobody"})


def test_normalize_tts_base_url():
    assert agent.normalize_tts_base_url("https://x/v1/audio/speech/") == "https://x/v1"
    assert agent.normalize_tts_base_url("https://x/v1") == "https://x/v1"


def test_build_tutor_payload():
    assert agent.build_tutor_payload("  hello  ", "alex", 1) == {
        "text": "hello",
        "persona": "alex",
        "stage": 1,
    }
    with pytest.raises(ValueError):
        agent.build_tutor_payload("  ", "alex", 1)
    with pytest.raises(ValueError):
        agent.build_tutor_payload("hello", "nobody", 1)


def test_transcript_event_shape_and_validation():
    event = agent.transcript_event("user", "  hello  ", final=False)
    assert event["type"] == "transcript"
    assert event["role"] == "user"
    assert event["text"] == "hello"
    assert event["final"] is False
    assert event["ts"]
    with pytest.raises(ValueError):
        agent.transcript_event("system", "hello")
    with pytest.raises(ValueError):
        agent.transcript_event("user", "  ")


def test_latency_event_rounds_and_clamps():
    event = agent.latency_event(asr_ms=12.4, tutor_ms=-3, tts_ms="8", total_ms=None)
    assert event["asr_ms"] == 12
    assert event["tutor_ms"] == 0
    assert event["tts_ms"] == 8
    assert event["total_ms"] == 0
    assert event["ts"]


def test_parse_auth_and_metadata():
    assert agent.parse_auth_payload(json.dumps({"type": "auth", "api_token": " abc "})) == "abc"
    assert agent.parse_auth_payload(b'{"type":"auth","api_token":"abc"}') == "abc"
    assert agent.parse_auth_payload('{"type":"auth"}') is None
    assert agent.parse_auth_payload("not-json") is None
    assert agent.metadata_api_token('{"api_token":"meta"}') == "meta"
    assert agent.metadata_api_token("not-json") is None
    assert agent.metadata_api_token(None) is None


def test_last_user_text_ignores_assistant_and_empty():
    class Message:
        def __init__(self, role, text):
            self.role = role
            self.text_content = text

    messages = [Message("user", "first"), Message("assistant", "reply"), Message("user", "  ")]
    assert agent.last_user_text(messages) == "first"
    assert agent.last_user_text([]) == ""


class TutorHandler(BaseHTTPRequestHandler):
    mode = "ok"
    requests = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        type(self).requests.append(
            {
                "path": self.path,
                "authorization": self.headers.get("Authorization"),
                "body": json.loads(body),
            }
        )
        if type(self).mode == "unauthorized":
            self.send_response(401)
            self.end_headers()
            self.wfile.write(b'{"detail":"bad token"}')
            return
        if type(self).mode == "invalid":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"not json")
            return
        if type(self).mode == "empty":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"reply":"","stage":1}')
            return
        if type(self).mode == "bad-stage":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"reply":"Hi","stage":"next"}')
            return
        payload = {"reply": "Nice sentence.", "stage": 3, "done": False, "tip": "Use past tense."}
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    def log_message(self, *args):
        pass


@pytest.fixture
def tutor_server():
    TutorHandler.mode = "ok"
    TutorHandler.requests = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), TutorHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


def test_tutor_client_success(tutor_server):
    client = agent.TutorClient(tutor_server, "secret-token", timeout=2)
    reply = client.turn("I go yesterday.", "alex", 1)
    assert reply.reply == "Nice sentence."
    assert reply.stage == 3
    assert reply.tip == "Use past tense."
    request = TutorHandler.requests[-1]
    assert request["path"] == "/api/tutor/turn"
    assert request["authorization"] == "Bearer secret-token"
    assert request["body"] == {"text": "I go yesterday.", "persona": "alex", "stage": 1}
    assert "secret-token" not in repr(client)


def test_tutor_client_error_branches(tutor_server):
    client = agent.TutorClient(tutor_server, "secret-token", timeout=2)
    TutorHandler.mode = "unauthorized"
    with pytest.raises(agent.TutorError) as exc:
        client.turn("hello", "alex", 0)
    assert exc.value.status == 401

    TutorHandler.mode = "invalid"
    with pytest.raises(agent.TutorError):
        client.turn("hello", "alex", 0)

    TutorHandler.mode = "empty"
    with pytest.raises(agent.TutorError):
        client.turn("hello", "alex", 0)

    TutorHandler.mode = "bad-stage"
    with pytest.raises(agent.TutorError):
        client.turn("hello", "alex", 0)


def test_event_publisher_publishes_json():
    class Participant:
        async def publish_data(self, data, reliable, topic):
            self.data = data
            self.reliable = reliable
            self.topic = topic

    class Room:
        def __init__(self):
            self.local_participant = Participant()

    room = Room()
    publisher = agent.EventPublisher(room)
    asyncio.run(publisher.publish({"type": "transcript", "text": "hi"}))
    assert json.loads(room.local_participant.data) == {"type": "transcript", "text": "hi"}
    assert room.local_participant.reliable is True
    assert room.local_participant.topic == agent.DATA_TOPIC


def test_resolve_api_token_metadata_and_data_channel():
    settings = agent.Settings.from_env({**BASE_ENV, "AUTH_TIMEOUT_SECONDS": "0.2"})

    class Room:
        metadata = '{"api_token":"from-metadata"}'
        handlers = {}

        def on(self, event, handler):
            self.handlers[event] = handler

        def off(self, event, handler):
            self.handlers.pop(event, None)

        def emit(self, event, packet):
            self.handlers[event](packet)

    assert asyncio.run(agent.resolve_api_token(Room(), settings)) == "from-metadata"

    class EmptyRoom(Room):
        metadata = None

    async def receive():
        room = EmptyRoom()
        loop = asyncio.get_running_loop()
        loop.call_soon(
            room.emit,
            "data_received",
            type("Packet", (), {"data": b'{"type":"auth","api_token":"from-data"}'})(),
        )
        return await agent.resolve_api_token(room, settings)

    assert asyncio.run(receive()) == "from-data"


def test_resolve_api_token_timeout_returns_none():
    settings = agent.Settings.from_env({**BASE_ENV, "AUTH_TIMEOUT_SECONDS": "0.05"})

    class Room:
        metadata = None

        def on(self, event, handler):
            pass

        def off(self, event, handler):
            pass

    assert asyncio.run(agent.resolve_api_token(Room(), settings)) is None


class FakeChatContext:
    def __init__(self, text):
        self._message = type("Message", (), {"role": "user", "text_content": text})()

    def messages(self):
        return [self._message]


class FakePublisher:
    def __init__(self):
        self.events = []

    async def publish(self, payload):
        self.events.append(payload)


def test_tutor_agent_yields_reply_and_updates_stage():
    class Tutor:
        def turn(self, text, persona, stage, duration_ms=0):
            assert (text, persona, stage) == ("hello", "alex", 0)
            assert duration_ms >= 0
            return agent.TutorReply(reply="Hi there.", stage=1, tip="Smile.")

    publisher = FakePublisher()
    tutor_agent = agent.TutorAgent(tutor=Tutor(), publisher=publisher, persona="alex", stage=0)

    async def collect():
        return [chunk async for chunk in tutor_agent.llm_node(FakeChatContext("hello"), [], None)]

    assert asyncio.run(collect()) == ["Hi there."]
    assert tutor_agent.stage == 1
    assert tutor_agent.last_tip == "Smile."
    assert publisher.events == []


def test_tutor_agent_falls_back_on_error():
    class Tutor:
        def turn(self, text, persona, stage, duration_ms=0):
            raise agent.TutorError("down")

    publisher = FakePublisher()
    tutor_agent = agent.TutorAgent(tutor=Tutor(), publisher=publisher, persona="alex", stage=0)

    async def collect():
        return [chunk async for chunk in tutor_agent.llm_node(FakeChatContext("hello"), [], None)]

    assert asyncio.run(collect()) == []
    assert publisher.events[0]["type"] == "transcript"
    assert publisher.events[0]["role"] == "assistant"
    assert publisher.events[0]["text"] == agent.FALLBACK_REPLY
