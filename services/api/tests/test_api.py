import json
import uuid
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from app.db import init_db
from app.main import app
from app.seed_data import LESSONS

CEFR_ORDER = {"A1": 0, "A2": 1, "B1": 2, "B2": 3, "C1": 4, "C2": 5}
ACTIVITY_FIELDS = {
    "choice": {"prompt", "options", "answer", "explain"},
    "fill": {"prompt", "answer", "explain"},
    "order": {"prompt", "items", "answer", "explain"},
    "retell": {"prompt", "keywords", "min_hits", "explain"},
    "listen": {"prompt", "audio", "question", "explain"},
    "shadow": {"prompt", "keywords", "min_hits", "explain"},
}
TRACK_COUNTS = {"kaoyan": 6, "workplace": 6, "travel": 6, "daily": 6}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def register(client, password="password123"):
    email = f"user-{uuid.uuid4().hex[:8]}@yiyayo.app"
    response = client.post(
        "/api/auth/register", json={"email": email, "password": password, "name": "测试"}
    )
    assert response.status_code == 200, response.text
    return email, response.json()["token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_health(client):
    import os

    health = client.get("/api/health").json()
    expected = "postgresql" if os.environ.get("DATABASE_URL", "").startswith("postgres") else "sqlite"
    assert health["version"] == "1.3.0"
    assert health["db"] == expected


def test_guest_and_auth_required(client):
    response = client.post("/api/auth/guest", json={"name": "游客"})
    assert response.status_code == 200
    assert response.json()["user"]["is_guest"] is True
    assert client.get("/api/me").status_code == 401


def test_register_login_and_duplicate(client):
    email, token = register(client)
    me = client.get("/api/me", headers=auth(token)).json()
    assert me["user"]["email"] == email
    assert me["user"]["is_guest"] is False

    login = client.post("/api/auth/login", json={"email": email, "password": "password123"})
    assert login.status_code == 200
    bad = client.post("/api/auth/login", json={"email": email, "password": "nope-nope"})
    assert bad.status_code == 401
    duplicate = client.post(
        "/api/auth/register", json={"email": email, "password": "password123", "name": "重复"}
    )
    assert duplicate.status_code == 409
    weak = client.post(
        "/api/auth/register", json={"email": f"{uuid.uuid4().hex[:6]}@x.app", "password": "short"}
    )
    assert weak.status_code == 400


def test_guest_upgrade(client):
    guest = client.post("/api/auth/guest", json={}).json()
    token = guest["token"]
    email = f"up-{uuid.uuid4().hex[:8]}@yiyayo.app"
    upgraded = client.post(
        "/api/auth/upgrade", json={"email": email, "password": "password123"}, headers=auth(token)
    )
    assert upgraded.status_code == 200
    assert upgraded.json()["user"]["email"] == email
    assert upgraded.json()["user"]["is_guest"] is False


def test_seed_lessons_cover_24():
    assert len(LESSONS) == 24

    ids = [lesson["id"] for lesson in LESSONS]
    assert len(ids) == len(set(ids))

    counts = Counter(lesson["track"] for lesson in LESSONS)
    assert counts == TRACK_COUNTS

    seen_types = set()
    for lesson in LESSONS:
        assert 3 <= len(lesson["activities"]) <= 4, lesson["id"]
        json.loads(json.dumps(lesson["activities"], ensure_ascii=False))
        for activity in lesson["activities"]:
            kind = activity["type"]
            assert kind in ACTIVITY_FIELDS, lesson["id"]
            assert ACTIVITY_FIELDS[kind] <= set(activity), lesson["id"]
            seen_types.add(kind)
            if kind == "choice":
                assert isinstance(activity["answer"], int)
                assert 0 <= activity["answer"] < len(activity["options"])
            elif kind == "fill":
                assert activity["answer"] and all(isinstance(item, str) for item in activity["answer"])
            elif kind == "order":
                assert activity["answer"] == activity["items"]
            elif kind == "retell":
                assert 0 < activity["min_hits"] <= len(activity["keywords"])
            elif kind == "listen":
                assert activity["audio"]
                assert activity["question"]["type"] in {"choice", "fill"}
            elif kind == "shadow":
                assert 0 < activity["min_hits"] <= len(activity["keywords"])
    assert seen_types == set(ACTIVITY_FIELDS)

    for track in TRACK_COUNTS:
        ordered = sorted((l for l in LESSONS if l["track"] == track), key=lambda l: l["sort"])
        assert [l["sort"] for l in ordered] == [1, 2, 3, 4, 5, 6]
        levels = [CEFR_ORDER[l["cefr"]] for l in ordered]
        assert levels == sorted(levels)
        assert levels[0] == CEFR_ORDER["A2"]
        assert levels[-1] == CEFR_ORDER["B2"]


def test_empty_db_seeds_24_lessons_idempotently(client, monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'fresh.db'}")
    init_db()
    init_db()

    lessons = client.get("/api/catalog/lessons").json()["lessons"]
    assert len(lessons) == 24
    assert Counter(lesson["track"] for lesson in lessons) == TRACK_COUNTS


def test_lesson_grading(client):
    _, token = register(client)
    lesson = client.get("/api/lessons/kaoyan-1").json()
    assert len(lesson["activities"]) == 3

    wrong = client.post(
        "/api/lessons/kaoyan-1/answer", json={"activity_index": 0, "answer": 2}, headers=auth(token)
    ).json()
    assert wrong["correct"] is False and wrong["score"] == 0

    right = client.post(
        "/api/lessons/kaoyan-1/answer", json={"activity_index": 0, "answer": 0}, headers=auth(token)
    ).json()
    assert right["correct"] is True and right["score"] == 100

    fill = client.post(
        "/api/lessons/kaoyan-1/answer", json={"activity_index": 2, "answer": "suggests"}, headers=auth(token)
    ).json()
    assert fill["correct"] is True

    bad_index = client.post(
        "/api/lessons/kaoyan-1/answer", json={"activity_index": 99, "answer": 0}, headers=auth(token)
    )
    assert bad_index.status_code == 400


def test_complete_and_daily_tasks(client):
    _, token = register(client)
    completed = client.post("/api/lessons/kaoyan-1/complete", json={"score": 90}, headers=auth(token)).json()
    assert completed["xp_earned"] == 38
    assert completed["streak"] == 1
    assert completed["today"]["tasks"][0]["done"] is True

    growth = client.get("/api/growth/today", headers=auth(token)).json()
    assert growth["lessons"] == 1
    assert growth["week_xp"] >= 38


def test_exam_flow(client):
    _, token = register(client)
    created = client.post("/api/exams", json={"track": "kaoyan", "count": 8}, headers=auth(token)).json()
    assert created["total"] == 8
    assert "answer" not in created["questions"][0]

    answers = [0] * created["total"]
    submitted = client.post(
        f"/api/exams/{created['id']}/submit", json={"answers": answers}, headers=auth(token)
    ).json()
    assert 0 <= submitted["score"] <= 100
    assert len(submitted["detail"]) == 8

    again = client.post(
        f"/api/exams/{created['id']}/submit", json={"answers": answers}, headers=auth(token)
    )
    assert again.status_code == 409

    review = client.get(f"/api/exams/{created['id']}", headers=auth(token)).json()
    assert review["score"] == submitted["score"]


def test_leaderboard_and_admin(client):
    _, token = register(client)
    client.post("/api/lessons/kaoyan-1/complete", json={"score": 80}, headers=auth(token))
    board = client.get("/api/growth/leaderboard", headers=auth(token)).json()
    assert board["me"]["rank"] >= 1
    assert board["me"]["xp"] > 0

    stats = client.get("/api/admin/stats").json()
    assert stats["registered"] >= 1
    assert stats["attempts"] >= 1
