"""cairn-defer CLI entry point — captures defer-style notes from the shell.

Replaces the old ``defer.sh`` writer. Invocation::

    cairn-defer [--sha <sha>] <text...>

The project name is derived from the current working directory: the trailing
``repository`` segment (if any) is stripped, the basename is taken, and any
underscores are replaced with hyphens. ``CAIRN_DB`` overrides the DB location.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from cairn import db, migrate

if TYPE_CHECKING:
    from collections.abc import Sequence


def derive_project(cwd: Path) -> str:
    """Return the cairn project name for *cwd*.

    Strip a trailing ``repository`` segment (matching the workspace convention),
    take the basename, replace underscores with hyphens. Returns an empty string
    when the resulting basename is empty (e.g. for the filesystem root).
    """
    if cwd.name == 'repository':
        cwd = cwd.parent
    return cwd.name.replace('_', '-')


def run(args: argparse.Namespace, conn: sqlite3.Connection) -> None:
    """Insert the defer note described by *args* into *conn*.

    Reads ``args.project``, ``args.body`` and ``args.sha`` (which may be ``None``
    or empty). Raises ``ValueError`` on empty project or empty/whitespace body.
    Tags the note ``['defer', '@<sha>']`` when *sha* is truthy, else ``['defer']``.
    """
    project = args.project
    body = args.body
    sha = args.sha or ''

    if not project:
        raise ValueError('project name is empty (could not derive from cwd)')
    if not body or not body.strip():
        raise ValueError('note body is empty')

    tags = ['defer', f'@{sha}'] if sha else ['defer']
    peer = db.ensure_peer(conn, project)
    db.create_item(conn, peer['id'], title=body, content='', tags=tags)


def _open_connection() -> sqlite3.Connection:
    conn = db.get_connection(db.db_path())
    migrate.run_migrations(conn, Path(__file__).parent / 'migrations')
    return conn


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='cairn-defer',
        description='Capture a defer-style note for the current project.',
    )
    parser.add_argument('--sha', default=None, help='Optional git short SHA to tag the note with.')
    parser.add_argument('text', nargs='+', help='Note body (joined with spaces).')
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    parsed = parser.parse_args(argv)

    body = ' '.join(parsed.text)
    project = derive_project(Path.cwd())

    args = argparse.Namespace(project=project, body=body, sha=parsed.sha)

    try:
        conn = _open_connection()
    except (OSError, sqlite3.Error) as exc:
        print(f'cairn-defer: could not open database: {exc}', file=sys.stderr)
        return 1

    try:
        run(args, conn)
    except ValueError as exc:
        print(f'cairn-defer: {exc}', file=sys.stderr)
        return 1
    except sqlite3.Error as exc:
        print(f'cairn-defer: database error: {exc}', file=sys.stderr)
        return 1
    finally:
        conn.close()

    return 0


if __name__ == '__main__':  # pragma: no cover
    raise SystemExit(main())
