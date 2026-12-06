import json
import logging
import uuid

import pytest
from fastapi.testclient import TestClient

from app import observability
from app.db import get_db
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def register(client):
    email = f"obs-{uuid.uuid4().hex[:8]}@yiyayo.app"
    response = client.post(
        "/api/auth/register", json={"email": email, "password": "password123", "name": "观测"}
    )
    assert response.status_code == 200, response.text
    return email, response.json()["token"], response.json()["user"]["id"]


class Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


def test_request_id_is_generated_and_propagated(client):
    generated = client.get("/api/health")
    assert generated.status_code == 200
    request_id = generated.headers.get("X-Request-ID")
    assert request_id and len(request_id) == 32

    supplied = client.get("/api/health", headers={"X-Request-ID": "client-request-123"})
    assert supplied.headers["X-Request-ID"] == "client-request-123"

    invalid = client.get("/api/health", headers={"X-Request-ID": "bad id with spaces"})
    assert invalid.headers["X-Request-ID"] != "bad id with spaces"

    unauthorized = client.get("/api/me", headers={"X-Request-ID": "err-request-123"})
    assert unauthorized.status_code == 401
    assert unauthorized.headers["X-Request-ID"] == "err-request-123"


def test_request_log_has_context_and_no_secrets(client):
    observability.setup_logging()
    handler = Capture()
    logger = logging.getLogger("yiyayo.api")
    logger.addHandler(handler)
    try:
        email, token, _ = register(client)
        client.post("/api/auth/login", json={"email": email, "password": "password123"})
        client.get("/api/me", headers={**auth(token), "X-Request-ID": "log-request-123"})
    finally:
        logger.removeHandler(handler)

    requests = [record for record in handler.records if record.getMessage() == "request"]
    assert requests
    record = next(r for r in requests if getattr(r, "request_id", None) == "log-request-123")
    assert record.method == "GET"
    assert record.path == "/api/me"
    assert record.status == 200
    assert isinstance(record.latency_ms, float)
    assert record.user_id is not None

    serialized = json.dumps([r.__dict__ for r in handler.records], default=str, ensure_ascii=False)
    assert "password123" not in serialized
    assert token not in serialized


def test_metrics_accumulate_and_are_admin_only(client):
    observability.reset_metrics()
    observability.record_provider("asr", 10, True)
    observability.record_provider("asr", 20, True)
    observability.record_provider("asr", 30, False)
    observability.record_provider("tts", 5, True)

    _, learner_token, _ = register(client)
    assert client.get("/api/admin/metrics", headers=auth(learner_token)).status_code == 403

    _, admin_token, admin_id = register(client)
    with get_db() as conn:
        conn.execute("UPDATE users SET role = 'admin' WHERE id = ?", (admin_id,))

    response = client.get("/api/admin/metrics", headers=auth(admin_token))
    assert response.status_code == 200
    providers = response.json()["providers"]
    assert providers["asr"] == {
        "count": 3,
        "success": 2,
        "failure": 1,
        "avg_latency_ms": 20.0,
        "p95_latency_ms": 30.0,
    }
    assert providers["tts"]["count"] == 1
    assert providers["tts"]["success"] == 1


def test_logging_failure_does_not_break_request(client, monkeypatch):
    def boom(**kwargs):
        raise RuntimeError("log sink down")

    monkeypatch.setattr("app.main.observability.log_request", boom)
    response = client.get("/api/health", headers={"X-Request-ID": "resilient-123"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "resilient-123"
