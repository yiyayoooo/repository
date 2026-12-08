import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import analytics
from app.db import get_db
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def register(client):
    email = f"analytics-{uuid.uuid4().hex[:8]}@yiyayo.app"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "password123", "name": "分析"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    return body["token"], body["user"]["id"]


@pytest.fixture(scope="module")
def admin(client):
    token, user_id = register(client)
    with get_db() as conn:
        conn.execute("UPDATE users SET role = 'admin' WHERE id = ?", (user_id,))
    return token


def subscribe_plus(client, token):
    checkout = client.post("/api/subscribe", json={"plan": "plus"}, headers=auth(token))
    assert checkout.status_code == 200, checkout.text
    session = checkout.json()
    confirmed = client.post(f"/api/billing/checkout/{session['checkout_id']}/confirm", headers=auth(token))
    assert confirmed.status_code == 200, confirmed.text


def test_funnel_tracks_registration_to_paid(client, admin):
    before = client.get("/api/admin/funnel?days=30", headers=auth(admin)).json()

    active, _ = register(client)
    placed = client.post("/api/placement", json={"cefr": "B2", "goal": "kaoyan"}, headers=auth(active))
    assert placed.status_code == 200, placed.text
    assert placed.json()["user"]["cefr"] == "B2"
    assert client.post("/api/lessons/kaoyan-1/complete", json={"score": 80}, headers=auth(active)).status_code == 200
    assert client.post(
        "/api/tutor/turn",
        json={"text": "Hello", "persona": "alex", "stage": 0, "duration_ms": 1000},
        headers=auth(active),
    ).status_code == 200
    subscribe_plus(client, active)

    learner, _ = register(client)
    assert client.post("/api/lessons/kaoyan-2/complete", json={"score": 70}, headers=auth(learner)).status_code == 200
    register(client)

    after = client.get("/api/admin/funnel?days=30", headers=auth(admin)).json()
    keys = [step["key"] for step in after["steps"]]
    assert keys == ["registered", "placement", "first_lesson", "first_tutor", "paid"]
    assert after["steps"][0]["rate"] == 1.0

    delta = {key: after["counts"][key] - before["counts"][key] for key in after["counts"]}
    assert delta["registered"] >= 3
    assert delta["placement"] >= 1
    assert delta["first_lesson"] >= 2
    assert delta["first_tutor"] >= 1
    assert delta["paid"] >= 1
    assert after["counts"] == {key: after[key] for key in after["counts"]}
    assert after["days"] == 30
    assert after["start"] <= after["end"]


def test_retention_uses_registration_cohorts(client, admin):
    target = (datetime.now(timezone.utc).date() - timedelta(days=10)).isoformat()
    users = [register(client)[1] for _ in range(3)]
    with get_db() as conn:
        for user_id in users:
            conn.execute("UPDATE users SET created_at = ? WHERE id = ?", (f"{target}T09:00:00+00:00", user_id))
        d1 = (datetime.fromisoformat(target).date() + timedelta(days=1)).isoformat()
        d7 = (datetime.fromisoformat(target).date() + timedelta(days=7)).isoformat()
        conn.execute("INSERT INTO daily_activity (user_id, day, lessons) VALUES (?, ?, 1)", (users[0], d1))
        conn.execute("INSERT INTO daily_activity (user_id, day, lessons) VALUES (?, ?, 1)", (users[1], d1))
        conn.execute("INSERT INTO daily_activity (user_id, day, lessons) VALUES (?, ?, 1)", (users[0], d7))
        # A zero-activity row (e.g. /api/me) must not count as retained.
        conn.execute("INSERT INTO daily_activity (user_id, day) VALUES (?, ?)", (users[2], d1))

    data = client.get("/api/admin/retention?days=56", headers=auth(admin)).json()
    cohort = next(row for row in data["cohorts"] if row["date"] == target)
    assert cohort["size"] == 3
    assert cohort["d1"] == 2
    assert cohort["d7"] == 1
    assert cohort["d1_rate"] == round(2 / 3, 4)
    assert cohort["d7_rate"] == round(1 / 3, 4)
    assert data["days"] == 56
    assert data["summary"]["users"] >= 3

    short = client.get("/api/admin/retention?days=14", headers=auth(admin)).json()
    assert short["days"] == 14
    assert any(row["date"] == target for row in short["cohorts"])


def test_analytics_is_admin_only(client):
    token, _ = register(client)
    assert client.get("/api/admin/funnel", headers=auth(token)).status_code == 403
    assert client.get("/api/admin/retention", headers=auth(token)).status_code == 403
    assert client.get("/api/admin/funnel").status_code == 401


def test_placement_validation(client):
    token, _ = register(client)
    assert client.post("/api/placement", json={"cefr": "Z9"}, headers=auth(token)).status_code == 400
    assert client.post("/api/placement", json={"cefr": "B1", "goal": "nope"}, headers=auth(token)).status_code == 400


def test_analytics_empty_database():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE users (
          id INTEGER PRIMARY KEY, is_guest INTEGER, created_at TEXT, cefr TEXT,
          plan TEXT, placement_completed_at TEXT
        );
        CREATE TABLE attempts (user_id INTEGER);
        CREATE TABLE tutor_sessions (user_id INTEGER);
        CREATE TABLE voice_sessions (user_id INTEGER);
        CREATE TABLE daily_activity (
          user_id INTEGER, day TEXT, lessons INTEGER, answers INTEGER,
          tutor_turns INTEGER, xp INTEGER, ai_seconds INTEGER
        );
        """
    )
    funnel = analytics.funnel(conn, 30)
    assert funnel["counts"] == {
        "registered": 0,
        "placement": 0,
        "first_lesson": 0,
        "first_tutor": 0,
        "paid": 0,
    }
    assert [step["count"] for step in funnel["steps"]] == [0, 0, 0, 0, 0]
    retention = analytics.retention(conn, 56)
    assert retention["cohorts"] == []
    assert retention["summary"] == {"cohorts": 0, "users": 0, "d1": 0, "d1_rate": 0.0, "d7": 0, "d7_rate": 0.0}
