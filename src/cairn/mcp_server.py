"""MCP server for cairn — tool-logic functions and stdio entry point.

The tool-logic functions (``cairn_add_note`` etc.) accept a sqlite3 connection
directly and return plain dicts. They are unit-tested without going through the
MCP transport. ``main()`` wires the same functions into a FastMCP server and
serves them over stdio.
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path
from typing import TypedDict

from cairn import db, migrate


class NoteRow(TypedDict):
    id: int
    project: str
    body: str


class NoteRowWithTs(TypedDict):
    id: int
    project: str
    body: str
    created_at: str


class DeletedRow(TypedDict):
    deleted: int


class ProjectRow(TypedDict):
    name: str
    item_count: int


# ---------------------------------------------------------------------------
# tool-logic functions
# ---------------------------------------------------------------------------


def cairn_add_note(conn: sqlite3.Connection, project: str, body: str) -> NoteRow:
    """Capture a note in *project*. Project is created on first use."""
    peer = db.ensure_peer(conn, project)
    item = db.create_item(conn, peer['id'], title=body, content='')
    return {'id': item['id'], 'project': project, 'body': body}


def cairn_add_defer(conn: sqlite3.Connection, project: str, body: str, sha: str = '') -> NoteRow:
    """Capture a defer-style note with tags=[\"defer\"] or [\"defer\", \"@<sha>\"]."""
    tags = ['defer', f'@{sha}'] if sha else ['defer']
    peer = db.ensure_peer(conn, project)
    item = db.create_item(conn, peer['id'], title=body, content='', tags=tags)
    return {'id': item['id'], 'project': project, 'body': body}


def cairn_list_notes(conn: sqlite3.Connection, project: str = '') -> list[NoteRowWithTs]:
    """List undeleted notes — for one project, or across all projects when *project* is empty."""
    if project:
        peer = db.get_peer_by_name(conn, project)
        if peer is None:
            return []
        rows = db.list_items(conn, peer['id'])
        return [
            {
                'id': row['id'],
                'project': peer['name'],
                'body': row['title'],
                'created_at': row['created_at'],
            }
            for row in rows
        ]

    sql = (
        'SELECT items.id, items.title, items.created_at, peers.name AS project '
        'FROM items JOIN peers ON items.peer_id = peers.id '
        'WHERE items.deleted = 0 '
        'ORDER BY items.created_at DESC, items.id DESC'
    )
    return [
        {
            'id': row['id'],
            'project': row['project'],
            'body': row['title'],
            'created_at': row['created_at'],
        }
        for row in conn.execute(sql).fetchall()
    ]


def cairn_delete_note(conn: sqlite3.Connection, id: int) -> DeletedRow:  # noqa: A002
    """Soft-delete a note by id. Raises LookupError when id is not found."""
    db.mark_deleted(conn, id)
    return {'deleted': id}


def cairn_search(conn: sqlite3.Connection, query: str, project: str = '') -> list[NoteRow]:
    """Search note bodies (and content) for *query*. Optionally filter to one project."""
    rows = db.search_items(conn, query)
    if not rows:
        return []

    project_filter_id: int | None = None
    if project:
        peer = db.get_peer_by_name(conn, project)
        if peer is None:
            return []
        project_filter_id = peer['id']

    # Build a peer_id -> name map for the rows we're returning, in one query.
    peer_ids = {row['peer_id'] for row in rows}
    placeholders = ','.join('?' for _ in peer_ids)
    name_lookup: dict[int, str] = {}
    if peer_ids:
        for peer_row in conn.execute(
            f'SELECT id, name FROM peers WHERE id IN ({placeholders})',
            tuple(peer_ids),
        ).fetchall():
            name_lookup[peer_row['id']] = peer_row['name']

    results: list[NoteRow] = []
    for row in rows:
        if project_filter_id is not None and row['peer_id'] != project_filter_id:
            continue
        results.append(
            {
                'id': row['id'],
                'project': name_lookup.get(row['peer_id'], ''),
                'body': row['title'],
            }
        )
    return results


def cairn_list_projects(conn: sqlite3.Connection) -> list[ProjectRow]:
    """List all projects with their undeleted-item counts."""
    sql = (
        'SELECT peers.name AS name, '
        'COUNT(CASE WHEN items.deleted = 0 THEN 1 END) AS item_count '
        'FROM peers LEFT JOIN items ON items.peer_id = peers.id '
        'GROUP BY peers.id '
        'ORDER BY peers.sort_order, peers.name COLLATE NOCASE'
    )
    return [
        {'name': row['name'], 'item_count': row['item_count']}
        for row in conn.execute(sql).fetchall()
    ]


# ---------------------------------------------------------------------------
# stdio entry point — FastMCP wiring
# ---------------------------------------------------------------------------


def _open_connection(db_path: Path | None) -> sqlite3.Connection:
    target = db_path if db_path is not None else db.db_path()
    conn = db.get_connection(target)
    migrate.run_migrations(conn, Path(__file__).parent / 'migrations')
    return conn


def _build_server(conn: sqlite3.Connection):
    """Build a FastMCP instance with the six cairn tools registered."""
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP(name='cairn')

    @mcp.tool(
        name='cairn_add_note',
        description='Capture a note in cairn for a given project.',
    )
    def _add_note(project: str, body: str) -> NoteRow:  # pyright: ignore[reportUnusedVariable]
        return cairn_add_note(conn, project=project, body=body)

    @mcp.tool(
        name='cairn_add_defer',
        description=(
            'Capture a defer-style note (commit-pipeline). '
            'Optionally prefix with "[defer sha=<sha>] ".'
        ),
    )
    def _add_defer(project: str, body: str, sha: str = '') -> NoteRow:  # pyright: ignore[reportUnusedVariable]
        return cairn_add_defer(conn, project=project, body=body, sha=sha)

    @mcp.tool(
        name='cairn_list_notes',
        description=('List undeleted notes — one project (case-insensitive) or all when omitted.'),
    )
    def _list_notes(project: str = '') -> list[NoteRowWithTs]:  # pyright: ignore[reportUnusedVariable]
        return cairn_list_notes(conn, project=project)

    @mcp.tool(
        name='cairn_delete_note',
        description='Delete a note by id.',
    )
    def _delete_note(id: int) -> DeletedRow:  # noqa: A002  # pyright: ignore[reportUnusedVariable]
        return cairn_delete_note(conn, id=id)

    @mcp.tool(
        name='cairn_search',
        description=(
            'Search note bodies/content (case-insensitive). Optionally filter to one project.'
        ),
    )
    def _search(query: str, project: str = '') -> list[NoteRow]:  # pyright: ignore[reportUnusedVariable]
        return cairn_search(conn, query=query, project=project)

    @mcp.tool(
        name='cairn_list_projects',
        description='List all projects with their undeleted-note counts.',
    )
    def _list_projects() -> list[ProjectRow]:  # pyright: ignore[reportUnusedVariable]
        return cairn_list_projects(conn)

    return mcp


def main() -> None:  # pragma: no cover — harness only; server.run() is framework code
    parser = argparse.ArgumentParser(prog='cairn-mcp', description='cairn MCP server (stdio)')
    parser.add_argument(
        '--db',
        type=Path,
        default=None,
        help='Override DB path (defaults to CAIRN_DB env or ~/.local/share/cairn/cairn.db)',
    )
    args = parser.parse_args()

    conn = _open_connection(args.db)
    server = _build_server(conn)
    server.run(transport='stdio')
