"""Admin funnel and retention aggregates."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

FUNNEL_STEPS = [
    ("registered", "注册"),
    ("placement", "完成定级"),
    ("first_lesson", "完成首课"),
    ("first_tutor", "首次陪练/语音"),
    ("paid", "付费"),
]


def _today(now: datetime | None = None) -> date:
    return (now or datetime.now(timezone.utc)).date()


def _window(days: int, now: datetime | None = None) -> tuple[date, date]:
    end = _today(now)
    start = end - timedelta(days=max(1, min(int(days), 365)) - 1)
    return start, end


def _registered(conn, start: date, end: date) -> list[dict]:
    tomorrow = (end + timedelta(days=1)).isoformat()
    rows = conn.execute(
        "SELECT id, created_at, cefr, plan, placement_completed_at FROM users"
        " WHERE is_guest = 0 AND created_at >= ? AND created_at < ? ORDER BY id",
        (start.isoformat(), tomorrow),
    ).fetchall()
    return [dict(row) for row in rows]


def _distinct_users(conn, table: str, user_ids: list[int]) -> set[int]:
    if not user_ids:
        return set()
    marks = ",".join("?" for _ in user_ids)
    rows = conn.execute(
        f"SELECT DISTINCT user_id FROM {table} WHERE user_id IN ({marks})", user_ids
    ).fetchall()
    return {int(row["user_id"]) for row in rows}


def _tutor_users(conn, user_ids: list[int]) -> set[int]:
    if not user_ids:
        return set()
    marks = ",".join("?" for _ in user_ids)
    rows = conn.execute(
        f"SELECT DISTINCT user_id FROM daily_activity WHERE user_id IN ({marks}) AND tutor_turns > 0",
        user_ids,
    ).fetchall()
    return {int(row["user_id"]) for row in rows}


def _rate(part: int, total: int) -> float:
    return round(part / total, 4) if total else 0.0


def funnel(conn, days: int = 30, now: datetime | None = None) -> dict:
    start, end = _window(days, now)
    users = _registered(conn, start, end)
    ids = [int(row["id"]) for row in users]
    registered = len(users)

    placed = {
        int(row["id"])
        for row in users
        if row.get("placement_completed_at") or str(row.get("cefr") or "B1") != "B1"
    }
    lessons = _distinct_users(conn, "attempts", ids)
    tutors = _tutor_users(conn, ids) | _distinct_users(conn, "voice_sessions", ids)
    paid = {int(row["id"]) for row in users if str(row.get("plan") or "free") in {"plus", "pro"}}

    counts = {
        "registered": registered,
        "placement": len(placed),
        "first_lesson": len(lessons),
        "first_tutor": len(tutors),
        "paid": len(paid),
    }

    steps = []
    previous = registered
    for key, label in FUNNEL_STEPS:
        count = counts[key]
        steps.append(
            {
                "key": key,
                "name": key,
                "label": label,
                "count": count,
                "rate": _rate(count, registered),
                "overall": _rate(count, registered),
                "conversion": _rate(count, previous),
            }
        )
        previous = count

    return {
        "days": max(1, min(int(days), 365)),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "steps": steps,
        "counts": counts,
        **counts,
    }


def _cohort_date(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _active_pairs(conn, start: date, end: date, user_ids: list[int]) -> set[tuple[int, str]]:
    if not user_ids:
        return set()
    marks = ",".join("?" for _ in user_ids)
    rows = conn.execute(
        f"SELECT user_id, day FROM daily_activity WHERE user_id IN ({marks})"
        " AND day >= ? AND day <= ? AND (lessons > 0 OR answers > 0 OR tutor_turns > 0"
        " OR xp > 0 OR ai_seconds > 0)",
        [*user_ids, start.isoformat(), end.isoformat()],
    ).fetchall()
    return {(int(row["user_id"]), str(row["day"])) for row in rows}


def retention(conn, days: int = 56, now: datetime | None = None) -> dict:
    start, end = _window(days, now)
    users = _registered(conn, start, end)
    cohorts: dict[date, list[int]] = {}
    for row in users:
        day = _cohort_date(row.get("created_at"))
        if day and start <= day <= end:
            cohorts.setdefault(day, []).append(int(row["id"]))

    active = _active_pairs(conn, start, end, [int(row["id"]) for row in users])
    rows = []
    for day in sorted(cohorts):
        members = cohorts[day]
        d1_day = (day + timedelta(days=1)).isoformat()
        d7_day = (day + timedelta(days=7)).isoformat()
        d1 = sum(1 for user_id in members if (user_id, d1_day) in active)
        d7 = sum(1 for user_id in members if (user_id, d7_day) in active)
        rows.append(
            {
                "date": day.isoformat(),
                "cohort": day.isoformat(),
                "size": len(members),
                "users": len(members),
                "d1": d1,
                "d1_users": d1,
                "d1_rate": _rate(d1, len(members)),
                "d7": d7,
                "d7_users": d7,
                "d7_rate": _rate(d7, len(members)),
            }
        )

    total = sum(row["size"] for row in rows)
    d1_total = sum(row["d1"] for row in rows)
    d7_total = sum(row["d7"] for row in rows)
    return {
        "days": max(1, min(int(days), 365)),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "cohorts": rows,
        "summary": {
            "cohorts": len(rows),
            "users": total,
            "d1": d1_total,
            "d1_rate": _rate(d1_total, total),
            "d7": d7_total,
            "d7_rate": _rate(d7_total, total),
        },
    }
