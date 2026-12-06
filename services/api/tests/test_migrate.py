import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from app.db import _schema

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "migrate_sqlite_to_pg.py"


def _make_source(path: Path) -> None:
    conn = sqlite3.connect(path)
    with conn:
        for statement in _schema("sqlite"):
            conn.execute(statement)
        conn.execute(
            "INSERT INTO users (name, is_guest, created_at) VALUES (?, 1, ?)",
            ("源用户", "2026-01-01T00:00:00+00:00"),
        )
    conn.close()


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k not in {"DATABASE_URL", "YIYAYO_DB"}}
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )


def _names(path: Path) -> list[str]:
    with sqlite3.connect(path) as conn:
        return [row[0] for row in conn.execute("SELECT name FROM users ORDER BY id")]


def test_migration_refuses_nonempty_target_and_backs_up_before_force(tmp_path: Path) -> None:
    source = tmp_path / "source.db"
    target = tmp_path / "target.db"
    backup = tmp_path / "backup.db"
    _make_source(source)
    target_url = f"sqlite:///{target}"

    first = _run("--source", str(source), "--target", target_url)
    assert first.returncode == 0, first.stderr
    assert "copied" in first.stdout

    with sqlite3.connect(source) as conn:
        conn.execute(
            "INSERT INTO users (id, name, is_guest, created_at) VALUES (2, ?, 1, ?)",
            ("第二用户", "2026-01-02T00:00:00+00:00"),
        )

    refused = _run("--source", str(source), "--target", target_url)
    assert refused.returncode != 0
    assert "target already has 1 users" in refused.stderr

    merged = _run(
        "--source", str(source), "--target", target_url, "--force", "--backup", str(backup)
    )
    assert merged.returncode == 0, merged.stderr
    assert "backup:" in merged.stdout

    assert _names(target) == ["源用户", "第二用户"]
    assert _names(backup) == ["源用户"]


def test_backup_must_not_overwrite_source(tmp_path: Path) -> None:
    source = tmp_path / "source.db"
    _make_source(source)
    result = _run(
        "--source",
        str(source),
        "--target",
        f"sqlite:///{tmp_path / 'target.db'}",
        "--backup",
        str(source),
    )
    assert result.returncode != 0
    assert "--backup must differ from --source" in result.stderr
