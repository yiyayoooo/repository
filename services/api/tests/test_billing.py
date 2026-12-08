import hashlib
import hmac
import json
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
    email = f"billing-{uuid.uuid4().hex[:8]}@yiyayo.app"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "password123", "name": "支付"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    return body["token"], body["user"]["id"]


def checkout(client, token, plan="plus"):
    response = client.post("/api/subscribe", json={"plan": plan}, headers=auth(token))
    assert response.status_code == 200, response.text
    return response.json()


def confirm(client, token, checkout_id):
    response = client.post(f"/api/billing/checkout/{checkout_id}/confirm", headers=auth(token))
    assert response.status_code == 200, response.text
    return response.json()


def signature(payload: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


def test_mock_checkout_confirm_activates_plan(client):
    token, _ = register(client)
    session = checkout(client, token)
    assert session["mode"] == "checkout"
    assert session["provider"] == "mock"
    assert session["checkout_url"].startswith("/billing/checkout/")
    assert session["user"]["plan"] == "free"

    info = client.get(f"/api/billing/checkout/{session['checkout_id']}", headers=auth(token))
    assert info.status_code == 200
    assert info.json()["status"] == "pending"

    activated = confirm(client, token, session["checkout_id"])
    assert activated["user"]["plan"] == "plus"
    assert activated["subscription"]["status"] == "active"
    assert activated["subscription"]["active"] is True
    assert activated["duplicate"] is False

    again = confirm(client, token, session["checkout_id"])
    assert again["duplicate"] is True

    quota = client.get("/api/quota", headers=auth(token)).json()
    assert quota["unlimited"] is True


def test_webhook_requires_signature_and_is_idempotent(client, monkeypatch):
    monkeypatch.setenv("BILLING_WEBHOOK_SECRET", "test-secret")
    token, user_id = register(client)
    session = checkout(client, token)
    event = {
        "id": f"evt_{uuid.uuid4().hex}",
        "type": "checkout.completed",
        "data": {"checkout_id": session["checkout_id"]},
    }
    payload = json.dumps(event).encode()

    bad = client.post("/api/billing/webhook", content=payload, headers={"X-Billing-Signature": "bad"})
    assert bad.status_code == 401

    headers = {
        "X-Billing-Signature": signature(payload, "test-secret"),
        "X-Billing-Event-Id": event["id"],
    }
    first = client.post("/api/billing/webhook", content=payload, headers=headers)
    assert first.status_code == 200, first.text
    assert first.json()["duplicate"] is False

    second = client.post("/api/billing/webhook", content=payload, headers=headers)
    assert second.status_code == 200
    assert second.json()["duplicate"] is True

    with get_db() as conn:
        count = conn.execute(
            "SELECT COUNT(*) AS c FROM subscriptions WHERE user_id = ?", (user_id,)
        ).fetchone()["c"]
    assert count == 1
    assert client.get("/api/quota", headers=auth(token)).json()["unlimited"] is True


def test_cancel_keeps_benefits_until_period_end_and_can_resume(client):
    token, _ = register(client)
    session = checkout(client, token)
    confirm(client, token, session["checkout_id"])

    cancelled = client.post("/api/billing/cancel", headers=auth(token))
    assert cancelled.status_code == 200, cancelled.text
    body = cancelled.json()
    assert body["status"] == "cancelled"
    assert body["cancel_at_period_end"] is True
    assert body["active"] is True
    assert client.get("/api/quota", headers=auth(token)).json()["unlimited"] is True

    resumed = client.post("/api/billing/resume", headers=auth(token))
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["status"] == "active"
    assert resumed.json()["cancel_at_period_end"] is False


def test_free_plan_switch_is_immediate(client):
    token, _ = register(client)
    session = checkout(client, token)
    confirm(client, token, session["checkout_id"])

    response = client.post("/api/subscribe", json={"plan": "free"}, headers=auth(token))
    assert response.status_code == 200
    assert response.json()["mode"] == "immediate"
    assert response.json()["user"]["plan"] == "free"
    assert client.get("/api/quota", headers=auth(token)).json()["unlimited"] is False


def test_expired_subscription_downgrades_on_next_request(client):
    token, user_id = register(client)
    session = checkout(client, token)
    confirm(client, token, session["checkout_id"])
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    with get_db() as conn:
        conn.execute("UPDATE subscriptions SET expires_at = ? WHERE user_id = ?", (past, user_id))

    quota = client.get("/api/quota", headers=auth(token)).json()
    assert quota["plan"] == "free"
    assert quota["unlimited"] is False


def test_unknown_plan_and_unknown_checkout(client):
    token, _ = register(client)
    bad_plan = client.post("/api/subscribe", json={"plan": "vip"}, headers=auth(token))
    assert bad_plan.status_code == 400
    missing = client.get("/api/billing/checkout/cs_missing", headers=auth(token))
    assert missing.status_code == 404
