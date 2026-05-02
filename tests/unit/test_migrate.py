"""Unit tests for the SQL migration runner."""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest

from cairn import db, migrate


def _table_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    return {row[0] for row in rows}


def test_first_run_creates_tables_and_records_migration(
    temp_db_path: Path, migrations_dir: Path
) -> None:
    connection = db.get_connection(temp_db_path)
    try:
        applied = migrate.run_migrations(connection, migrations_dir)

        assert applied == ['001_initial']
        tables = _table_names(connection)
        assert 'schema_migrations' in tables
        assert 'peers' in tables
        assert 'items' in tables

        recorded = connection.execute(
            'SELECT version FROM schema_migrations ORDER BY version'
        ).fetchall()
        assert [row[0] for row in recorded] == ['001_initial']
    finally:
        connection.close()


def test_rerun_is_idempotent(temp_db_path: Path, migrations_dir: Path) -> None:
    connection = db.get_connection(temp_db_path)
    try:
        first = migrate.run_migrations(connection, migrations_dir)
        second = migrate.run_migrations(connection, migrations_dir)

        assert first == ['001_initial']
        assert second == []

        recorded = connection.execute('SELECT version FROM schema_migrations').fetchall()
        assert len(recorded) == 1
    finally:
        connection.close()


def test_migrations_applied_in_sorted_order(tmp_path: Path, migrations_dir: Path) -> None:
    isolated_dir = tmp_path / 'migrations'
    isolated_dir.mkdir()
    shutil.copy(migrations_dir / '001_initial.sql', isolated_dir / '001_initial.sql')

    second = isolated_dir / '002_add_color.sql'
    second.write_text('ALTER TABLE peers ADD COLUMN color TEXT;\n')

    db_file = tmp_path / 'ordered.db'
    connection = db.get_connection(db_file)
    try:
        applied = migrate.run_migrations(connection, isolated_dir)

        assert applied == ['001_initial', '002_add_color']

        cols = [row[1] for row in connection.execute('PRAGMA table_info(peers)').fetchall()]
        assert 'color' in cols
    finally:
        connection.close()


def test_unapplied_migration_added_later_is_applied_on_rerun(
    tmp_path: Path, migrations_dir: Path
) -> None:
    isolated_dir = tmp_path / 'migrations'
    isolated_dir.mkdir()
    shutil.copy(migrations_dir / '001_initial.sql', isolated_dir / '001_initial.sql')

    db_file = tmp_path / 'incremental.db'
    connection = db.get_connection(db_file)
    try:
        first = migrate.run_migrations(connection, isolated_dir)
        assert first == ['001_initial']

        second_sql = isolated_dir / '002_add_color.sql'
        second_sql.write_text('ALTER TABLE peers ADD COLUMN color TEXT;\n')

        second = migrate.run_migrations(connection, isolated_dir)
        assert second == ['002_add_color']
    finally:
        connection.close()


def test_empty_migrations_dir_returns_empty_list(tmp_path: Path) -> None:
    empty_dir = tmp_path / 'migrations'
    empty_dir.mkdir()

    db_file = tmp_path / 'empty.db'
    connection = db.get_connection(db_file)
    try:
        applied = migrate.run_migrations(connection, empty_dir)
        assert applied == []
    finally:
        connection.close()


def test_missing_migrations_dir_raises(tmp_path: Path) -> None:
    missing = tmp_path / 'does_not_exist'

    db_file = tmp_path / 'missing.db'
    connection = db.get_connection(db_file)
    try:
        with pytest.raises(FileNotFoundError):
            migrate.run_migrations(connection, missing)
    finally:
        connection.close()


def test_sql_syntax_error_leaves_no_version_recorded(tmp_path: Path) -> None:
    migrations_dir = tmp_path / 'migrations'
    migrations_dir.mkdir()
    (migrations_dir / '001_bad.sql').write_text('CREATE TABLE broken syntax ??? ;')
    db_path = tmp_path / 'test.db'
    conn = sqlite3.connect(db_path)
    conn.execute(
        'CREATE TABLE IF NOT EXISTS schema_migrations '
        '(version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)'
    )
    conn.commit()
    with pytest.raises(Exception):
        migrate.run_migrations(conn, migrations_dir)
    # Version should not have been recorded
    row = conn.execute("SELECT * FROM schema_migrations WHERE version = '001_bad'").fetchone()
    assert row is None
