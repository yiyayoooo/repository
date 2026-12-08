import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.db import get_db
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def register(client):
    email = f"quota-{uuid.uuid4().hex[:8]}@yiyayo.app"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "password123", "name": "额度"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    return body["token"], body["user"]["id"]


def complete(client, token, lesson_id="kaoyan-1"):
    return client.post(f"/api/lessons/{lesson_id}/complete", json={"score": 80}, headers=auth(token))


def tutor(client, token, duration_ms):
    return client.post(
        "/api/tutor/turn",
        json={"text": "I want to practice English.", "persona": "alex", "stage": 0, "duration_ms": duration_ms},
        headers=auth(token),
    )


def subscribe(client, token, plan="plus"):
    checkout = client.post("/api/subscribe", json={"plan": plan}, headers=auth(token))
    assert checkout.status_code == 200, checkout.text
    body = checkout.json()
    if body["mode"] == "immediate":
        return body
    confirmed = client.post(f"/api/billing/checkout/{body['checkout_id']}/confirm", headers=auth(token))
    assert confirmed.status_code == 200, confirmed.text
    return confirmed.json()


def test_first_lesson_allowed_second_blocked(client):
    token, _ = register(client)
    assert complete(client, token, "kaoyan-1").status_code == 200

    blocked = complete(client, token, "kaoyan-2")
    assert blocked.status_code == 402
    body = blocked.json()
    assert body["code"] == "quota"
    assert body["resource"] == "lesson"
    assert body["limit"] == 1
    assert body["used"] == 1
    assert body["upgrade_url"] == "/pricing"
    assert body["detail"]["code"] == "quota"

    quota = client.get("/api/quota", headers=auth(token)).json()
    assert quota["lessons_used"] == 1
    assert quota["lessons_remaining"] == 0
    assert quota["ai_seconds_remaining"] == 180


def test_ai_seconds_boundary_and_usage(client):
    token, _ = register(client)
    assert tutor(client, token, 180_000).status_code == 200

    blocked = tutor(client, token, 1)
    assert blocked.status_code == 402
    body = blocked.json()
    assert body["code"] == "quota"
    assert body["resource"] == "ai_seconds"
    assert body["limit"] == 180
    assert body["used"] == 180

    quota = client.get("/api/quota", headers=auth(token)).json()
    assert quota["ai_seconds_used"] == 180
    assert quota["ai_seconds_remaining"] == 0


def test_paid_plan_is_unlimited(client):
    token, _ = register(client)
    subscribe(client, token, "plus")

    assert complete(client, token, "kaoyan-1").status_code == 200
    assert complete(client, token, "kaoyan-2").status_code == 200
    assert tutor(client, token, 180_000).status_code == 200
    assert tutor(client, token, 180_000).status_code == 200

    quota = client.get("/api/quota", headers=auth(token)).json()
    assert quota["unlimited"] is True
    assert quota["lessons_limit"] is None
    assert quota["ai_seconds_limit"] is None


def test_admin_is_unlimited(client):
    token, user_id = register(client)
    with get_db() as conn:
        conn.execute("UPDATE users SET role = 'admin' WHERE id = ?", (user_id,))
    assert complete(client, token, "kaoyan-1").status_code == 200
    assert complete(client, token, "kaoyan-2").status_code == 200
    assert client.get("/api/quota", headers=auth(token)).json()["unlimited"] is True


def test_quota_resets_on_next_utc_day(client):
    token, user_id = register(client)
    yesterday = (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO daily_activity (user_id, day, lessons, ai_seconds) VALUES (?, ?, 1, 180)",
            (user_id, yesterday),
        )

    assert complete(client, token, "kaoyan-1").status_code == 200
    assert tutor(client, token, 180_000).status_code == 200
    quota = client.get("/api/quota", headers=auth(token)).json()
    assert quota["day"] != yesterday
    assert quota["lessons_used"] == 1
    assert quota["ai_seconds_used"] == 180


def test_quota_requires_auth(client):
    assert client.get("/api/quota").status_code == 401
