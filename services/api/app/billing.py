"""Billing provider abstraction and mock checkout/subscription flow."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol

PLANS = {"free", "plus", "pro"}
PAID_PLANS = {"plus", "pro"}
PERIOD_DAYS = 30
CHECKOUT_TTL_MINUTES = 30
DEFAULT_PROVIDER = "mock"


class BillingError(Exception):
    def __init__(self, status_code: int, message: str, code: str = "billing"):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.code = code

    def payload(self) -> dict:
        return {"code": self.code, "message": self.message}


@dataclass(frozen=True)
class Checkout:
    id: str
    url: str
    plan: str
    provider: str


class Provider(Protocol):
    name: str

    def create_checkout(self, checkout_id: str, plan: str) -> Checkout:
        ...


class MockProvider:
    """Local checkout provider; no external charge is ever created."""

    name = DEFAULT_PROVIDER

    def create_checkout(self, checkout_id: str, plan: str) -> Checkout:
        return Checkout(
            id=checkout_id,
            url=f"/billing/checkout/{checkout_id}",
            plan=plan,
            provider=self.name,
        )


def provider_name() -> str:
    return os.environ.get("BILLING_PROVIDER", DEFAULT_PROVIDER).strip().lower() or DEFAULT_PROVIDER


def get_provider() -> Provider:
    name = provider_name()
    if name == DEFAULT_PROVIDER:
        return MockProvider()
    raise BillingError(501, f"billing provider {name!r} is not configured", "provider")


def webhook_secret() -> str:
    return os.environ.get("BILLING_WEBHOOK_SECRET", "")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.isoformat()


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def create_checkout(conn, user: dict, plan: str) -> dict:
    if plan not in PLANS:
        raise BillingError(400, "unknown plan", "plan")
    if plan == "free":
        downgrade_to_free(conn, user["id"])
        return {"mode": "immediate", "plan": "free", "checkout_id": None, "checkout_url": None, "provider": None}

    provider = get_provider()
    checkout_id = f"cs_{secrets.token_urlsafe(24)}"
    now = _now()
    checkout = provider.create_checkout(checkout_id, plan)
    conn.execute(
        "INSERT INTO billing_checkouts"
        " (id, user_id, plan, provider, status, created_at, expires_at)"
        " VALUES (?, ?, ?, ?, 'pending', ?, ?)",
        (
            checkout.id,
            user["id"],
            plan,
            checkout.provider,
            _iso(now),
            _iso(now + timedelta(minutes=CHECKOUT_TTL_MINUTES)),
        ),
    )
    return {
        "mode": "checkout",
        "plan": plan,
        "checkout_id": checkout.id,
        "checkout_url": checkout.url,
        "provider": checkout.provider,
        "expires_at": _iso(now + timedelta(minutes=CHECKOUT_TTL_MINUTES)),
    }


def checkout_info(conn, user_id: int, checkout_id: str) -> dict:
    row = conn.execute("SELECT * FROM billing_checkouts WHERE id = ?", (checkout_id,)).fetchone()
    if not row:
        raise BillingError(404, "checkout not found", "checkout")
    if int(row["user_id"]) != int(user_id):
        raise BillingError(403, "checkout belongs to another user", "checkout")
    return {
        "id": row["id"],
        "plan": row["plan"],
        "provider": row["provider"],
        "status": row["status"],
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "confirmed_at": row["confirmed_at"],
        "checkout_url": f"/billing/checkout/{row['id']}",
    }


def confirm_checkout(conn, user_id: int, checkout_id: str) -> dict:
    checkout = checkout_info(conn, user_id, checkout_id)
    if checkout["status"] == "paid":
        return {"checkout": checkout, "subscription": subscription_for(conn, user_id), "duplicate": True}
    if checkout["status"] != "pending":
        raise BillingError(409, "checkout is no longer payable", "checkout")
    expires = _parse_iso(checkout["expires_at"])
    if expires is None or expires <= _now():
        conn.execute("UPDATE billing_checkouts SET status = 'expired' WHERE id = ?", (checkout_id,))
        raise BillingError(410, "checkout expired", "checkout")

    now = _now()
    conn.execute(
        "UPDATE users SET plan = ? WHERE id = ?",
        (checkout["plan"], user_id),
    )
    conn.execute(
        "INSERT INTO subscriptions"
        " (user_id, plan, status, started_at, expires_at, provider, provider_subscription_id,"
        "  cancel_at_period_end, created_at)"
        " VALUES (?, ?, 'active', ?, ?, ?, ?, 0, ?)",
        (
            user_id,
            checkout["plan"],
            _iso(now),
            _iso(now + timedelta(days=PERIOD_DAYS)),
            checkout["provider"],
            checkout_id,
            _iso(now),
        ),
    )
    conn.execute(
        "UPDATE billing_checkouts SET status = 'paid', confirmed_at = ? WHERE id = ?",
        (_iso(now), checkout_id),
    )
    return {
        "checkout": checkout_info(conn, user_id, checkout_id),
        "subscription": subscription_for(conn, user_id),
        "duplicate": False,
    }


def subscription_for(conn, user_id: int) -> dict:
    row = conn.execute(
        "SELECT * FROM subscriptions WHERE user_id = ? ORDER BY started_at DESC, id DESC LIMIT 1",
        (user_id,),
    ).fetchone()
    if not row:
        return {
            "plan": "free",
            "status": "none",
            "started_at": None,
            "expires_at": None,
            "cancel_at_period_end": False,
            "provider": None,
            "active": False,
            "days_left": 0,
        }
    expires = _parse_iso(row["expires_at"])
    now = _now()
    active = bool(expires and expires > now and row["status"] in {"active", "cancelled"})
    days_left = max(0, (expires - now).days) if expires and expires > now else 0
    return {
        "plan": row["plan"],
        "status": row["status"],
        "started_at": row["started_at"],
        "expires_at": row["expires_at"],
        "cancel_at_period_end": bool(row.get("cancel_at_period_end")),
        "provider": row.get("provider"),
        "active": active,
        "days_left": days_left,
    }


def cancel(conn, user_id: int) -> dict:
    row = conn.execute(
        "SELECT * FROM subscriptions WHERE user_id = ? ORDER BY started_at DESC, id DESC LIMIT 1",
        (user_id,),
    ).fetchone()
    if not row:
        raise BillingError(404, "no subscription to cancel", "subscription")
    expires = _parse_iso(row["expires_at"])
    if expires is None or expires <= _now() or row["status"] == "expired":
        raise BillingError(409, "subscription already expired", "subscription")
    if row["status"] == "cancelled":
        return subscription_for(conn, user_id)
    conn.execute(
        "UPDATE subscriptions SET status = 'cancelled', cancel_at_period_end = 1, cancelled_at = ? WHERE id = ?",
        (_iso(_now()), row["id"]),
    )
    return subscription_for(conn, user_id)


def resume(conn, user_id: int) -> dict:
    row = conn.execute(
        "SELECT * FROM subscriptions WHERE user_id = ? ORDER BY started_at DESC, id DESC LIMIT 1",
        (user_id,),
    ).fetchone()
    if not row or row["status"] != "cancelled":
        raise BillingError(409, "subscription is not cancelled", "subscription")
    expires = _parse_iso(row["expires_at"])
    if expires is None or expires <= _now():
        raise BillingError(409, "subscription already expired", "subscription")
    conn.execute(
        "UPDATE subscriptions SET status = 'active', cancel_at_period_end = 0, cancelled_at = NULL WHERE id = ?",
        (row["id"],),
    )
    conn.execute("UPDATE users SET plan = ? WHERE id = ?", (row["plan"], user_id))
    return subscription_for(conn, user_id)


def downgrade_to_free(conn, user_id: int) -> dict:
    now = _iso(_now())
    conn.execute("UPDATE users SET plan = 'free' WHERE id = ?", (user_id,))
    conn.execute(
        "UPDATE subscriptions SET status = 'cancelled', cancel_at_period_end = 0,"
        " cancelled_at = ?, expires_at = ? WHERE user_id = ? AND status IN ('active', 'cancelled')",
        (now, now, user_id),
    )
    return subscription_for(conn, user_id)


def reconcile_user(conn, user: dict) -> dict:
    if user.get("role") == "admin":
        return user
    row = conn.execute(
        "SELECT * FROM subscriptions WHERE user_id = ? ORDER BY started_at DESC, id DESC LIMIT 1",
        (user["id"],),
    ).fetchone()
    if not row:
        return user
    expires = _parse_iso(row["expires_at"])
    if expires and expires <= _now() and row["status"] in {"active", "cancelled"}:
        conn.execute("UPDATE subscriptions SET status = 'expired' WHERE id = ?", (row["id"],))
        if user.get("plan") != "free":
            conn.execute("UPDATE users SET plan = 'free' WHERE id = ?", (user["id"],))
            user = {**user, "plan": "free"}
    return user


def _signature_value(signature: str) -> str:
    for part in signature.split(","):
        part = part.strip()
        if part.startswith("v1="):
            return part[3:]
    return signature.split("=", 1)[1] if "=" in signature else signature


def verify_webhook(payload: bytes, signature: str | None) -> None:
    secret = webhook_secret()
    if not secret:
        raise BillingError(503, "billing webhook secret is not configured", "webhook")
    if not signature:
        raise BillingError(401, "missing billing signature", "webhook")
    provided = _signature_value(signature)
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(provided.strip(), expected):
        raise BillingError(401, "invalid billing signature", "webhook")


def handle_webhook(conn, payload: bytes, signature: str | None, event_id: str | None = None) -> dict:
    verify_webhook(payload, signature)
    try:
        event = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BillingError(400, "invalid webhook payload", "webhook") from exc
    if not isinstance(event, dict):
        raise BillingError(400, "invalid webhook payload", "webhook")

    resolved_id = event_id or str(event.get("id") or hashlib.sha256(payload).hexdigest())
    event_type = str(event.get("type") or "")
    inserted = conn.execute(
        "INSERT INTO billing_events (id, event_type, processed_at) VALUES (?, ?, ?)"
        " ON CONFLICT(id) DO NOTHING",
        (resolved_id, event_type, _iso(_now())),
    )
    if inserted.rowcount != 1:
        return {"ok": True, "duplicate": True, "event_id": resolved_id, "type": event_type}

    data = event.get("data") if isinstance(event.get("data"), dict) else {}

    def event_user_id() -> int | None:
        raw = data.get("user_id") or event.get("user_id")
        if raw:
            return int(raw)
        subscription_id = data.get("subscription_id") or event.get("subscription_id")
        if subscription_id:
            row = conn.execute("SELECT user_id FROM subscriptions WHERE id = ?", (subscription_id,)).fetchone()
            if row:
                return int(row["user_id"])
        return None

    if event_type == "checkout.completed":
        checkout_id = str(data.get("checkout_id") or event.get("checkout_id") or "")
        if not checkout_id:
            raise BillingError(400, "checkout_id is required", "webhook")
        row = conn.execute("SELECT user_id FROM billing_checkouts WHERE id = ?", (checkout_id,)).fetchone()
        if not row:
            raise BillingError(404, "checkout not found", "webhook")
        confirm_checkout(conn, int(row["user_id"]), checkout_id)
    elif event_type == "subscription.cancelled":
        user_id = event_user_id()
        if user_id:
            cancel(conn, user_id)
    elif event_type == "subscription.resumed":
        user_id = event_user_id()
        if user_id:
            resume(conn, user_id)
    elif event_type == "subscription.updated":
        user_id = event_user_id()
        plan = str(data.get("plan") or event.get("plan") or "")
        if user_id and plan in PAID_PLANS:
            conn.execute("UPDATE users SET plan = ? WHERE id = ?", (plan, user_id))
    return {"ok": True, "duplicate": False, "event_id": resolved_id, "type": event_type}
