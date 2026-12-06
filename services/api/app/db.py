import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

DB_PATH = Path(os.environ.get("YIYAYO_DB", Path(__file__).resolve().parents[1] / "data" / "yiyayo.db"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  region TEXT NOT NULL DEFAULT 'CN',
  cefr TEXT NOT NULL DEFAULT 'B1',
  goal TEXT NOT NULL DEFAULT 'kaoyan',
  plan TEXT NOT NULL DEFAULT 'free',
  xp INTEGER NOT NULL DEFAULT 0,
  streak INTEGER NOT NULL DEFAULT 0,
  last_study TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tokens (
  token TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lessons (
  id TEXT PRIMARY KEY,
  track TEXT NOT NULL,
  title TEXT NOT NULL,
  subtitle TEXT NOT NULL,
  cefr TEXT NOT NULL,
  minutes INTEGER NOT NULL,
  sort INTEGER NOT NULL,
  objectives TEXT NOT NULL,
  activities TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  lesson_id TEXT NOT NULL,
  score INTEGER NOT NULL,
  xp INTEGER NOT NULL,
  completed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tutor_sessions (
  id TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  persona TEXT NOT NULL,
  stage INTEGER NOT NULL DEFAULT 0,
  history TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS subscriptions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  plan TEXT NOT NULL,
  status TEXT NOT NULL,
  started_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
"""


def init_db() -> None:
    with get_db() as conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) AS c FROM lessons").fetchone()["c"] == 0:
            from .seed_data import LESSONS

            for lesson in LESSONS:
                conn.execute(
                    "INSERT INTO lessons (id, track, title, subtitle, cefr, minutes, sort, objectives, activities)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        lesson["id"],
                        lesson["track"],
                        lesson["title"],
                        lesson["subtitle"],
                        lesson["cefr"],
                        lesson["minutes"],
                        lesson["sort"],
                        json.dumps(lesson["objectives"], ensure_ascii=False),
                        json.dumps(lesson["activities"], ensure_ascii=False),
                    ),
                )


def today() -> date:
    return datetime.utcnow().date()


def touch_streak(conn: sqlite3.Connection, user_id: int) -> int:
    row = conn.execute("SELECT streak, last_study FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        return 0
    streak = row["streak"]
    last = row["last_study"]
    today_str = today().isoformat()
    if last == today_str:
        return streak
    yesterday = (today() - timedelta(days=1)).isoformat()
    streak = streak + 1 if last == yesterday else 1
    conn.execute("UPDATE users SET streak = ?, last_study = ? WHERE id = ?", (streak, today_str, user_id))
    return streak
