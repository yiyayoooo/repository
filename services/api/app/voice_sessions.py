"""Voice session persistence and aggregate latency metrics."""

from __future__ import annotations

import math
import secrets
from datetime import datetime, timezone

MAX_ROOM_CHARS = 200
MAX_TRANSCRIPT_CHARS = 500
MAX_ERROR_CHARS = 300
MAX_TURNS = 10_000
MAX_LATENCY_MS = 24 * 60 * 60 * 1000


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clip(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text[:limit] if text else None


def _latency(value: int | None) -> int:
    try:
        return min(max(int(value or 0), 0), MAX_LATENCY_MS)
    except (TypeError, ValueError):
        return 0


def _iso(value: datetime | str | None, fallback: str | None = None) -> str | None:
    if value is None:
        return fallback
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def create_session(
    conn,
    user_id: int,
    *,
    room: str,
    started_at: datetime | str | None = None,
    ended_at: datetime | str | None = None,
    turns: int = 0,
    asr_ms: int = 0,
    llm_ms: int = 0,
    tts_ms: int = 0,
    total_ms: int = 0,
    error: str | None = None,
    transcript: str | None = None,
) -> dict:
    session_id = f"vs_{secrets.token_hex(12)}"
    row = {
        "id": session_id,
        "user_id": user_id,
        "room": _clip(room, MAX_ROOM_CHARS) or "unknown",
        "started_at": _iso(started_at, _now_iso()),
        "ended_at": _iso(ended_at),
        "turns": min(max(int(turns or 0), 0), MAX_TURNS),
        "asr_ms": _latency(asr_ms),
        "llm_ms": _latency(llm_ms),
        "tts_ms": _latency(tts_ms),
        "total_ms": _latency(total_ms),
        "error": _clip(error, MAX_ERROR_CHARS),
        "transcript": _clip(transcript, MAX_TRANSCRIPT_CHARS),
    }
    conn.execute(
        "INSERT INTO voice_sessions"
        " (id, user_id, room, started_at, ended_at, turns, asr_ms, llm_ms, tts_ms, total_ms, error, transcript)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            row["id"],
            row["user_id"],
            row["room"],
            row["started_at"],
            row["ended_at"],
            row["turns"],
            row["asr_ms"],
            row["llm_ms"],
            row["tts_ms"],
            row["total_ms"],
            row["error"],
            row["transcript"],
        ),
    )
    return row


def list_sessions(conn, user_id: int, limit: int = 20) -> list[dict]:
    limit = min(max(int(limit), 1), 100)
    rows = conn.execute(
        "SELECT id, room, started_at, ended_at, turns, asr_ms, llm_ms, tts_ms, total_ms, error, transcript"
        " FROM voice_sessions WHERE user_id = ?"
        " ORDER BY started_at DESC, id DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    return [dict(row) for row in rows]


def _p95(values: list[int]) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    index = max(0, math.ceil(len(ordered) * 0.95) - 1)
    return ordered[index]


def aggregate(conn) -> dict:
    rows = conn.execute(
        "SELECT asr_ms, llm_ms, tts_ms, total_ms FROM voice_sessions"
    ).fetchall()
    return aggregate_rows([dict(row) for row in rows])


def aggregate_rows(rows: list[dict]) -> dict:
    fields = ("asr_ms", "llm_ms", "tts_ms", "total_ms")
    values = {field: [int(row.get(field) or 0) for row in rows] for field in fields}
    count = len(rows)
    avg = {field: round(sum(values[field]) / count) if count else 0 for field in fields}
    p95 = {field: _p95(values[field]) for field in fields}
    return {"sessions": count, "avg_ms": avg, "p95_ms": p95}
