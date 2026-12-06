import os
import sqlite3
from pathlib import Path
DEFAULT_SQLITE = Path(__file__).resolve().parents[1] / "data" / "yiyayo.db"


def database_url() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    if os.environ.get("YIYAYO_DB"):
        return f"sqlite:///{os.environ['YIYAYO_DB']}"
    return f"sqlite:///{DEFAULT_SQLITE}"


def dialect_of(url: str | None = None) -> str:
    value = url or database_url()
    return "postgresql" if value.startswith(("postgresql", "postgres")) else "sqlite"


def _pg_dsn(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://").replace("postgresql+asyncpg://", "postgresql://")


class Cursor:
    def __init__(self, cursor, dialect: str):
        self._cursor = cursor
        self.dialect = dialect

    def fetchone(self):
        row = self._cursor.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self):
        return [dict(row) for row in self._cursor.fetchall()]

    @property
    def lastrowid(self):
        return getattr(self._cursor, "lastrowid", None)

    @property
    def rowcount(self):
        return self._cursor.rowcount


class Connection:
    def __init__(self, raw, dialect: str):
        self.raw = raw
        self.dialect = dialect

    def execute(self, sql: str, params=()) -> Cursor:
        statement = sql.replace("?", "%s") if self.dialect == "postgresql" else sql
        cursor = self.raw.cursor()
        cursor.execute(statement, params)
        return Cursor(cursor, self.dialect)

    def executescript(self, script: str) -> None:
        if self.dialect == "sqlite":
            self.raw.executescript(script)
            return
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)

    def commit(self) -> None:
        self.raw.commit()

    def rollback(self) -> None:
        self.raw.rollback()

    def close(self) -> None:
        self.raw.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type:
            self.rollback()
        else:
            self.commit()
        self.close()


def connect() -> Connection:
    url = database_url()
    if dialect_of(url) == "sqlite":
        path = url.replace("sqlite:///", "")
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(path)
        raw.row_factory = sqlite3.Row
        return Connection(raw, "sqlite")

    import psycopg
    from psycopg.rows import dict_row

    raw = psycopg.connect(_pg_dsn(url), row_factory=dict_row)
    return Connection(raw, "postgresql")


def insert_returning_id(conn: Connection, sql: str, params=()) -> int:
    if conn.dialect == "postgresql":
        row = conn.execute(sql + " RETURNING id", params).fetchone()
        return int(row["id"])
    return int(conn.execute(sql, params).lastrowid)


def column_exists(conn: Connection, table: str, column: str) -> bool:
    if conn.dialect == "sqlite":
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
        return any(row["name"] == column for row in rows)
    row = conn.execute(
        "SELECT 1 AS present FROM information_schema.columns WHERE table_name = ? AND column_name = ?",
        (table, column),
    ).fetchone()
    return bool(row)


def add_column(conn: Connection, table: str, column: str, ddl: str) -> None:
    if not column_exists(conn, table, column):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
