"""cairn CLI — entry point for all commands."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import typer

from cairn import db, migrate
from cairn.importer import import_all, parse_todo_md

app = typer.Typer(help='cairn — local notes/todo manager')


def _get_conn(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or db.db_path()
    conn = db.get_connection(path)
    migrate.run_migrations(conn, Path(__file__).parent / 'migrations')
    return conn


@app.command('import')
def import_cmd(
    path: Path = typer.Argument(..., help='Path to todo.md to import'),  # noqa: B008
    no_extract: bool = typer.Option(False, '--no-extract', help='Skip tag extraction'),  # noqa: B008
    db_path: Path | None = typer.Option(None, '--db', help='Override DB path'),  # noqa: B008
) -> None:
    """Import a todo.md file into cairn."""
    extract = not no_extract

    try:
        peers, warnings = parse_todo_md(path, extract_tags=extract)
    except FileNotFoundError as exc:
        typer.echo(f'Error: {exc}', err=True)
        raise typer.Exit(1) from exc

    active = [p for p in peers if p.items]
    empty = [p for p in peers if not p.items]
    total_items = sum(len(p.items) for p in active)

    typer.echo(
        f'Preview: {len(active)} peer(s), {total_items} item(s), '
        f'{len(empty)} empty section(s) skipped'
    )
    if warnings:
        for w in warnings:
            typer.echo(f'  warning: {w}')

    confirm = typer.confirm('Proceed with import?', default=True)
    if not confirm:
        raise typer.Exit(0)

    try:
        conn = _get_conn(db_path)
        result = import_all(conn, peers)
        conn.close()
    except Exception as exc:  # noqa: BLE001
        typer.echo(f'Error during import: {exc}', err=True)
        raise typer.Exit(1) from exc

    typer.echo(
        f'Done: {result.peers_created} peer(s) created, '
        f'{result.items_imported} item(s) imported, '
        f'{result.empty_sections_skipped} empty section(s) skipped'
    )
    if result.warnings:
        for w in result.warnings:
            typer.echo(f'  warning: {w}')


@app.command()
def serve(
    port: int = typer.Option(8000, '--port', '-p', help='HTTP port'),  # noqa: B008
    no_browser: bool = typer.Option(False, '--no-browser', help='Skip opening browser'),  # noqa: B008
    db_path: Path | None = typer.Option(None, '--db', help='Override DB path'),  # noqa: B008
) -> None:
    """Start the cairn web UI."""
    typer.echo('Web UI not yet implemented — coming in sub-plan 04', err=True)
    sys.exit(1)
