"""Unit tests for the cairn data access layer."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from cairn import db

# ---------------------------------------------------------------------------
# get_connection
# ---------------------------------------------------------------------------


def test_get_connection_enables_wal_mode(temp_db_path: Path) -> None:
    connection = db.get_connection(temp_db_path)
    try:
        mode = connection.execute('PRAGMA journal_mode').fetchone()[0]
        assert mode.lower() == 'wal'
    finally:
        connection.close()


def test_get_connection_sets_busy_timeout(temp_db_path: Path) -> None:
    connection = db.get_connection(temp_db_path)
    try:
        timeout = connection.execute('PRAGMA busy_timeout').fetchone()[0]
        assert timeout == 5000
    finally:
        connection.close()


def test_get_connection_enables_foreign_keys(temp_db_path: Path) -> None:
    connection = db.get_connection(temp_db_path)
    try:
        flag = connection.execute('PRAGMA foreign_keys').fetchone()[0]
        assert flag == 1
    finally:
        connection.close()


def test_get_connection_row_factory_supports_column_name_access(temp_db_path: Path) -> None:
    connection = db.get_connection(temp_db_path)
    try:
        row = connection.execute("SELECT 1 AS answer, 'hi' AS greeting").fetchone()
        assert row['answer'] == 1
        assert row['greeting'] == 'hi'
    finally:
        connection.close()


def test_get_connection_creates_parent_dirs(tmp_path: Path) -> None:
    nested = tmp_path / 'a' / 'b' / 'c' / 'cairn.db'
    connection = db.get_connection(nested)
    try:
        assert nested.parent.is_dir()
    finally:
        connection.close()


# ---------------------------------------------------------------------------
# db_path()
# ---------------------------------------------------------------------------


def test_db_path_default_uses_xdg_local(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # db_path() materializes the parent dir; isolate it from the real $HOME.
    monkeypatch.delenv('CAIRN_DB', raising=False)
    monkeypatch.setenv('HOME', str(tmp_path))
    expected = tmp_path / '.local' / 'share' / 'cairn' / 'cairn.db'
    assert db.db_path() == expected
    assert expected.parent.is_dir()


def test_db_path_env_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    override = tmp_path / 'sub' / 'custom.db'
    monkeypatch.setenv('CAIRN_DB', str(override))
    assert db.db_path() == override


def test_db_path_creates_parent_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    override = tmp_path / 'newdir' / 'custom.db'
    monkeypatch.setenv('CAIRN_DB', str(override))

    resolved = db.db_path()

    assert resolved == override
    assert override.parent.is_dir()


def test_db_path_resolves_at_call_time(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    first = tmp_path / 'first.db'
    second = tmp_path / 'second.db'

    monkeypatch.setenv('CAIRN_DB', str(first))
    assert db.db_path() == first

    monkeypatch.setenv('CAIRN_DB', str(second))
    assert db.db_path() == second


# ---------------------------------------------------------------------------
# peer CRUD
# ---------------------------------------------------------------------------


def test_create_peer_returns_row(conn: sqlite3.Connection) -> None:
    row = db.create_peer(conn, 'cairn')
    assert row['id'] > 0
    assert row['name'] == 'cairn'
    assert row['sort_order'] == 0
    assert row['created_at'].endswith('Z')


def test_create_peer_sets_iso_utc_timestamp(conn: sqlite3.Connection) -> None:
    row = db.create_peer(conn, 'demo')
    timestamp = row['created_at']
    # Format: YYYY-MM-DDTHH:MM:SSZ -> 20 chars
    assert len(timestamp) == 20
    assert timestamp[4] == '-'
    assert timestamp[7] == '-'
    assert timestamp[10] == 'T'
    assert timestamp[13] == ':'
    assert timestamp[16] == ':'
    assert timestamp[19] == 'Z'


def test_create_duplicate_peer_raises_integrity_error(conn: sqlite3.Connection) -> None:
    db.create_peer(conn, 'cairn')
    with pytest.raises(sqlite3.IntegrityError):
        db.create_peer(conn, 'cairn')


def test_create_duplicate_peer_case_insensitive_raises(conn: sqlite3.Connection) -> None:
    db.create_peer(conn, 'Cairn')
    with pytest.raises(sqlite3.IntegrityError):
        db.create_peer(conn, 'CAIRN')


def test_get_peer_by_name_returns_row(conn: sqlite3.Connection) -> None:
    created = db.create_peer(conn, 'cairn')

    row = db.get_peer_by_name(conn, 'cairn')

    assert row is not None
    assert row['id'] == created['id']
    assert row['name'] == 'cairn'


def test_get_peer_by_name_is_case_insensitive(conn: sqlite3.Connection) -> None:
    db.create_peer(conn, 'Cairn')

    assert db.get_peer_by_name(conn, 'cairn') is not None
    assert db.get_peer_by_name(conn, 'CAIRN') is not None
    assert db.get_peer_by_name(conn, 'Cairn') is not None


def test_get_peer_by_name_returns_none_when_missing(conn: sqlite3.Connection) -> None:
    assert db.get_peer_by_name(conn, 'nope') is None


def test_get_peer_by_name_empty_string_returns_none(conn: sqlite3.Connection) -> None:
    db.create_peer(conn, 'cairn')
    assert db.get_peer_by_name(conn, '') is None


def test_list_peers_empty_returns_empty_list(conn: sqlite3.Connection) -> None:
    assert db.list_peers(conn) == []


def test_list_peers_returns_all_peers(conn: sqlite3.Connection) -> None:
    db.create_peer(conn, 'alpha')
    db.create_peer(conn, 'bravo')
    db.create_peer(conn, 'charlie')

    rows = db.list_peers(conn)
    names = [row['name'] for row in rows]

    assert sorted(names) == ['alpha', 'bravo', 'charlie']


# ---------------------------------------------------------------------------
# ensure_peer (get-or-create)
# ---------------------------------------------------------------------------


def test_ensure_peer_creates_when_missing(conn: sqlite3.Connection) -> None:
    assert db.get_peer_by_name(conn, 'fresh') is None

    row = db.ensure_peer(conn, 'fresh')

    assert row['name'] == 'fresh'
    assert row['id'] > 0
    assert db.get_peer_by_name(conn, 'fresh') is not None


def test_ensure_peer_returns_existing(conn: sqlite3.Connection) -> None:
    created = db.create_peer(conn, 'alpha')

    row = db.ensure_peer(conn, 'alpha')

    assert row['id'] == created['id']
    # only one row should exist
    assert len(db.list_peers(conn)) == 1


def test_ensure_peer_is_case_insensitive(conn: sqlite3.Connection) -> None:
    created = db.create_peer(conn, 'Alpha')

    row = db.ensure_peer(conn, 'ALPHA')

    assert row['id'] == created['id']
    assert len(db.list_peers(conn)) == 1


# ---------------------------------------------------------------------------
# item CRUD — create / get / list
# ---------------------------------------------------------------------------


def test_create_item_returns_row_with_defaults(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'first item')

    assert item['id'] > 0
    assert item['peer_id'] == peer['id']
    assert item['title'] == 'first item'
    assert item['content'] == ''
    assert item['priority'] == 1
    assert item['done'] == 0
    assert item['deleted'] == 0
    assert item['done_at'] is None
    assert item['deleted_at'] is None
    assert item['tags'] == '[]'


def test_create_item_persists_explicit_fields(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(
        conn,
        peer['id'],
        'title here',
        content='body here',
        priority=2,
        tags=['defer', '@abc1234'],
    )

    assert item['content'] == 'body here'
    assert item['priority'] == 2
    assert json.loads(item['tags']) == ['defer', '@abc1234']


def test_create_item_default_tags_is_empty_array(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'tagless')

    assert item['tags'] == '[]'


def test_create_item_sets_iso_utc_timestamps(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'body')

    for field in ('created_at', 'updated_at'):
        timestamp = item[field]
        assert len(timestamp) == 20
        assert timestamp.endswith('Z')


def test_create_item_with_invalid_peer_id_raises_fk_error(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        db.create_item(conn, 9999, 'orphan item')


def test_get_item_returns_row(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    created = db.create_item(conn, peer['id'], 'fetch me')

    row = db.get_item(conn, created['id'])

    assert row is not None
    assert row['id'] == created['id']
    assert row['title'] == 'fetch me'
    assert row['peer_id'] == peer['id']


def test_get_item_returns_none_when_missing(conn: sqlite3.Connection) -> None:
    assert db.get_item(conn, 12345) is None


def test_list_items_empty_for_new_peer(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    assert db.list_items(conn, peer['id']) == []


def test_list_items_returns_only_peer_items(conn: sqlite3.Connection) -> None:
    a = db.create_peer(conn, 'alpha')
    b = db.create_peer(conn, 'bravo')
    db.create_item(conn, a['id'], 'alpha-1')
    db.create_item(conn, a['id'], 'alpha-2')
    db.create_item(conn, b['id'], 'bravo-1')

    alpha_items = db.list_items(conn, a['id'])
    bravo_items = db.list_items(conn, b['id'])

    assert {n['title'] for n in alpha_items} == {'alpha-1', 'alpha-2'}
    assert {n['title'] for n in bravo_items} == {'bravo-1'}


def test_list_items_excludes_deleted_by_default(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    keep = db.create_item(conn, peer['id'], 'keep')
    drop = db.create_item(conn, peer['id'], 'drop')

    db.mark_deleted(conn, drop['id'])

    titles = {row['title'] for row in db.list_items(conn, peer['id'])}
    assert titles == {'keep'}
    # sanity: keep still has its id
    assert any(row['id'] == keep['id'] for row in db.list_items(conn, peer['id']))


def test_list_items_include_deleted_returns_all(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    db.create_item(conn, peer['id'], 'keep')
    drop = db.create_item(conn, peer['id'], 'drop')
    db.mark_deleted(conn, drop['id'])

    titles = {row['title'] for row in db.list_items(conn, peer['id'], include_deleted=True)}
    assert titles == {'keep', 'drop'}


# ---------------------------------------------------------------------------
# item CRUD — mark_done / mark_deleted / update_item / delete_item
# ---------------------------------------------------------------------------


def test_mark_done_sets_done_and_deleted(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'finish me')

    after = db.mark_done(conn, item['id'])

    assert after['done'] == 1
    assert after['done_at'] is not None
    assert after['done_at'].endswith('Z')
    assert after['deleted'] == 1
    assert after['deleted_at'] is not None
    assert after['deleted_at'].endswith('Z')
    # updated_at must be touched
    assert after['updated_at'] is not None


def test_mark_deleted_sets_only_deleted(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'soft-deleted')

    after = db.mark_deleted(conn, item['id'])

    assert after['deleted'] == 1
    assert after['deleted_at'] is not None
    assert after['deleted_at'].endswith('Z')
    # done state must NOT change
    assert after['done'] == 0
    assert after['done_at'] is None


def test_update_item_changes_title_and_bumps_updated_at(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'old title')
    original_updated = item['updated_at']

    # ensure the timestamp granularity (seconds) cannot collide
    import time

    time.sleep(1.05)

    after = db.update_item(conn, item['id'], title='new title')

    assert after['title'] == 'new title'
    assert after['updated_at'] != original_updated


def test_update_item_changes_content(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'title', content='before')

    after = db.update_item(conn, item['id'], content='after')

    assert after['content'] == 'after'


def test_update_item_changes_priority(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'title', priority=1)

    after = db.update_item(conn, item['id'], priority=2)

    assert after['priority'] == 2


def test_update_item_changes_tags(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'title')

    after = db.update_item(conn, item['id'], tags=['foo', 'bar'])

    assert json.loads(after['tags']) == ['foo', 'bar']


def test_update_item_rejects_done_kwarg(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'title')

    with pytest.raises(ValueError):
        db.update_item(conn, item['id'], done=1)


def test_update_item_rejects_deleted_kwarg(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'title')

    with pytest.raises(ValueError):
        db.update_item(conn, item['id'], deleted=1)


def test_update_item_rejects_unknown_kwarg(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'title')

    with pytest.raises(ValueError):
        db.update_item(conn, item['id'], not_a_field='nope')


def test_delete_item_removes_row(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'doomed')

    db.delete_item(conn, item['id'])

    assert db.get_item(conn, item['id']) is None


def test_delete_peer_cascades_to_items(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    item = db.create_item(conn, peer['id'], 'will be cascaded')

    conn.execute('DELETE FROM peers WHERE id = ?', (peer['id'],))
    conn.commit()

    assert db.get_item(conn, item['id']) is None


# ---------------------------------------------------------------------------
# search_items
# ---------------------------------------------------------------------------


def test_search_items_finds_title(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    db.create_item(conn, peer['id'], 'remember to file the TPS reports')
    db.create_item(conn, peer['id'], 'unrelated item')

    rows = db.search_items(conn, 'TPS')

    assert len(rows) == 1
    assert 'TPS' in rows[0]['title']


def test_search_items_finds_content(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    db.create_item(conn, peer['id'], 'short title', content='something about TPS reports')
    db.create_item(conn, peer['id'], 'unrelated', content='nope')

    rows = db.search_items(conn, 'TPS')

    assert len(rows) == 1
    assert 'TPS' in rows[0]['content']


def test_search_items_is_case_insensitive(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    db.create_item(conn, peer['id'], 'Remember TPS reports')

    assert len(db.search_items(conn, 'tps')) == 1
    assert len(db.search_items(conn, 'REMEMBER')) == 1


def test_search_items_empty_query_returns_empty(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    db.create_item(conn, peer['id'], 'something')

    assert db.search_items(conn, '') == []


def test_search_items_no_matches_returns_empty(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    db.create_item(conn, peer['id'], 'something')

    assert db.search_items(conn, 'no-such-string-anywhere') == []


def test_search_items_excludes_deleted_by_default(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    keep = db.create_item(conn, peer['id'], 'keep TPS')
    drop = db.create_item(conn, peer['id'], 'drop TPS')
    db.mark_deleted(conn, drop['id'])

    rows = db.search_items(conn, 'TPS')
    assert len(rows) == 1
    assert rows[0]['id'] == keep['id']


def test_search_items_include_deleted_returns_all(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    db.create_item(conn, peer['id'], 'keep TPS')
    drop = db.create_item(conn, peer['id'], 'drop TPS')
    db.mark_deleted(conn, drop['id'])

    rows = db.search_items(conn, 'TPS', include_deleted=True)
    assert len(rows) == 2


def test_search_items_handles_unicode(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    db.create_item(conn, peer['id'], 'café and ☕ items')

    rows = db.search_items(conn, 'café')
    assert len(rows) == 1


def test_mark_done_raises_for_missing_item(conn: sqlite3.Connection) -> None:
    with pytest.raises(LookupError):
        db.mark_done(conn, 99999)


def test_mark_deleted_raises_for_missing_item(conn: sqlite3.Connection) -> None:
    with pytest.raises(LookupError):
        db.mark_deleted(conn, 99999)


def test_search_items_percent_in_query_matches_literally(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    db.create_item(conn, peer['id'], title='100% done')
    db.create_item(conn, peer['id'], title='something else')
    results = db.search_items(conn, '100%')
    assert len(results) == 1
    assert results[0]['title'] == '100% done'


def test_search_items_underscore_in_query_matches_literally(conn: sqlite3.Connection) -> None:
    peer = db.create_peer(conn, 'cairn')
    db.create_item(conn, peer['id'], title='some_thing')
    db.create_item(conn, peer['id'], title='something')
    results = db.search_items(conn, 'some_thing')
    assert len(results) == 1
    assert results[0]['title'] == 'some_thing'


def test_unicode_peer_name_and_item_body_round_trip(conn: sqlite3.Connection) -> None:
    peer = db.ensure_peer(conn, 'résumé')
    item = db.create_item(conn, peer['id'], title='notes — café ☕')
    fetched = db.get_item(conn, item['id'])
    assert fetched is not None
    assert fetched['title'] == 'notes — café ☕'
    assert db.get_peer_by_name(conn, 'résumé') is not None
