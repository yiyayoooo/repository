import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import review
from app.db import get_db
from app.main import app
from app.plan import build_plan

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)

LESSONS = [
    {"id": "kaoyan-1", "track": "kaoyan", "title": "主干", "cefr": "A2", "sort": 1},
    {"id": "kaoyan-2", "track": "kaoyan", "title": "熟词僻义", "cefr": "B1", "sort": 2},
    {"id": "kaoyan-3", "track": "kaoyan", "title": "长难句", "cefr": "B2", "sort": 3},
    {"id": "workplace-1", "track": "workplace", "title": "会议开场", "cefr": "B1", "sort": 1},
    {"id": "travel-1", "track": "travel", "title": "机场值机", "cefr": "A2", "sort": 1},
    {"id": "travel-2", "track": "travel", "title": "酒店入住", "cefr": "B1", "sort": 2},
]


def attempt(lesson_id, score, day="2026-01-10"):
    return {"lesson_id": lesson_id, "score": score, "completed_at": f"{day}T12:00:00+00:00"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def register(client):
    email = f"plan-{uuid.uuid4().hex[:8]}@yiyayo.app"
    response = client.post(
        "/api/auth/register", json={"email": email, "password": "password123", "name": "计划"}
    )
    assert response.status_code == 200, response.text
    return response.json()["token"], response.json()["user"]["id"]


def test_review_lesson_and_tutor_are_selected():
    plan = build_plan(
        goal="kaoyan",
        cefr="B1",
        lessons=LESSONS,
        attempts=[attempt("kaoyan-1", 60)],
        due_reviews=3,
        streak=2,
        now=NOW,
    )
    assert [task["kind"] for task in plan["tasks"]] == ["review", "lesson", "tutor"]
    assert plan["tasks"][0]["count"] == 3
    assert plan["tasks"][1]["lesson_id"] == "kaoyan-2"
    assert "平均 60" in plan["tasks"][1]["reason"]
    assert plan["tasks"][2]["persona"] == "sam"
    assert "连续学习 2 天" in plan["tasks"][2]["reason"]


def test_no_due_reviews_skips_review_task():
    plan = build_plan(
        goal="kaoyan",
        cefr="B1",
        lessons=LESSONS,
        attempts=[],
        due_reviews=0,
        streak=0,
        now=NOW,
    )
    assert [task["kind"] for task in plan["tasks"]] == ["lesson", "tutor"]
    assert "今天开始也不晚" in plan["tasks"][1]["reason"]


def test_all_completed_uses_lowest_score_lesson():
    plan = build_plan(
        goal="kaoyan",
        cefr="B2",
        lessons=LESSONS[:2],
        attempts=[attempt("kaoyan-1", 80), attempt("kaoyan-2", 50)],
        due_reviews=0,
        streak=3,
        now=NOW,
    )
    lesson = plan["tasks"][0]
    assert lesson["lesson_id"] == "kaoyan-2"
    assert lesson["title"].startswith("复习")
    assert "最近得分 50" in lesson["reason"]


def test_empty_lessons_falls_back_to_catalog():
    plan = build_plan(
        goal="kaoyan",
        cefr="B1",
        lessons=[],
        attempts=[],
        due_reviews=0,
        streak=0,
        now=NOW,
    )
    lesson = plan["tasks"][0]
    assert lesson["lesson_id"] is None
    assert lesson["href"] == "/learn"
    assert lesson["title"] == "浏览课程目录"


def test_cefr_and_goal_choose_track_and_level():
    plan = build_plan(
        goal="travel",
        cefr="A1",
        lessons=LESSONS,
        attempts=[],
        due_reviews=0,
        streak=0,
        now=NOW,
    )
    assert plan["tasks"][0]["lesson_id"] == "travel-1"
    assert plan["tasks"][1]["persona"] == "mia"
    assert plan["tasks"][1]["href"] == "/tutor?persona=mia"

    workplace = build_plan(
        goal="workplace",
        cefr="B1",
        lessons=LESSONS,
        attempts=[],
        due_reviews=0,
        streak=0,
        now=NOW,
    )
    assert workplace["tasks"][0]["lesson_id"] == "workplace-1"
    assert workplace["tasks"][1]["persona"] == "alex"


def test_old_attempts_do_not_count_as_recent_accuracy():
    plan = build_plan(
        goal="kaoyan",
        cefr="B1",
        lessons=LESSONS,
        attempts=[attempt("kaoyan-1", 90, day="2025-12-01")],
        due_reviews=0,
        streak=1,
        now=NOW,
    )
    assert "还没有最近 14 天的学习记录" in plan["tasks"][1]["reason"]


def test_plan_is_deterministic():
    kwargs = dict(
        goal="daily",
        cefr="B1",
        lessons=LESSONS,
        attempts=[attempt("kaoyan-1", 70)],
        due_reviews=2,
        streak=1,
        now=NOW,
    )
    assert build_plan(**kwargs) == build_plan(**kwargs)


def test_growth_today_includes_plan_and_due_reviews(client):
    token, user_id = register(client)
    body = client.get("/api/growth/today", headers=auth(token)).json()
    assert len(body["tasks"]) == 3
    assert body["plan"]["source"] == "rules"
    assert [task["kind"] for task in body["plan"]["tasks"]] == ["lesson", "tutor"]

    with get_db() as conn:
        review.enqueue(
            conn,
            user_id,
            "kaoyan-1",
            0,
            {"type": "choice", "prompt": "p", "options": ["a", "b"]},
            1,
            "a",
        )
        conn.execute(
            "UPDATE review_items SET due_at = '2000-01-01T00:00:00+00:00' WHERE user_id = ?",
            (user_id,),
        )

    body = client.get("/api/growth/today", headers=auth(token)).json()
    assert body["plan"]["tasks"][0]["kind"] == "review"
    assert body["plan"]["tasks"][0]["count"] == 1
    assert len(body["tasks"]) == 3
