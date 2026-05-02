"""Hand-rolled SQL migration runner — applies versioned .sql files in order."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

_BOOTSTRAP_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version    TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);
"""


def _utc_now_iso() -> str:
    return datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def _ensure_bootstrap_table(conn: sqlite3.Connection) -> None:
    conn.executescript(_BOOTSTRAP_SQL)
    conn.commit()


def _applied_versions(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute('SELECT version FROM schema_migrations').fetchall()
    return {row[0] for row in rows}


def _discover_migrations(migrations_dir: Path) -> list[Path]:
    if not migrations_dir.exists():
        raise FileNotFoundError(f'migrations directory does not exist: {migrations_dir}')
    return sorted(p for p in migrations_dir.iterdir() if p.suffix == '.sql')


def run_migrations(conn: sqlite3.Connection, migrations_dir: Path) -> list[str]:
    """Apply unapplied SQL migrations in sorted order.

    Each ``.sql`` file under ``migrations_dir`` is treated as a single migration
    keyed by its filename stem (e.g. ``001_initial.sql`` -> ``001_initial``).
    Already-recorded versions are skipped. Returns the list of versions that
    were applied this call, in order.
    """
    _ensure_bootstrap_table(conn)
    applied = _applied_versions(conn)

    newly_applied: list[str] = []
    for sql_path in _discover_migrations(migrations_dir):
        version = sql_path.stem
        if version in applied:
            continue

        sql = sql_path.read_text()
        with conn:
            for statement in sql.split(';'):
                stmt = statement.strip()
                if stmt:
                    conn.execute(stmt)
            conn.execute(
                'INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)',
                (version, _utc_now_iso()),
            )
        newly_applied.append(version)

    return newly_applied
