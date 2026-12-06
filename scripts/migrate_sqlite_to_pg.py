"""Copy a SQLite YiYaYo database into the configured DATABASE_URL target."""

import argparse
import os
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "api"))

from app.db import get_db, init_db  # noqa: E402

TABLES = [
    "users",
    "tokens",
    "auth_tokens",
    "lessons",
    "attempts",
    "tutor_sessions",
    "subscriptions",
    "daily_activity",
    "exams",
]
SERIAL_TABLES = {"users", "attempts", "subscriptions"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="services/api/data/yiyayo.db")
    parser.add_argument("--target", required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    os.environ["DATABASE_URL"] = args.target
    init_db()

    source = sqlite3.connect(args.source)
    source.row_factory = sqlite3.Row
    with get_db() as target:
        existing = target.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        if existing and not args.force:
            raise SystemExit(f"target already has {existing} users; pass --force to merge")
        copied = {}
        for table in TABLES:
            rows = source.execute(f"SELECT * FROM {table}").fetchall()
            for row in rows:
                data = dict(row)
                columns = ", ".join(data)
                placeholders = ", ".join("?" for _ in data)
                target.execute(
                    f"INSERT INTO {table} ({columns}) VALUES ({placeholders}) ON CONFLICT DO NOTHING",
                    tuple(data.values()),
                )
            copied[table] = len(rows)
        if target.dialect == "postgresql":
            for table in SERIAL_TABLES:
                target.execute(
                    f"SELECT setval(pg_get_serial_sequence('{table}', 'id'),"
                    f" COALESCE((SELECT MAX(id) FROM {table}), 1))"
                )
    print("copied:", copied)


if __name__ == "__main__":
    main()
