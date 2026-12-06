import os
import uuid

import pytest
from fastapi.testclient import TestClient

from app import ratelimit
from app.db import get_db
from app.main import app, create_user
from app.security import hash_password


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def clear_limits():
    ratelimit.reset()
    yield
    ratelimit.reset()


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def make_user(client, *, role="learner"):
    email = f"v1-{uuid.uuid4().hex[:8]}@yiyayo.app"
    if role == "admin":
        with get_db() as conn:
            user_id = create_user(
                conn,
                name="管理员",
                email=email,
                password_hash=hash_password("password123"),
                is_guest=False,
                goal="kaoyan",
                cefr="C1",
                role="admin",
                email_verified=1,
            )
        login = client.post("/api/auth/login", json={"email": email, "password": "password123"})
        return email, login.json()["token"]
    response = client.post(
        "/api/auth/register", json={"email": email, "password": "password123", "name": "测试"}
    )
    return email, response.json()["token"]


def test_email_verification(client, monkeypatch):
    monkeypatch.setenv("YIYAYO_EXPOSE_TOKENS", "1")
    email, token = make_user(client)
    requested = client.post("/api/auth/verify/request", headers=auth(token))
    assert requested.status_code == 200
    dev_token = requested.json()["dev_token"]

    verified = client.post("/api/auth/verify", json={"token": dev_token})
    assert verified.status_code == 200
    assert verified.json()["user"]["email_verified"] is True

    again = client.post("/api/auth/verify", json={"token": dev_token})
    assert again.status_code == 400


def test_password_reset(client, monkeypatch):
    monkeypatch.setenv("YIYAYO_EXPOSE_TOKENS", "1")
    email, token = make_user(client)
    forgot = client.post("/api/auth/forgot", json={"email": email})
    assert forgot.status_code == 200
    reset_token = forgot.json()["dev_token"]

    reset = client.post("/api/auth/reset", json={"token": reset_token, "password": "newpassword1"})
    assert reset.status_code == 200

    assert client.post("/api/auth/login", json={"email": email, "password": "password123"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": email, "password": "newpassword1"}).status_code == 200
    assert client.get("/api/me", headers=auth(token)).status_code == 401

    unknown = client.post("/api/auth/forgot", json={"email": "nobody@yiyayo.app"})
    assert unknown.status_code == 200 and unknown.json()["sent"] is True


def test_sessions_and_change_password(client):
    email, token = make_user(client)
    second = client.post("/api/auth/login", json={"email": email, "password": "password123"}).json()["token"]

    sessions = client.get("/api/auth/sessions", headers=auth(token)).json()["sessions"]
    assert len(sessions) == 2
    assert sum(1 for item in sessions if item["current"]) == 1

    revoked = client.delete("/api/auth/sessions", headers=auth(token)).json()["revoked"]
    assert revoked == 1
    assert client.get("/api/me", headers=auth(second)).status_code == 401

    changed = client.post(
        "/api/auth/change-password",
        json={"current_password": "password123", "new_password": "another123"},
        headers=auth(token),
    )
    assert changed.status_code == 200
    assert client.post("/api/auth/login", json={"email": email, "password": "another123"}).status_code == 200


def test_rate_limit(client):
    for _ in range(3):
        assert client.post("/api/auth/forgot", json={"email": "x@yiyayo.app"}).status_code == 200
    blocked = client.post("/api/auth/forgot", json={"email": "x@yiyayo.app"})
    assert blocked.status_code == 429


def test_admin_content_crud(client):
    _, learner_token = make_user(client)
    assert client.get("/api/admin/lessons", headers=auth(learner_token)).status_code == 403

    _, admin_token = make_user(client, role="admin")
    lesson = {
        "id": f"test-lesson-{uuid.uuid4().hex[:6]}",
        "track": "daily",
        "title": "测试课程",
        "subtitle": "用于测试",
        "cefr": "A2",
        "minutes": 5,
        "sort": 99,
        "objectives": ["目标"],
        "activities": [
            {"type": "choice", "prompt": "Pick one", "options": ["a", "b"], "answer": 1, "explain": "b"}
        ],
    }
    created = client.post("/api/admin/lessons", json=lesson, headers=auth(admin_token))
    assert created.status_code == 200 and created.json()["lesson"]["status"] == "draft"

    public_ids = {item["id"] for item in client.get("/api/catalog/lessons?track=daily").json()["lessons"]}
    assert lesson["id"] not in public_ids
    assert client.get(f"/api/lessons/{lesson['id']}").status_code == 404

    published = client.post(
        f"/api/admin/lessons/{lesson['id']}/publish", json={"published": True}, headers=auth(admin_token)
    )
    assert published.status_code == 200
    public_ids = {item["id"] for item in client.get("/api/catalog/lessons?track=daily").json()["lessons"]}
    assert lesson["id"] in public_ids

    lesson["title"] = "更新后的课程"
    updated = client.put(f"/api/admin/lessons/{lesson['id']}", json=lesson, headers=auth(admin_token))
    assert updated.json()["lesson"]["title"] == "更新后的课程"

    assert client.delete(f"/api/admin/lessons/{lesson['id']}", headers=auth(admin_token)).status_code == 409

    client.post(f"/api/admin/lessons/{lesson['id']}/publish", json={"published": False}, headers=auth(admin_token))
    assert client.delete(f"/api/admin/lessons/{lesson['id']}", headers=auth(admin_token)).status_code == 200


def test_invalid_lesson_rejected(client):
    _, admin_token = make_user(client, role="admin")
    bad = {
        "id": "bad-lesson",
        "track": "nope",
        "title": "x",
        "activities": [{"type": "choice", "prompt": "x", "options": ["a"], "answer": 3}],
    }
    assert client.post("/api/admin/lessons", json=bad, headers=auth(admin_token)).status_code == 400


def test_tutor_uses_llm_then_falls_back(client, monkeypatch):
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.dumps(
                {
                    "choices": [
                        {"message": {"content": "Nice to meet you. What did you do last weekend?\nTIP: 用过去式回答"}}
                    ]
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("LLM_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    try:
        _, token = make_user(client)
        response = client.post(
            "/api/tutor/turn",
            json={"text": "I went hiking with friends.", "persona": "alex", "stage": 1},
            headers=auth(token),
        )
        body = response.json()
        assert body["source"] == "llm"
        assert "What did you do" in body["reply"]
        assert body["tip"] == "用过去式回答"
    finally:
        server.shutdown()

    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:1/v1")
    fallback = client.post(
        "/api/tutor/turn",
        json={"text": "I went hiking with friends.", "persona": "alex", "stage": 1},
        headers=auth(token),
    ).json()
    assert fallback["source"] == "script"
    assert fallback["reply"]
