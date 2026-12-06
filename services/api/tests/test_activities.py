import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import LessonIn, app, grade, validate_lesson

LISTEN_CHOICE = {
    "type": "listen",
    "prompt": "听录音，选出说话人想确认的内容。",
    "audio": "Sorry to jump in, but could we clarify the timeline?",
    "question": {
        "type": "choice",
        "options": ["Clarify the timeline.", "End the meeting.", "Assign tasks."],
        "answer": 0,
    },
    "explain": "clarify the timeline = 确认时间线。",
}

SHADOW = {
    "type": "shadow",
    "prompt": "I'm a product designer. What about you?",
    "keywords": ["product designer", "what about you"],
    "min_hits": 2,
    "explain": "注意 designer 的重音。",
}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def lesson_with(activities):
    return LessonIn(
        id="test-activity",
        track="workplace",
        title="测试活动",
        activities=activities,
    )


def test_listen_choice_correct_and_wrong():
    assert grade(LISTEN_CHOICE, 0)["correct"] is True
    assert grade(LISTEN_CHOICE, 0)["score"] == 100
    wrong = grade(LISTEN_CHOICE, 1)
    assert wrong["correct"] is False
    assert wrong["score"] == 0
    assert wrong["expected"] == "Clarify the timeline."


def test_listen_fill_uses_nested_question():
    activity = {
        "type": "listen",
        "prompt": "听录音填空。",
        "audio": "Could we clarify the timeline?",
        "question": {"type": "fill", "answer": ["timeline"], "explain": "timeline = 时间线"},
    }
    assert grade(activity, "Timeline")["correct"] is True
    assert grade(activity, "deadline")["correct"] is False
    assert grade(activity, "deadline")["explain"] == "timeline = 时间线"


def test_listen_without_question_scores_zero():
    result = grade({"type": "listen", "prompt": "听", "audio": "hello"}, 0)
    assert result["correct"] is False
    assert result["score"] == 0
    assert result["expected"] == "hello"


def test_shadow_keyword_hits_and_similarity():
    result = grade(SHADOW, "I'm a product designer. What about you?")
    assert result["correct"] is True
    assert result["score"] == 100
    assert result["expected"] == SHADOW["prompt"]

    partial = grade(SHADOW, "I am a product designer")
    assert partial["correct"] is False
    assert 0 < partial["score"] < 100


def test_shadow_miss_and_empty_fall_back():
    miss = grade(SHADOW, "I don't know")
    assert miss["correct"] is False
    assert miss["score"] < 50

    empty = grade(SHADOW, "")
    assert empty["correct"] is False
    assert empty["score"] == 0

    missing = grade(SHADOW, None)
    assert missing["correct"] is False
    assert missing["score"] == 0


def test_validate_lesson_accepts_new_activity_types():
    validate_lesson(lesson_with([LISTEN_CHOICE, SHADOW]))


@pytest.mark.parametrize(
    "activity",
    [
        {**LISTEN_CHOICE, "audio": ""},
        {**LISTEN_CHOICE, "question": {"type": "choice", "options": [], "answer": 0}},
        {**SHADOW, "keywords": []},
    ],
)
def test_validate_lesson_rejects_invalid_new_activities(activity):
    with pytest.raises(HTTPException) as exc:
        validate_lesson(lesson_with([activity]))
    assert exc.value.status_code == 400


def test_seed_lessons_include_listen_and_shadow(client):
    workplace = client.get("/api/lessons/workplace-1").json()
    assert any(item["type"] == "listen" for item in workplace["activities"])

    daily = client.get("/api/lessons/daily-1").json()
    assert any(item["type"] == "shadow" for item in daily["activities"])
