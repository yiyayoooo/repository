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
    email = f"report-{uuid.uuid4().hex[:8]}@yiyayo.app"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "password123", "name": "周报"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    return body["token"], body["user"]["id"]


def add_activity(user_id, day, *, lessons=0, answers=0, tutor_turns=0, xp=0):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO daily_activity (user_id, day, lessons, answers, tutor_turns, xp)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, day.isoformat(), lessons, answers, tutor_turns, xp),
        )


def add_attempt(user_id, day, lesson_id, score):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO attempts (user_id, lesson_id, score, xp, completed_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (user_id, lesson_id, score, 10, f"{day.isoformat()}T12:00:00+00:00"),
        )


def test_empty_report_is_displayable(client):
    token, _ = register(client)
    response = client.get("/api/growth/weekly", headers=auth(token))
    assert response.status_code == 200
    body = response.json()
    assert body["has_data"] is False
    assert body["streak"] == 0
    assert body["weakest_track"] is None
    assert body["message"]
    for period in ("this_week", "last_week"):
        item = body[period]
        assert item["lessons"] == 0
        assert item["answers"] == 0
        assert item["xp"] == 0
        assert item["study_days"] == 0
        assert item["streak"] == 0
        assert item["weakest_track"] is None
    assert body["delta"] == {
        "lessons": 0,
        "answers": 0,
        "tutor_turns": 0,
        "xp": 0,
        "study_days": 0,
    }


def test_single_week_summary_and_weakest_track(client):
    token, user_id = register(client)
    today = datetime.now(timezone.utc).date()
    yesterday = today - timedelta(days=1)
    add_activity(user_id, today, lessons=1, answers=2, xp=30)
    add_activity(user_id, yesterday, lessons=1, answers=3, xp=40)
    add_attempt(user_id, today, "kaoyan-1", 80)
    add_attempt(user_id, yesterday, "travel-1", 60)

    body = client.get("/api/growth/weekly", headers=auth(token)).json()
    assert body["has_data"] is True
    this_week = body["this_week"]
    assert this_week["lessons"] == 2
    assert this_week["answers"] == 5
    assert this_week["xp"] == 70
    assert this_week["study_days"] == 2
    assert this_week["streak"] == 2
    assert this_week["weakest_track"] == "travel"
    assert this_week["weakest_track_name"] == "旅游英语"
    assert this_week["weakest_track_avg"] == 60
    assert body["last_week"]["lessons"] == 0
    assert body["delta"]["xp"] == 70
    assert body["weakest_track"] == "travel"


def test_previous_week_comparison(client):
    token, user_id = register(client)
    today = datetime.now(timezone.utc).date()
    add_activity(user_id, today, lessons=1, xp=10)
    add_activity(user_id, today - timedelta(days=8), lessons=1, answers=1, xp=20)
    add_attempt(user_id, today, "kaoyan-1", 90)
    add_attempt(user_id, today - timedelta(days=8), "workplace-1", 50)

    body = client.get("/api/growth/weekly", headers=auth(token)).json()
    assert body["this_week"]["xp"] == 10
    assert body["last_week"]["xp"] == 20
    assert body["this_week"]["answers"] == 0
    assert body["last_week"]["answers"] == 1
    assert body["delta"]["xp"] == -10
    assert body["this_week"]["weakest_track"] == "kaoyan"
    assert body["last_week"]["weakest_track"] == "workplace"
    assert body["range"]["this_week"]["start"] > body["range"]["last_week"]["end"]


def test_report_is_user_scoped(client):
    owner_token, owner_id = register(client)
    other_token, _ = register(client)
    today = datetime.now(timezone.utc).date()
    add_activity(owner_id, today, lessons=1, answers=4, xp=50)
    add_attempt(owner_id, today, "daily-1", 40)

    owner = client.get("/api/growth/weekly", headers=auth(owner_token)).json()
    other = client.get("/api/growth/weekly", headers=auth(other_token)).json()
    assert owner["this_week"]["lessons"] == 1
    assert owner["this_week"]["answers"] == 4
    assert owner["this_week"]["weakest_track"] == "daily"
    assert other["this_week"]["lessons"] == 0
    assert other["this_week"]["answers"] == 0
    assert other["has_data"] is False
    assert other["weakest_track"] is None


def test_report_requires_auth(client):
    assert client.get("/api/growth/weekly").status_code == 401
