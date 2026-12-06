import json
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.db import get_db
from app.main import app

LIVEKIT_ENV = {
    "LIVEKIT_URL": "wss://livekit.example.test",
    "LIVEKIT_API_KEY": "lk-test-key",
    "LIVEKIT_API_SECRET": "lk-test-secret",
}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def register(client):
    email = f"realtime-{uuid.uuid4().hex[:8]}@yiyayo.app"
    response = client.post(
        "/api/auth/register", json={"email": email, "password": "password123", "name": "实时"}
    )
    assert response.status_code == 200, response.text
    return response.json()["token"], response.json()["user"]["id"]


def clear_livekit(monkeypatch):
    for name in LIVEKIT_ENV:
        monkeypatch.delenv(name, raising=False)


def test_status_and_token_require_config(client, monkeypatch):
    clear_livekit(monkeypatch)
    token, _ = register(client)

    status = client.get("/api/realtime/status", headers=auth(token))
    assert status.status_code == 200
    assert status.json() == {
        "configured": False,
        "url": None,
        "token_ttl_seconds": 600,
    }
    assert client.post("/api/realtime/token", headers=auth(token)).status_code == 503


def test_realtime_requires_auth(client, monkeypatch):
    clear_livekit(monkeypatch)
    assert client.get("/api/realtime/status").status_code == 401
    assert client.post("/api/realtime/token").status_code == 401


def test_token_grants_are_scoped_and_short_lived(client, monkeypatch):
    for name, value in LIVEKIT_ENV.items():
        monkeypatch.setenv(name, value)
    token, user_id = register(client)

    response = client.post("/api/realtime/token", headers=auth(token))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["url"] == LIVEKIT_ENV["LIVEKIT_URL"]
    assert body["room"].startswith(f"yiyayo-{user_id}-")
    assert body["identity"].startswith(f"user-{user_id}-")
    assert "lk-test-secret" not in response.text

    payload = jwt.decode(
        body["token"], LIVEKIT_ENV["LIVEKIT_API_SECRET"], algorithms=["HS256"], options={"verify_aud": False}
    )
    assert payload["iss"] == LIVEKIT_ENV["LIVEKIT_API_KEY"]
    assert payload["sub"] == body["identity"]
    assert payload["exp"] - payload["nbf"] == 600
    assert payload["video"] == {
        "room": body["room"],
        "roomJoin": True,
        "canPublish": True,
        "canSubscribe": True,
        "canPublishData": True,
    }
    metadata = json.loads(payload["metadata"])
    assert metadata["room"] == body["room"]
    assert metadata["user_id"] == user_id
    assert metadata["api_token"] == body["api_token"]

    me = client.get("/api/me", headers=auth(body["api_token"]))
    assert me.status_code == 200
    assert me.json()["user"]["id"] == user_id

    with get_db() as conn:
        row = conn.execute(
            "SELECT expires_at FROM tokens WHERE token = ?", (body["api_token"],)
        ).fetchone()
    expires_at = datetime.fromisoformat(row["expires_at"])
    remaining = expires_at - datetime.now(timezone.utc)
    assert timedelta(minutes=59) < remaining <= timedelta(hours=1)

    second = client.post("/api/realtime/token", headers=auth(token)).json()
    assert second["room"] != body["room"]
    assert second["identity"] != body["identity"]


def test_expired_api_token_is_rejected(client):
    _, user_id = register(client)
    expired = f"expired-{uuid.uuid4().hex}"
    now = datetime.now(timezone.utc)
    with get_db() as conn:
        conn.execute(
            "INSERT INTO tokens (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (expired, user_id, (now - timedelta(hours=2)).isoformat(), (now - timedelta(hours=1)).isoformat()),
        )
    assert client.get("/api/me", headers=auth(expired)).status_code == 401
