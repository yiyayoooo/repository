from datetime import datetime, timedelta, timezone

DEFAULT_EASE = 2.5
MIN_EASE = 1.3
RATINGS = ("again", "hard", "good", "easy")


def _round_days(value: float) -> int:
    return max(1, int(value + 0.5))


def format_answer(activity: dict, answer) -> str:
    kind = activity.get("type")
    if kind == "choice":
        options = activity.get("options") or []
        try:
            index = int(answer)
        except (TypeError, ValueError):
            return str(answer)
        if 0 <= index < len(options):
            return str(options[index])
        return str(answer)
    if kind == "order":
        if isinstance(answer, list):
            return " → ".join(str(item) for item in answer)
        return str(answer)
    return str(answer)


def enqueue(
    conn,
    user_id: int,
    lesson_id: str,
    activity_index: int,
    activity: dict,
    answer,
    expected: str,
    now: datetime | None = None,
) -> dict:
    moment = now or datetime.now(timezone.utc)
    due = (moment + timedelta(days=1)).isoformat()
    conn.execute(
        "INSERT INTO review_items"
        " (user_id, lesson_id, activity_index, activity_type, prompt, user_answer, correct_answer,"
        " interval_days, ease, due_at, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)"
        " ON CONFLICT(user_id, lesson_id, activity_index) DO UPDATE SET"
        " activity_type = excluded.activity_type,"
        " prompt = excluded.prompt,"
        " user_answer = excluded.user_answer,"
        " correct_answer = excluded.correct_answer,"
        " interval_days = 1,"
        " due_at = excluded.due_at,"
        " updated_at = excluded.updated_at",
        (
            user_id,
            lesson_id,
            activity_index,
            activity.get("type", ""),
            activity.get("prompt", ""),
            format_answer(activity, answer),
            expected,
            DEFAULT_EASE,
            due,
            moment.isoformat(),
            moment.isoformat(),
        ),
    )
    return conn.execute(
        "SELECT * FROM review_items WHERE user_id = ? AND lesson_id = ? AND activity_index = ?",
        (user_id, lesson_id, activity_index),
    ).fetchone()


def schedule(item: dict, rating: str, now: datetime | None = None) -> dict:
    if rating not in RATINGS:
        raise ValueError(f"unknown rating: {rating}")
    moment = now or datetime.now(timezone.utc)
    interval = max(1, int(item["interval_days"]))
    ease = float(item["ease"])

    if rating == "again":
        interval = 1
        ease = max(MIN_EASE, ease - 0.2)
    elif rating == "hard":
        interval = _round_days(interval * 1.2)
        ease = max(MIN_EASE, ease - 0.15)
    elif rating == "good":
        interval = _round_days(interval * ease)
    else:
        interval = _round_days(interval * ease * 1.3)
        ease = ease + 0.15

    return {
        "interval_days": interval,
        "ease": round(ease, 2),
        "due_at": (moment + timedelta(days=interval)).isoformat(),
    }


def rate(conn, user_id: int, item_id: int, rating: str, now: datetime | None = None) -> dict | None:
    item = conn.execute(
        "SELECT * FROM review_items WHERE id = ? AND user_id = ?", (item_id, user_id)
    ).fetchone()
    if not item:
        return None
    moment = now or datetime.now(timezone.utc)
    next_state = schedule(item, rating, moment)
    conn.execute(
        "UPDATE review_items SET interval_days = ?, ease = ?, due_at = ?, updated_at = ?"
        " WHERE id = ? AND user_id = ?",
        (
            next_state["interval_days"],
            next_state["ease"],
            next_state["due_at"],
            moment.isoformat(),
            item_id,
            user_id,
        ),
    )
    return conn.execute(
        "SELECT * FROM review_items WHERE id = ? AND user_id = ?", (item_id, user_id)
    ).fetchone()


def queue(conn, user_id: int, limit: int = 20, now: datetime | None = None) -> list[dict]:
    moment = now or datetime.now(timezone.utc)
    return conn.execute(
        "SELECT r.*, l.title AS lesson_title FROM review_items r"
        " LEFT JOIN lessons l ON l.id = r.lesson_id"
        " WHERE r.user_id = ? AND r.due_at <= ?"
        " ORDER BY r.due_at ASC, r.id ASC LIMIT ?",
        (user_id, moment.isoformat(), limit),
    ).fetchall()
