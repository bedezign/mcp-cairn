"""Data access layer for cairn — connection factory and CRUD primitives."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

_DEFAULT_REL_PATH = Path('.local/share/cairn/cairn.db')

_UPDATABLE_FIELDS = frozenset({'title', 'content', 'priority', 'tags'})


def _utc_now_iso() -> str:
    return datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def db_path() -> Path:
    """Resolve the cairn DB file path at call time.

    Order: ``CAIRN_DB`` env var, then ``~/.local/share/cairn/cairn.db``.
    Parent directories are created if missing.
    """
    override = os.environ.get('CAIRN_DB')
    resolved = Path(override) if override else Path.home() / _DEFAULT_REL_PATH
    resolved.parent.mkdir(parents=True, exist_ok=True)
    return resolved


def get_connection(path: Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection configured with WAL, busy-timeout, and FK enforcement."""
    target = path if path is not None else db_path()
    target.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(target)
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA busy_timeout=5000')
    conn.execute('PRAGMA foreign_keys=ON')
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------------
# peer CRUD
# ---------------------------------------------------------------------------


def create_peer(conn: sqlite3.Connection, name: str) -> sqlite3.Row:
    cursor = conn.execute(
        'INSERT INTO peers (name, created_at) VALUES (?, ?)',
        (name, _utc_now_iso()),
    )
    conn.commit()
    inserted_id = cursor.lastrowid
    if inserted_id is None:  # pragma: no cover - sqlite always returns id on INSERT
        raise RuntimeError('INSERT returned no rowid')
    row = conn.execute('SELECT * FROM peers WHERE id = ?', (inserted_id,)).fetchone()
    if row is None:  # pragma: no cover
        raise RuntimeError('peer disappeared after INSERT')
    return row


def get_peer_by_name(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    if not name:
        return None
    return conn.execute(
        'SELECT * FROM peers WHERE name = ? COLLATE NOCASE',
        (name,),
    ).fetchone()


def list_peers(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(
        conn.execute('SELECT * FROM peers ORDER BY sort_order, name COLLATE NOCASE').fetchall()
    )


def ensure_peer(conn: sqlite3.Connection, name: str) -> sqlite3.Row:
    """Return the peer row for *name*, creating it if absent. Case-insensitive."""
    existing = get_peer_by_name(conn, name)
    if existing is not None:
        return existing
    return create_peer(conn, name)


# ---------------------------------------------------------------------------
# item CRUD
# ---------------------------------------------------------------------------


def _fetch_item(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row:
    row = conn.execute('SELECT * FROM items WHERE id = ?', (item_id,)).fetchone()
    if row is None:
        raise LookupError(f'item {item_id} not found')
    return row


def create_item(  # noqa: PLR0913 - public DAL signature with optional defaults
    conn: sqlite3.Connection,
    peer_id: int,
    title: str,
    content: str = '',
    priority: int = 1,
    tags: list[str] | None = None,
    created_at: str | None = None,
) -> sqlite3.Row:
    tags_json = json.dumps(tags) if tags else '[]'
    now = created_at if created_at is not None else _utc_now_iso()
    cursor = conn.execute(
        'INSERT INTO items '
        '(peer_id, title, content, priority, created_at, updated_at, tags) '
        'VALUES (?, ?, ?, ?, ?, ?, ?)',
        (peer_id, title, content, priority, now, now, tags_json),
    )
    conn.commit()
    inserted_id = cursor.lastrowid
    if inserted_id is None:  # pragma: no cover
        raise RuntimeError('INSERT returned no rowid')
    return _fetch_item(conn, inserted_id)


def get_item(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row | None:
    return conn.execute('SELECT * FROM items WHERE id = ?', (item_id,)).fetchone()


def list_items(
    conn: sqlite3.Connection, peer_id: int, include_deleted: bool = False
) -> list[sqlite3.Row]:
    if include_deleted:
        sql = 'SELECT * FROM items WHERE peer_id = ? ORDER BY created_at DESC, id DESC'
        params: tuple[object, ...] = (peer_id,)
    else:
        sql = (
            'SELECT * FROM items WHERE peer_id = ? AND deleted = 0 '
            'ORDER BY created_at DESC, id DESC'
        )
        params = (peer_id,)
    return list(conn.execute(sql, params).fetchall())


def update_item(conn: sqlite3.Connection, item_id: int, **kwargs: object) -> sqlite3.Row:
    if not kwargs:
        return _fetch_item(conn, item_id)

    invalid = set(kwargs) - _UPDATABLE_FIELDS
    if invalid:
        raise ValueError(
            f'update_item does not accept these fields: {sorted(invalid)}; '
            f'allowed: {sorted(_UPDATABLE_FIELDS)}'
        )

    set_clauses: list[str] = []
    params: list[object] = []
    for field, value in kwargs.items():
        if field == 'tags':
            set_clauses.append('tags = ?')
            params.append(json.dumps(value) if value else '[]')
        else:
            set_clauses.append(f'{field} = ?')
            params.append(value)

    set_clauses.append('updated_at = ?')
    params.append(_utc_now_iso())
    params.append(item_id)

    conn.execute(
        f'UPDATE items SET {", ".join(set_clauses)} WHERE id = ?',
        params,
    )
    conn.commit()
    return _fetch_item(conn, item_id)


def mark_done(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row:
    now = _utc_now_iso()
    conn.execute(
        'UPDATE items SET done = 1, done_at = ?, deleted = 1, deleted_at = ?, updated_at = ? '
        'WHERE id = ?',
        (now, now, now, item_id),
    )
    conn.commit()
    return _fetch_item(conn, item_id)


def mark_deleted(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row:
    now = _utc_now_iso()
    conn.execute(
        'UPDATE items SET deleted = 1, deleted_at = ?, updated_at = ? WHERE id = ?',
        (now, now, item_id),
    )
    conn.commit()
    return _fetch_item(conn, item_id)


def delete_item(conn: sqlite3.Connection, item_id: int) -> None:
    conn.execute('DELETE FROM items WHERE id = ?', (item_id,))
    conn.commit()


def search_items(
    conn: sqlite3.Connection, query: str, include_deleted: bool = False
) -> list[sqlite3.Row]:
    if not query:
        return []
    escaped = query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    pattern = f'%{escaped}%'
    if include_deleted:
        sql = (
            "SELECT * FROM items "
            "WHERE (title LIKE ? ESCAPE '\\' COLLATE NOCASE OR content LIKE ? ESCAPE '\\' COLLATE NOCASE) "
            'ORDER BY created_at DESC, id DESC'
        )
        params: tuple[object, ...] = (pattern, pattern)
    else:
        sql = (
            "SELECT * FROM items "
            'WHERE deleted = 0 '
            "AND (title LIKE ? ESCAPE '\\' COLLATE NOCASE OR content LIKE ? ESCAPE '\\' COLLATE NOCASE) "
            'ORDER BY created_at DESC, id DESC'
        )
        params = (pattern, pattern)
    return list(conn.execute(sql, params).fetchall())
