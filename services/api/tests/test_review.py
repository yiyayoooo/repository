import uuid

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


def make_user(client):
    email = f"review-{uuid.uuid4().hex[:8]}@yiyayo.app"
    response = client.post(
        "/api/auth/register", json={"email": email, "password": "password123", "name": "复习"}
    )
    assert response.status_code == 200, response.text
    token = response.json()["token"]
    user_id = response.json()["user"]["id"]
    return user_id, token


def items_for(user_id):
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM review_items WHERE user_id = ? ORDER BY id", (user_id,)
        ).fetchall()


def make_due(user_id):
    with get_db() as conn:
        conn.execute(
            "UPDATE review_items SET due_at = '2000-01-01T00:00:00+00:00' WHERE user_id = ?",
            (user_id,),
        )


def test_wrong_answer_enqueues(client):
    user_id, token = make_user(client)
    response = client.post(
        "/api/lessons/kaoyan-1/answer",
        json={"activity_index": 0, "answer": 1},
        headers=auth(token),
    )
    assert response.status_code == 200
    assert response.json()["correct"] is False

    items = items_for(user_id)
    assert len(items) == 1
    item = items[0]
    assert item["lesson_id"] == "kaoyan-1"
    assert item["activity_index"] == 0
    assert item["activity_type"] == "choice"
    assert item["prompt"]
    assert item["user_answer"] == "The committee released yesterday."
    assert item["correct_answer"] == "The report shows a decline."
    assert item["interval_days"] == 1
    assert item["ease"] == 2.5
    assert item["due_at"] > item["created_at"]

    # Not due until tomorrow, so the queue stays empty.
    queue = client.get("/api/review/queue", headers=auth(token)).json()
    assert queue == {"items": [], "count": 0}

    # Answering the same item wrong again upserts instead of duplicating.
    client.post(
        "/api/lessons/kaoyan-1/answer",
        json={"activity_index": 0, "answer": 2},
        headers=auth(token),
    )
    items = items_for(user_id)
    assert len(items) == 1
    assert items[0]["user_answer"] == "The report released a decline."


def test_correct_answer_not_enqueued(client):
    user_id, token = make_user(client)
    response = client.post(
        "/api/lessons/kaoyan-1/answer",
        json={"activity_index": 0, "answer": 0},
        headers=auth(token),
    )
    assert response.status_code == 200
    assert response.json()["correct"] is True
    assert items_for(user_id) == []


def test_queue_due_filter_and_isolation(client):
    user_id, token = make_user(client)
    other_id, other_token = make_user(client)

    client.post(
        "/api/lessons/kaoyan-1/answer",
        json={"activity_index": 0, "answer": 1},
        headers=auth(token),
    )
    make_due(user_id)

    queue = client.get("/api/review/queue", headers=auth(token)).json()
    assert queue["count"] == 1
    assert queue["items"][0]["lesson_title"] == "长难句：先找主干"

    assert client.get("/api/review/queue", headers=auth(other_token)).json()["count"] == 0
    assert items_for(other_id) == []


def test_queue_limit_is_twenty(client):
    user_id, token = make_user(client)
    with get_db() as conn:
        for index in range(25):
            conn.execute(
                "INSERT INTO review_items"
                " (user_id, lesson_id, activity_index, activity_type, prompt, user_answer,"
                " correct_answer, interval_days, ease, due_at, created_at, updated_at)"
                " VALUES (?, 'kaoyan-1', ?, 'fill', 'p', 'a', 'b', 1, 2.5,"
                " '2000-01-01T00:00:00+00:00', '2000-01-01T00:00:00+00:00', '2000-01-01T00:00:00+00:00')",
                (user_id, index),
            )
    queue = client.get("/api/review/queue", headers=auth(token)).json()
    assert queue["count"] == 20


def test_rating_advances_schedule(client):
    user_id, token = make_user(client)
    client.post(
        "/api/lessons/kaoyan-1/answer",
        json={"activity_index": 0, "answer": 1},
        headers=auth(token),
    )
    item = client.get("/api/review/queue", headers=auth(token)).json()["items"]
    assert item == []
    with get_db() as conn:
        row = conn.execute("SELECT id FROM review_items WHERE user_id = ?", (user_id,)).fetchone()
    make_due(user_id)
    item_id = row["id"]

    good = client.post(f"/api/review/{item_id}", json={"rating": "good"}, headers=auth(token))
    assert good.status_code == 200
    scheduled = good.json()["item"]
    assert scheduled["interval_days"] == 3
    assert scheduled["ease"] == 2.5
    assert scheduled["due_at"] > scheduled["updated_at"]
    assert client.get("/api/review/queue", headers=auth(token)).json()["count"] == 0

    make_due(user_id)
    again = client.post(f"/api/review/{item_id}", json={"rating": "again"}, headers=auth(token)).json()["item"]
    assert again["interval_days"] == 1
    assert again["ease"] == 2.3

    assert client.post(f"/api/review/{item_id}", json={"rating": "nope"}, headers=auth(token)).status_code == 400


def test_rating_other_users_item_is_404(client):
    owner_id, owner_token = make_user(client)
    _, stranger_token = make_user(client)
    client.post(
        "/api/lessons/kaoyan-1/answer",
        json={"activity_index": 0, "answer": 1},
        headers=auth(owner_token),
    )
    with get_db() as conn:
        row = conn.execute("SELECT id FROM review_items WHERE user_id = ?", (owner_id,)).fetchone()

    response = client.post(f"/api/review/{row['id']}", json={"rating": "good"}, headers=auth(stranger_token))
    assert response.status_code == 404
