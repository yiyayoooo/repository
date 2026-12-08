import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone

from .database import add_column, connect, dialect_of, database_url

BONUS_XP = 10


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _schema(dialect: str) -> list[str]:
    pk = "SERIAL PRIMARY KEY" if dialect == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    return [
        f"""CREATE TABLE IF NOT EXISTS users (
          id {pk},
          name TEXT NOT NULL,
          email TEXT,
          password_hash TEXT,
          is_guest INTEGER NOT NULL DEFAULT 1,
          region TEXT NOT NULL DEFAULT 'CN',
          cefr TEXT NOT NULL DEFAULT 'B1',
          goal TEXT NOT NULL DEFAULT 'kaoyan',
          plan TEXT NOT NULL DEFAULT 'free',
          role TEXT NOT NULL DEFAULT 'learner',
          email_verified INTEGER NOT NULL DEFAULT 0,
          xp INTEGER NOT NULL DEFAULT 0,
          streak INTEGER NOT NULL DEFAULT 0,
          last_study TEXT,
          freeze_cards INTEGER NOT NULL DEFAULT 1,
          freeze_week TEXT,
          password_changed_at TEXT,
          placement_completed_at TEXT,
          created_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS tokens (
          token TEXT PRIMARY KEY,
          user_id INTEGER NOT NULL,
          created_at TEXT NOT NULL,
          expires_at TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS auth_tokens (
          token TEXT PRIMARY KEY,
          user_id INTEGER NOT NULL,
          kind TEXT NOT NULL,
          expires_at TEXT NOT NULL,
          used_at TEXT,
          created_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS lessons (
          id TEXT PRIMARY KEY,
          track TEXT NOT NULL,
          title TEXT NOT NULL,
          subtitle TEXT NOT NULL,
          cefr TEXT NOT NULL,
          minutes INTEGER NOT NULL,
          sort INTEGER NOT NULL,
          status TEXT NOT NULL DEFAULT 'published',
          objectives TEXT NOT NULL,
          activities TEXT NOT NULL,
          updated_at TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS attempts (
          id {pk},
          user_id INTEGER NOT NULL,
          lesson_id TEXT NOT NULL,
          score INTEGER NOT NULL,
          xp INTEGER NOT NULL,
          completed_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS tutor_sessions (
          id TEXT PRIMARY KEY,
          user_id INTEGER NOT NULL,
          persona TEXT NOT NULL,
          stage INTEGER NOT NULL DEFAULT 0,
          history TEXT NOT NULL,
          created_at TEXT NOT NULL
        )""",
        f"""CREATE TABLE IF NOT EXISTS subscriptions (
          id {pk},
          user_id INTEGER NOT NULL,
          plan TEXT NOT NULL,
          status TEXT NOT NULL,
          started_at TEXT NOT NULL,
          expires_at TEXT NOT NULL,
          provider TEXT NOT NULL DEFAULT 'mock',
          provider_subscription_id TEXT,
          cancel_at_period_end INTEGER NOT NULL DEFAULT 0,
          cancelled_at TEXT,
          created_at TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS billing_checkouts (
          id TEXT PRIMARY KEY,
          user_id INTEGER NOT NULL,
          plan TEXT NOT NULL,
          provider TEXT NOT NULL,
          status TEXT NOT NULL,
          created_at TEXT NOT NULL,
          expires_at TEXT NOT NULL,
          confirmed_at TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS billing_events (
          id TEXT PRIMARY KEY,
          event_type TEXT NOT NULL,
          processed_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS daily_activity (
          user_id INTEGER NOT NULL,
          day TEXT NOT NULL,
          lessons INTEGER NOT NULL DEFAULT 0,
          answers INTEGER NOT NULL DEFAULT 0,
          tutor_turns INTEGER NOT NULL DEFAULT 0,
          xp INTEGER NOT NULL DEFAULT 0,
          ai_seconds INTEGER NOT NULL DEFAULT 0,
          bonus_lessons INTEGER NOT NULL DEFAULT 0,
          bonus_answers INTEGER NOT NULL DEFAULT 0,
          bonus_tutor INTEGER NOT NULL DEFAULT 0,
          PRIMARY KEY (user_id, day)
        )""",
        """CREATE TABLE IF NOT EXISTS exams (
          id TEXT PRIMARY KEY,
          user_id INTEGER NOT NULL,
          track TEXT NOT NULL,
          questions TEXT NOT NULL,
          answers TEXT,
          correct INTEGER,
          total INTEGER NOT NULL,
          score INTEGER,
          created_at TEXT NOT NULL,
          submitted_at TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS review_items (
          id {pk},
          user_id INTEGER NOT NULL,
          lesson_id TEXT NOT NULL,
          activity_index INTEGER NOT NULL,
          activity_type TEXT NOT NULL,
          prompt TEXT NOT NULL,
          user_answer TEXT NOT NULL,
          correct_answer TEXT NOT NULL,
          interval_days INTEGER NOT NULL DEFAULT 1,
          ease REAL NOT NULL DEFAULT 2.5,
          due_at TEXT NOT NULL,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          UNIQUE (user_id, lesson_id, activity_index)
        )""",
        """CREATE TABLE IF NOT EXISTS voice_sessions (
          id TEXT PRIMARY KEY,
          user_id INTEGER NOT NULL,
          room TEXT NOT NULL,
          started_at TEXT NOT NULL,
          ended_at TEXT,
          turns INTEGER NOT NULL DEFAULT 0,
          asr_ms INTEGER NOT NULL DEFAULT 0,
          llm_ms INTEGER NOT NULL DEFAULT 0,
          tts_ms INTEGER NOT NULL DEFAULT 0,
          total_ms INTEGER NOT NULL DEFAULT 0,
          error TEXT,
          transcript TEXT
        )""",
    ]


MIGRATIONS = [
    ("users", "email", "TEXT"),
    ("users", "password_hash", "TEXT"),
    ("users", "is_guest", "INTEGER NOT NULL DEFAULT 1"),
    ("users", "freeze_cards", "INTEGER NOT NULL DEFAULT 1"),
    ("users", "freeze_week", "TEXT"),
    ("users", "role", "TEXT NOT NULL DEFAULT 'learner'"),
    ("users", "email_verified", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "password_changed_at", "TEXT"),
    ("users", "placement_completed_at", "TEXT"),
    ("tokens", "expires_at", "TEXT"),
    ("lessons", "status", "TEXT NOT NULL DEFAULT 'published'"),
    ("lessons", "updated_at", "TEXT"),
    ("subscriptions", "provider", "TEXT NOT NULL DEFAULT 'mock'"),
    ("subscriptions", "provider_subscription_id", "TEXT"),
    ("subscriptions", "cancel_at_period_end", "INTEGER NOT NULL DEFAULT 0"),
    ("subscriptions", "cancelled_at", "TEXT"),
    ("subscriptions", "created_at", "TEXT"),
    ("daily_activity", "ai_seconds", "INTEGER NOT NULL DEFAULT 0"),
    ("daily_activity", "bonus_lessons", "INTEGER NOT NULL DEFAULT 0"),
    ("daily_activity", "bonus_answers", "INTEGER NOT NULL DEFAULT 0"),
    ("daily_activity", "bonus_tutor", "INTEGER NOT NULL DEFAULT 0"),
]

INDEXES = [
    "CREATE UNIQUE INDEX IF NOT EXISTS users_email ON users(email) WHERE email IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS users_created ON users(created_at)",
    "CREATE INDEX IF NOT EXISTS lessons_track_status ON lessons(track, status, sort)",
    "CREATE INDEX IF NOT EXISTS attempts_user ON attempts(user_id)",
    "CREATE INDEX IF NOT EXISTS subscriptions_user ON subscriptions(user_id, started_at)",
    "CREATE INDEX IF NOT EXISTS billing_checkouts_user ON billing_checkouts(user_id, created_at)",
    "CREATE INDEX IF NOT EXISTS daily_activity_day ON daily_activity(day)",
    "CREATE INDEX IF NOT EXISTS review_items_due ON review_items(user_id, due_at)",
    "CREATE INDEX IF NOT EXISTS voice_sessions_user ON voice_sessions(user_id, started_at)",
]


@contextmanager
def get_db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as conn:
        for statement in _schema(conn.dialect):
            conn.execute(statement)
        for table, column, ddl in MIGRATIONS:
            add_column(conn, table, column, ddl)
        for statement in INDEXES:
            conn.execute(statement)

        if conn.execute("SELECT COUNT(*) AS c FROM lessons").fetchone()["c"] == 0:
            from .seed_data import LESSONS

            for lesson in LESSONS:
                conn.execute(
                    "INSERT INTO lessons (id, track, title, subtitle, cefr, minutes, sort, status, objectives, activities, updated_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, 'published', ?, ?, ?)",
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
                        now_iso(),
                    ),
                )


def today() -> date:
    return datetime.now(timezone.utc).date()


def today_str() -> str:
    return today().isoformat()


def week_key(day: date | None = None) -> str:
    value = day or today()
    iso = value.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def touch_streak(conn, user_id: int) -> int:
    row = conn.execute(
        "SELECT streak, last_study, freeze_cards, freeze_week FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if not row:
        return 0
    streak = row["streak"]
    last = row["last_study"]
    cards = row["freeze_cards"]
    used_week = row["freeze_week"]
    current = today()
    if last == current.isoformat():
        return streak

    gap = None
    if last:
        gap = (current - date.fromisoformat(last)).days

    if gap in (None, 1):
        streak += 1
    elif gap == 2 and cards > 0 and used_week != week_key(current):
        streak += 1
        cards -= 1
        used_week = week_key(current)
    else:
        streak = 1

    conn.execute(
        "UPDATE users SET streak = ?, last_study = ?, freeze_cards = ?, freeze_week = ? WHERE id = ?",
        (streak, current.isoformat(), cards, used_week, user_id),
    )
    return streak


def record_activity(conn, user_id: int, *, lessons: int = 0, answers: int = 0, tutor_turns: int = 0, xp: int = 0):
    day = today_str()
    conn.execute(
        "INSERT INTO daily_activity (user_id, day) VALUES (?, ?) ON CONFLICT(user_id, day) DO NOTHING",
        (user_id, day),
    )
    conn.execute(
        "UPDATE daily_activity SET lessons = lessons + ?, answers = answers + ?,"
        " tutor_turns = tutor_turns + ?, xp = xp + ? WHERE user_id = ? AND day = ?",
        (lessons, answers, tutor_turns, xp, user_id, day),
    )
    return conn.execute(
        "SELECT * FROM daily_activity WHERE user_id = ? AND day = ?", (user_id, day)
    ).fetchone()


def award_bonuses(conn, user_id: int):
    row = record_activity(conn, user_id)
    day = today_str()
    bonus = 0
    if row["lessons"] >= 1 and not row["bonus_lessons"]:
        bonus += BONUS_XP
        conn.execute("UPDATE daily_activity SET bonus_lessons = 1 WHERE user_id = ? AND day = ?", (user_id, day))
    if row["answers"] >= 10 and not row["bonus_answers"]:
        bonus += BONUS_XP
        conn.execute("UPDATE daily_activity SET bonus_answers = 1 WHERE user_id = ? AND day = ?", (user_id, day))
    if row["tutor_turns"] >= 1 and not row["bonus_tutor"]:
        bonus += BONUS_XP
        conn.execute("UPDATE daily_activity SET bonus_tutor = 1 WHERE user_id = ? AND day = ?", (user_id, day))
    if bonus:
        conn.execute("UPDATE users SET xp = xp + ? WHERE id = ?", (bonus, user_id))
        conn.execute("UPDATE daily_activity SET xp = xp + ? WHERE user_id = ? AND day = ?", (bonus, user_id, day))
    return record_activity(conn, user_id)


def daily_tasks(row) -> list[dict]:
    return [
        {"id": "lesson", "label": "完成 1 节课", "done": row["lessons"] >= 1, "progress": min(row["lessons"], 1), "target": 1},
        {"id": "answers", "label": "完成 10 次作答", "done": row["answers"] >= 10, "progress": min(row["answers"], 10), "target": 10},
        {"id": "tutor", "label": "和 AI 练 1 轮", "done": row["tutor_turns"] >= 1, "progress": min(row["tutor_turns"], 1), "target": 1},
    ]


def db_info() -> dict:
    return {"dialect": dialect_of(database_url()), "url": database_url().split("@")[-1]}
