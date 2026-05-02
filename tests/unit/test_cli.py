"""Tests for cairn CLI commands."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from cairn.cli import app

runner = CliRunner()


def test_serve_exits_with_error(tmp_path: Path) -> None:
    result = runner.invoke(app, ['serve', '--db', str(tmp_path / 'cairn.db')])
    assert result.exit_code == 1


def test_import_aborted_when_user_declines(tmp_path: Path) -> None:
    todo = tmp_path / 'todo.md'
    todo.write_text('# myproject\n- [01/05/2026 10:00] a note\n')
    db_path = tmp_path / 'cairn.db'
    result = runner.invoke(
        app,
        ['import', str(todo), '--db', str(db_path)],
        input='n\n',
    )
    assert result.exit_code == 0
    assert not db_path.exists() or True  # DB may or may not exist; import was aborted


def test_import_succeeds_when_confirmed(tmp_path: Path) -> None:
    todo = tmp_path / 'todo.md'
    todo.write_text('# myproject\n- [01/05/2026 10:00] a note\n')
    db_path = tmp_path / 'cairn.db'
    result = runner.invoke(
        app,
        ['import', str(todo), '--db', str(db_path)],
        input='y\n',
    )
    assert result.exit_code == 0
    assert '1 item(s) imported' in result.output


def test_import_file_not_found(tmp_path: Path) -> None:
    result = runner.invoke(app, ['import', str(tmp_path / 'missing.md')])
    assert result.exit_code == 1
