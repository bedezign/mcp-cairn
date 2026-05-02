"""Shared pytest fixtures for cairn unit and integration tests."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from cairn import db, migrate

PROJECT_MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / 'src' / 'cairn' / 'migrations'


@pytest.fixture
def migrations_dir() -> Path:
    """Return the production migrations directory."""
    return PROJECT_MIGRATIONS_DIR


@pytest.fixture
def temp_db_path(tmp_path: Path) -> Path:
    """A fresh temp DB file path (file does not yet exist)."""
    return tmp_path / 'cairn.db'


@pytest.fixture
def conn(temp_db_path: Path, migrations_dir: Path) -> Iterator[sqlite3.Connection]:
    """Open a connection to a fresh temp DB and apply all migrations."""
    connection = db.get_connection(temp_db_path)
    migrate.run_migrations(connection, migrations_dir)
    try:
        yield connection
    finally:
        connection.close()
