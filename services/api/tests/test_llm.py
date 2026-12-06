import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import llm

CANNED_CONTENT = (
    "That sounds like a solid plan. Which deadline matters most?\n"
    "TIP: 用 'deadline' 指截止时间。"
)


def _make_handler(status: int, delay: float, content: str, received: list[dict]):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            received.append(
                {
                    "path": self.path,
                    "body": json.loads(raw.decode("utf-8")) if raw else {},
                }
            )
            if delay:
                time.sleep(delay)
            if status != 200:
                self._send(status, {"error": "server error"})
                return
            self._send(
                200,
                {
                    "id": "chatcmpl-test",
                    "object": "chat.completion",
                    "model": "test-model",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": content},
                            "finish_reason": "stop",
                        }
                    ],
                },
            )

        def _send(self, status: int, payload: dict) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, _format: str, *args) -> None:
            return

    return Handler


@pytest.fixture
def llm_server():
    servers = []
    received: list[dict] = []

    def start(
        status: int = 200, delay: float = 0.0, content: str = CANNED_CONTENT
    ) -> str:
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0), _make_handler(status, delay, content, received)
        )
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        host, port = server.server_address[:2]
        return f"http://{host}:{port}/v1"

    yield start, received

    for server in servers:
        server.shutdown()
        server.server_close()


def _configure(monkeypatch, base_url: str) -> None:
    monkeypatch.setenv("LLM_BASE_URL", base_url)
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL", "test-model")


def test_success_returns_reply_and_tip(llm_server, monkeypatch):
    start, received = llm_server
    _configure(monkeypatch, start())

    result = llm.tutor_reply(
        "alex",
        1,
        "We might miss the deadline.",
        [{"role": "assistant", "content": "Quick update?"}],
    )

    assert result == {
        "reply": "That sounds like a solid plan. Which deadline matters most?",
        "tip": "用 'deadline' 指截止时间。",
    }
    assert received[0]["path"] == "/v1/chat/completions"
    body = received[0]["body"]
    assert body["model"] == "test-model"
    assert body["messages"][0]["role"] == "system"
    assert "CEFR level B1" in body["messages"][0]["content"]
    assert body["messages"][-1] == {
        "role": "user",
        "content": "We might miss the deadline.",
    }


def test_unknown_persona_falls_back_to_alex(llm_server, monkeypatch):
    start, received = llm_server
    _configure(monkeypatch, start())

    llm.tutor_reply("nobody", 0, "Hello", [])

    system = received[0]["body"]["messages"][0]["content"]
    assert "You are Alex" in system


def test_http_500_returns_none(llm_server, monkeypatch):
    start, _ = llm_server
    _configure(monkeypatch, start(status=500))

    assert llm.tutor_reply("sam", 0, "Hello", []) is None


def test_missing_config_returns_none(monkeypatch):
    for name in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)

    assert llm.tutor_reply("mia", 0, "Where is the gate?", []) is None


def test_timeout_returns_none(llm_server, monkeypatch):
    start, _ = llm_server
    _configure(monkeypatch, start(delay=1.5))
    monkeypatch.setattr(llm, "TIMEOUT_SECONDS", 0.2)

    assert llm.tutor_reply("alex", 0, "Hello", []) is None
