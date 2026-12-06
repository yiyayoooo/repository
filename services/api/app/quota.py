"""Server-side free-plan quotas for lessons and AI time."""

from __future__ import annotations

from datetime import datetime, timezone

FREE_DAILY_LESSONS = 1
FREE_DAILY_AI_SECONDS = 180
UNLIMITED_PLANS = {"plus", "pro"}
UPGRADE_URL = "/pricing"


class QuotaExceeded(Exception):
    def __init__(self, resource: str, limit: int, used: int, message: str):
        super().__init__(message)
        self.resource = resource
        self.limit = limit
        self.used = used
        self.message = message

    def payload(self) -> dict:
        detail = {
            "code": "quota",
            "resource": self.resource,
            "limit": self.limit,
            "used": self.used,
            "upgrade_url": UPGRADE_URL,
            "message": self.message,
        }
        return {**detail, "detail": detail}


def today_utc() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def is_unlimited(user: dict) -> bool:
    return user.get("role") == "admin" or user.get("plan") in UNLIMITED_PLANS


def _ensure_row(conn, user_id: int, day: str) -> None:
    conn.execute(
        "INSERT INTO daily_activity (user_id, day) VALUES (?, ?)"
        " ON CONFLICT(user_id, day) DO NOTHING",
        (user_id, day),
    )


def consume_lesson(conn, user: dict, day: str | None = None) -> int:
    """Atomically count one completed lesson, enforcing the free daily limit."""
    day = day or today_utc()
    _ensure_row(conn, user["id"], day)
    if is_unlimited(user):
        conn.execute(
            "UPDATE daily_activity SET lessons = lessons + 1 WHERE user_id = ? AND day = ?",
            (user["id"], day),
        )
        return FREE_DAILY_LESSONS

    updated = conn.execute(
        "UPDATE daily_activity SET lessons = lessons + 1"
        " WHERE user_id = ? AND day = ? AND lessons < ?",
        (user["id"], day, FREE_DAILY_LESSONS),
    )
    if updated.rowcount != 1:
        row = conn.execute(
            "SELECT lessons FROM daily_activity WHERE user_id = ? AND day = ?",
            (user["id"], day),
        ).fetchone()
        raise QuotaExceeded(
            "lesson",
            FREE_DAILY_LESSONS,
            int(row["lessons"] if row else FREE_DAILY_LESSONS),
            "免费版每天最多完成 1 节课，升级后不限课程。",
        )
    return FREE_DAILY_LESSONS


def _billable_seconds(duration_ms: int) -> int:
    value = max(0, int(duration_ms or 0))
    return (value + 999) // 1000


def consume_ai_seconds(conn, user: dict, duration_ms: int, day: str | None = None) -> int:
    """Atomically add AI usage seconds, enforcing the free daily limit."""
    day = day or today_utc()
    seconds = _billable_seconds(duration_ms)
    _ensure_row(conn, user["id"], day)
    if is_unlimited(user):
        if seconds:
            conn.execute(
                "UPDATE daily_activity SET ai_seconds = ai_seconds + ? WHERE user_id = ? AND day = ?",
                (seconds, user["id"], day),
            )
        return seconds
    if seconds <= 0:
        return 0

    updated = conn.execute(
        "UPDATE daily_activity SET ai_seconds = ai_seconds + ?"
        " WHERE user_id = ? AND day = ? AND ai_seconds + ? <= ?",
        (seconds, user["id"], day, seconds, FREE_DAILY_AI_SECONDS),
    )
    if updated.rowcount != 1:
        row = conn.execute(
            "SELECT ai_seconds FROM daily_activity WHERE user_id = ? AND day = ?",
            (user["id"], day),
        ).fetchone()
        raise QuotaExceeded(
            "ai_seconds",
            FREE_DAILY_AI_SECONDS,
            int(row["ai_seconds"] if row else FREE_DAILY_AI_SECONDS),
            "免费版每天 3 分钟 AI 时长已用完，升级后继续练习。",
        )
    return seconds


def status(conn, user: dict, day: str | None = None) -> dict:
    day = day or today_utc()
    row = conn.execute(
        "SELECT lessons, ai_seconds FROM daily_activity WHERE user_id = ? AND day = ?",
        (user["id"], day),
    ).fetchone()
    lessons_used = int(row["lessons"] if row else 0)
    ai_used = int(row["ai_seconds"] if row else 0)
    unlimited = is_unlimited(user)
    return {
        "day": day,
        "plan": user.get("plan", "free"),
        "role": user.get("role", "learner"),
        "unlimited": unlimited,
        "lessons_used": lessons_used,
        "lessons_limit": None if unlimited else FREE_DAILY_LESSONS,
        "lessons_remaining": None if unlimited else max(0, FREE_DAILY_LESSONS - lessons_used),
        "ai_seconds_used": ai_used,
        "ai_seconds_limit": None if unlimited else FREE_DAILY_AI_SECONDS,
        "ai_seconds_remaining": None if unlimited else max(0, FREE_DAILY_AI_SECONDS - ai_used),
        "upgrade_url": UPGRADE_URL,
    }
