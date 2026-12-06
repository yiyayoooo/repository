"""Weekly learning report with previous-period comparison."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

PERIOD_DAYS = 7
TRACK_NAMES = {
    "kaoyan": "考研英语二",
    "workplace": "职场英语",
    "travel": "旅游英语",
    "daily": "日常口语",
}


def _windows(now: datetime | None = None) -> tuple[date, date, date, date]:
    end = (now or datetime.now(timezone.utc)).date()
    this_start = end - timedelta(days=PERIOD_DAYS - 1)
    last_end = this_start - timedelta(days=1)
    last_start = last_end - timedelta(days=PERIOD_DAYS - 1)
    return this_start, end, last_start, last_end


def _activity_rows(conn, user_id: int, start: date, end: date) -> list[dict]:
    rows = conn.execute(
        "SELECT day, lessons, answers, tutor_turns, xp FROM daily_activity"
        " WHERE user_id = ? AND day >= ? AND day <= ? ORDER BY day",
        (user_id, start.isoformat(), end.isoformat()),
    ).fetchall()
    return [dict(row) for row in rows]


def _attempt_rows(conn, user_id: int, start: date, end: date) -> list[dict]:
    end_exclusive = (end + timedelta(days=1)).isoformat()
    rows = conn.execute(
        "SELECT a.lesson_id, a.score, a.completed_at, l.track"
        " FROM attempts a JOIN lessons l ON l.id = a.lesson_id"
        " WHERE a.user_id = ? AND a.completed_at >= ? AND a.completed_at < ?",
        (user_id, start.isoformat(), end_exclusive),
    ).fetchall()
    return [dict(row) for row in rows]


def _longest_streak(days: set[str], start: date, end: date) -> int:
    longest = 0
    current = 0
    day = start
    while day <= end:
        if day.isoformat() in days:
            current += 1
            longest = max(longest, current)
        else:
            current = 0
        day += timedelta(days=1)
    return longest


def _weakest_track(attempts: list[dict]) -> tuple[str | None, str | None, int | None, int]:
    grouped: dict[str, list[float]] = {}
    for item in attempts:
        track = item.get("track")
        score = item.get("score")
        if not track or score is None:
            continue
        grouped.setdefault(str(track), []).append(float(score))
    if not grouped:
        return None, None, None, 0
    track = min(grouped, key=lambda key: (sum(grouped[key]) / len(grouped[key]), key))
    values = grouped[track]
    return track, TRACK_NAMES.get(track, track), round(sum(values) / len(values)), len(values)


def _summary(rows: list[dict], attempts: list[dict], start: date, end: date) -> dict:
    active_days = {
        str(row["day"])
        for row in rows
        if int(row.get("lessons") or 0) > 0
        or int(row.get("answers") or 0) > 0
        or int(row.get("tutor_turns") or 0) > 0
        or int(row.get("xp") or 0) > 0
    }
    track, track_name, track_avg, track_attempts = _weakest_track(attempts)
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "lessons": sum(int(row.get("lessons") or 0) for row in rows),
        "answers": sum(int(row.get("answers") or 0) for row in rows),
        "tutor_turns": sum(int(row.get("tutor_turns") or 0) for row in rows),
        "xp": sum(int(row.get("xp") or 0) for row in rows),
        "study_days": len(active_days),
        "streak": _longest_streak(active_days, start, end),
        "weakest_track": track,
        "weakest_track_name": track_name,
        "weakest_track_avg": track_avg,
        "weakest_track_attempts": track_attempts,
    }


def build_report(conn, user_id: int, *, streak: int = 0, now: datetime | None = None) -> dict:
    this_start, this_end, last_start, last_end = _windows(now)
    this_week = _summary(
        _activity_rows(conn, user_id, this_start, this_end),
        _attempt_rows(conn, user_id, this_start, this_end),
        this_start,
        this_end,
    )
    last_week = _summary(
        _activity_rows(conn, user_id, last_start, last_end),
        _attempt_rows(conn, user_id, last_start, last_end),
        last_start,
        last_end,
    )
    metrics = ("lessons", "answers", "tutor_turns", "xp", "study_days")
    delta = {key: this_week[key] - last_week[key] for key in metrics}
    has_data = any(this_week[key] or last_week[key] for key in metrics)
    if has_data:
        message = (
            f"最近 7 天学习 {this_week['study_days']} 天，完成 {this_week['lessons']} 节课，"
            f"获得 {this_week['xp']} XP。"
        )
    else:
        message = "最近 7 天还没有学习记录，先完成一节课吧。"
    return {
        "generated_at": (now or datetime.now(timezone.utc)).isoformat(),
        "period_days": PERIOD_DAYS,
        "range": {
            "this_week": {"start": this_week["start"], "end": this_week["end"]},
            "last_week": {"start": last_week["start"], "end": last_week["end"]},
        },
        "this_week": this_week,
        "last_week": last_week,
        "delta": delta,
        "has_data": has_data,
        "streak": streak,
        "current_streak": streak,
        "weakest_track": this_week["weakest_track"],
        "message": message,
    }
