"""Unit tests for the cairn-defer CLI entry point."""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

import pytest

from cairn import cli_defer, db
from cairn.cli_defer import main

# ---------------------------------------------------------------------------
# derive_project
# ---------------------------------------------------------------------------


def test_derive_project_strips_trailing_repository_segment() -> None:
    assert cli_defer.derive_project(Path('/work/bedezign/cairn/repository')) == 'cairn'


def test_derive_project_without_repository_suffix_returns_basename() -> None:
    assert cli_defer.derive_project(Path('/work/bedezign/cairn')) == 'cairn'


def test_derive_project_replaces_underscores_with_hyphens() -> None:
    assert cli_defer.derive_project(Path('/work/my_project/repository')) == 'my-project'


def test_derive_project_replaces_underscores_when_no_repository_suffix() -> None:
    assert cli_defer.derive_project(Path('/work/my_project')) == 'my-project'


def test_derive_project_root_path_returns_empty_string() -> None:
    assert cli_defer.derive_project(Path('/')) == ''


def test_derive_project_repository_only_path_strips_to_empty_parent() -> None:
    # Path('/repository').parent.name == '' — strip succeeds, but no parent name.
    assert cli_defer.derive_project(Path('/repository')) == ''


def test_derive_project_multiple_segments_only_basename_underscored() -> None:
    # The 'my_dir' parent segment must NOT be hyphenated — only the basename.
    # Result should be 'my-project', not influenced by 'my_dir'.
    assert cli_defer.derive_project(Path('/work/my_dir/my_project/repository')) == 'my-project'


def test_derive_project_basename_with_repository_substring_unaffected() -> None:
    # 'repositorytools' is not the literal segment 'repository' — must NOT strip.
    assert cli_defer.derive_project(Path('/work/repositorytools')) == 'repositorytools'


# ---------------------------------------------------------------------------
# run — happy path
# ---------------------------------------------------------------------------


def _ns(project: str, body: str, sha: str | None = None) -> argparse.Namespace:
    return argparse.Namespace(project=project, body=body, sha=sha)


def test_run_with_sha_creates_note_with_defer_and_sha_tags(conn: sqlite3.Connection) -> None:
    cli_defer.run(_ns(project='alpha', body='fix the thing', sha='abc1234'), conn)

    peer = db.get_peer_by_name(conn, 'alpha')
    assert peer is not None
    items = db.list_items(conn, peer['id'])
    assert len(items) == 1
    row = items[0]
    assert row['title'] == 'fix the thing'
    tags = json.loads(row['tags'])
    assert tags == ['defer', '@abc1234']


def test_run_without_sha_creates_note_with_defer_tag_only(conn: sqlite3.Connection) -> None:
    cli_defer.run(_ns(project='alpha', body='no sha here', sha=None), conn)

    peer = db.get_peer_by_name(conn, 'alpha')
    assert peer is not None
    items = db.list_items(conn, peer['id'])
    assert len(items) == 1
    tags = json.loads(items[0]['tags'])
    assert tags == ['defer']


def test_run_creates_peer_if_missing(conn: sqlite3.Connection) -> None:
    assert db.get_peer_by_name(conn, 'fresh') is None

    cli_defer.run(_ns(project='fresh', body='first defer', sha='deadbee'), conn)

    assert db.get_peer_by_name(conn, 'fresh') is not None


def test_run_uses_existing_peer(conn: sqlite3.Connection) -> None:
    db.create_peer(conn, 'alpha')

    cli_defer.run(_ns(project='alpha', body='reuse', sha=None), conn)

    peers = db.list_peers(conn)
    assert len(peers) == 1
    assert peers[0]['name'] == 'alpha'


def test_run_body_stored_in_title_unmodified(conn: sqlite3.Connection) -> None:
    cli_defer.run(
        _ns(project='alpha', body='this is a multi-word body with spaces', sha='deadbee'),
        conn,
    )

    peer = db.get_peer_by_name(conn, 'alpha')
    assert peer is not None
    items = db.list_items(conn, peer['id'])
    assert items[0]['title'] == 'this is a multi-word body with spaces'
    assert items[0]['content'] == ''


# ---------------------------------------------------------------------------
# run — validation / doom-path
# ---------------------------------------------------------------------------


def test_run_empty_body_raises_value_error(conn: sqlite3.Connection) -> None:
    with pytest.raises(ValueError):
        cli_defer.run(_ns(project='alpha', body='', sha=None), conn)


def test_run_whitespace_only_body_raises_value_error(conn: sqlite3.Connection) -> None:
    with pytest.raises(ValueError):
        cli_defer.run(_ns(project='alpha', body='   ', sha=None), conn)


def test_run_empty_project_raises_value_error(conn: sqlite3.Connection) -> None:
    # An empty project name (e.g. derived from root path '/') should be rejected,
    # not silently captured under a nameless peer.
    with pytest.raises(ValueError):
        cli_defer.run(_ns(project='', body='something', sha='abc'), conn)


def test_run_with_empty_sha_treats_as_no_sha(conn: sqlite3.Connection) -> None:
    # Empty string sha must NOT produce a '@' tag — same semantics as MCP tool.
    cli_defer.run(_ns(project='alpha', body='b', sha=''), conn)

    peer = db.get_peer_by_name(conn, 'alpha')
    assert peer is not None
    items = db.list_items(conn, peer['id'])
    tags = json.loads(items[0]['tags'])
    assert tags == ['defer']


def test_main_happy_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / 'cairn.db'
    monkeypatch.setenv('CAIRN_DB', str(db_file))
    (tmp_path / 'myproject').mkdir()
    monkeypatch.chdir(tmp_path / 'myproject')
    result = main(['note', 'body', 'text'])
    assert result == 0


def test_main_missing_text_exits_nonzero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / 'cairn.db'
    monkeypatch.setenv('CAIRN_DB', str(db_file))
    # argparse calls sys.exit(2) directly on missing required args, raising SystemExit.
    with pytest.raises(SystemExit) as exc_info:
        main([])
    assert exc_info.value.code == 2


def test_unicode_in_project_and_body(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / 'cairn.db'
    monkeypatch.setenv('CAIRN_DB', str(db_file))
    project_dir = tmp_path / 'café-project'
    project_dir.mkdir()
    monkeypatch.chdir(project_dir)
    args = argparse.Namespace(project='café-project', body='résumé ☕', sha=None)
    conn = cli_defer._open_connection()
    cli_defer.run(args, conn)
    conn.close()
