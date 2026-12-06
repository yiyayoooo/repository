import uuid

import pytest
from fastapi.testclient import TestClient

from app import voice_sessions
from app.db import get_db
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def register(client):
    email = f"voice-{uuid.uuid4().hex[:8]}@yiyayo.app"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "password123", "name": "语音"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    return body["token"], body["user"]["id"]


def create_session(client, token, **overrides):
    payload = {
        "room": "yiyayo-room-1",
        "started_at": "2026-01-01T10:00:00+00:00",
        "ended_at": "2026-01-01T10:05:00+00:00",
        "turns": 4,
        "asr_ms": 120,
        "llm_ms": 340,
        "tts_ms": 90,
        "total_ms": 550,
        "transcript": "Hello, I want to practice English.",
    }
    payload.update(overrides)
    response = client.post("/api/voice/sessions", json=payload, headers=auth(token))
    assert response.status_code == 200, response.text
    return response.json()["session"]


def test_create_and_list_sessions_are_user_scoped(client):
    token, user_id = register(client)
    other_token, _ = register(client)

    session = create_session(client, token)
    assert session["id"].startswith("vs_")
    assert session["room"] == "yiyayo-room-1"
    assert session["turns"] == 4
    assert session["asr_ms"] == 120
    assert session["llm_ms"] == 340
    assert session["tts_ms"] == 90
    assert session["total_ms"] == 550

    mine = client.get("/api/voice/sessions", headers=auth(token))
    assert mine.status_code == 200
    ids = [item["id"] for item in mine.json()["sessions"]]
    assert session["id"] in ids

    theirs = client.get("/api/voice/sessions", headers=auth(other_token))
    assert theirs.status_code == 200
    assert all(item["id"] != session["id"] for item in theirs.json()["sessions"])

    assert client.get("/api/voice/sessions").status_code == 401
    assert client.post("/api/voice/sessions", json={"room": "x"}).status_code == 401

    with get_db() as conn:
        row = conn.execute(
            "SELECT user_id FROM voice_sessions WHERE id = ?", (session["id"],)
        ).fetchone()
    assert row["user_id"] == user_id


def test_session_fields_are_clipped_and_latency_is_sane(client):
    token, _ = register(client)
    session = create_session(
        client,
        token,
        room="r" * 300,
        transcript="x" * 1000,
        error="e" * 1000,
        turns=99999,
        asr_ms=-5,
        llm_ms=24 * 60 * 60 * 1000 + 1,
        tts_ms=0,
        total_ms=0,
    )
    assert len(session["room"]) == voice_sessions.MAX_ROOM_CHARS
    assert len(session["transcript"]) == voice_sessions.MAX_TRANSCRIPT_CHARS
    assert len(session["error"]) == voice_sessions.MAX_ERROR_CHARS
    assert session["turns"] == voice_sessions.MAX_TURNS
    assert session["asr_ms"] == 0
    assert session["llm_ms"] == voice_sessions.MAX_LATENCY_MS


def test_list_respects_limit(client):
    token, _ = register(client)
    for _ in range(3):
        create_session(client, token)
    response = client.get("/api/voice/sessions?limit=1", headers=auth(token))
    assert response.status_code == 200
    assert len(response.json()["sessions"]) == 1


def test_admin_stats_include_voice_aggregates(client):
    token, user_id = register(client)
    create_session(client, token, asr_ms=10, llm_ms=20, tts_ms=30, total_ms=60)
    with get_db() as conn:
        conn.execute("UPDATE users SET role = 'admin' WHERE id = ?", (user_id,))

    response = client.get("/api/admin/stats", headers=auth(token))
    assert response.status_code == 200
    body = response.json()
    assert body["voice_sessions"] >= 1
    assert body["voice"]["sessions"] >= 1
    assert set(body["voice"]["avg_ms"]) == {"asr_ms", "llm_ms", "tts_ms", "total_ms"}
    assert set(body["voice"]["p95_ms"]) == {"asr_ms", "llm_ms", "tts_ms", "total_ms"}


def test_aggregate_rows_empty_and_percentile():
    empty = voice_sessions.aggregate_rows([])
    assert empty == {
        "sessions": 0,
        "avg_ms": {"asr_ms": 0, "llm_ms": 0, "tts_ms": 0, "total_ms": 0},
        "p95_ms": {"asr_ms": 0, "llm_ms": 0, "tts_ms": 0, "total_ms": 0},
    }

    rows = [
        {"asr_ms": 10, "llm_ms": 100, "tts_ms": 1, "total_ms": 111},
        {"asr_ms": 20, "llm_ms": 200, "tts_ms": 2, "total_ms": 222},
        {"asr_ms": 100, "llm_ms": 300, "tts_ms": 3, "total_ms": 403},
    ]
    result = voice_sessions.aggregate_rows(rows)
    assert result["sessions"] == 3
    assert result["avg_ms"]["asr_ms"] == 43
    assert result["p95_ms"]["asr_ms"] == 100
