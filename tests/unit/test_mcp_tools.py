"""Unit tests for cairn MCP tool-logic functions."""

from __future__ import annotations

import json
import sqlite3

import pytest

from cairn import db, mcp_server

# ---------------------------------------------------------------------------
# cairn_add_note
# ---------------------------------------------------------------------------


def test_add_note_stores_in_existing_peer(conn: sqlite3.Connection) -> None:
    db.create_peer(conn, 'alpha')

    result = mcp_server.cairn_add_note(conn, project='alpha', body='first note')

    assert result['project'] == 'alpha'
    assert result['body'] == 'first note'
    assert isinstance(result['id'], int) and result['id'] > 0


def test_add_note_creates_peer_if_missing(conn: sqlite3.Connection) -> None:
    assert db.get_peer_by_name(conn, 'fresh') is None

    mcp_server.cairn_add_note(conn, project='fresh', body='hello')

    assert db.get_peer_by_name(conn, 'fresh') is not None


def test_add_note_stores_body_in_title_column(conn: sqlite3.Connection) -> None:
    result = mcp_server.cairn_add_note(conn, project='alpha', body='body in title')

    row = db.get_item(conn, result['id'])
    assert row is not None
    assert row['title'] == 'body in title'
    assert row['content'] == ''


def test_add_note_missing_project_raises_type_error(conn: sqlite3.Connection) -> None:
    with pytest.raises(TypeError):
        mcp_server.cairn_add_note(conn, body='no project given')  # type: ignore[call-arg]


def test_add_note_missing_body_raises_type_error(conn: sqlite3.Connection) -> None:
    with pytest.raises(TypeError):
        mcp_server.cairn_add_note(conn, project='alpha')  # type: ignore[call-arg]


def test_add_note_case_insensitive_peer_match(conn: sqlite3.Connection) -> None:
    db.create_peer(conn, 'Alpha')

    result = mcp_server.cairn_add_note(conn, project='ALPHA', body='caps')

    # No second peer should be created — case-insensitive match
    peers = db.list_peers(conn)
    assert len(peers) == 1
    assert result['id'] > 0


# ---------------------------------------------------------------------------
# cairn_add_defer
# ---------------------------------------------------------------------------


def test_add_defer_with_sha_stores_tag(conn: sqlite3.Connection) -> None:
    result = mcp_server.cairn_add_defer(conn, project='alpha', body='fix the bug', sha='abc1234')

    row = db.get_item(conn, result['id'])
    assert row is not None
    assert row['title'] == 'fix the bug'
    assert result['body'] == 'fix the bug'
    tags = json.loads(row['tags'])
    assert 'defer' in tags
    assert '@abc1234' in tags


def test_add_defer_no_sha_stores_defer_tag_only(conn: sqlite3.Connection) -> None:
    result = mcp_server.cairn_add_defer(conn, project='alpha', body='no sha')

    row = db.get_item(conn, result['id'])
    assert row is not None
    assert row['title'] == 'no sha'
    tags = json.loads(row['tags'])
    assert tags == ['defer']


def test_add_defer_creates_peer_if_missing(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_defer(conn, project='newproj', body='b', sha='deadbeef')

    assert db.get_peer_by_name(conn, 'newproj') is not None


# ---------------------------------------------------------------------------
# cairn_list_notes
# ---------------------------------------------------------------------------


def test_list_notes_with_project_returns_only_that_projects(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_note(conn, project='alpha', body='a1')
    mcp_server.cairn_add_note(conn, project='alpha', body='a2')
    mcp_server.cairn_add_note(conn, project='bravo', body='b1')

    results = mcp_server.cairn_list_notes(conn, project='alpha')

    bodies = {r['body'] for r in results}
    assert bodies == {'a1', 'a2'}
    assert all(r['project'] == 'alpha' for r in results)


def test_list_notes_no_project_returns_all(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_note(conn, project='alpha', body='a1')
    mcp_server.cairn_add_note(conn, project='bravo', body='b1')
    mcp_server.cairn_add_note(conn, project='charlie', body='c1')

    results = mcp_server.cairn_list_notes(conn)

    bodies = {r['body'] for r in results}
    assert bodies == {'a1', 'b1', 'c1'}
    projects = {r['project'] for r in results}
    assert projects == {'alpha', 'bravo', 'charlie'}


def test_list_notes_nonexistent_project_returns_empty(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_note(conn, project='alpha', body='a1')

    results = mcp_server.cairn_list_notes(conn, project='ghost')

    assert results == []


def test_list_notes_empty_db_returns_empty(conn: sqlite3.Connection) -> None:
    assert mcp_server.cairn_list_notes(conn) == []


def test_list_notes_excludes_deleted(conn: sqlite3.Connection) -> None:
    keep = mcp_server.cairn_add_note(conn, project='alpha', body='keep')
    drop = mcp_server.cairn_add_note(conn, project='alpha', body='drop')
    db.mark_deleted(conn, drop['id'])

    results = mcp_server.cairn_list_notes(conn, project='alpha')

    ids = {r['id'] for r in results}
    assert ids == {keep['id']}


def test_list_notes_excludes_deleted_in_all_projects_query(conn: sqlite3.Connection) -> None:
    keep = mcp_server.cairn_add_note(conn, project='alpha', body='keep')
    drop = mcp_server.cairn_add_note(conn, project='bravo', body='drop')
    db.mark_deleted(conn, drop['id'])

    results = mcp_server.cairn_list_notes(conn)

    ids = {r['id'] for r in results}
    assert ids == {keep['id']}


def test_list_notes_includes_created_at(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_note(conn, project='alpha', body='a1')

    results = mcp_server.cairn_list_notes(conn, project='alpha')

    assert len(results) == 1
    created = results[0]['created_at']
    assert isinstance(created, str)
    assert created.endswith('Z')
    assert len(created) == 20


def test_list_notes_project_filter_case_insensitive(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_note(conn, project='Alpha', body='a1')

    results = mcp_server.cairn_list_notes(conn, project='ALPHA')

    assert len(results) == 1


# ---------------------------------------------------------------------------
# cairn_delete_note
# ---------------------------------------------------------------------------


def test_delete_note_soft_deletes_existing(conn: sqlite3.Connection) -> None:
    created = mcp_server.cairn_add_note(conn, project='alpha', body='doomed')

    result = mcp_server.cairn_delete_note(conn, id=created['id'])

    assert result == {'deleted': created['id']}
    # Soft-delete: row still exists in DB but is excluded from list results.
    remaining = mcp_server.cairn_list_notes(conn, project='alpha')
    assert all(r['id'] != created['id'] for r in remaining)


def test_delete_note_nonexistent_id_raises_lookup_error(conn: sqlite3.Connection) -> None:
    with pytest.raises(LookupError):
        mcp_server.cairn_delete_note(conn, id=99999)


# ---------------------------------------------------------------------------
# cairn_search
# ---------------------------------------------------------------------------


def test_search_returns_matching(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_note(conn, project='alpha', body='remember TPS reports')
    mcp_server.cairn_add_note(conn, project='alpha', body='unrelated')

    results = mcp_server.cairn_search(conn, query='TPS')

    assert len(results) == 1
    assert 'TPS' in results[0]['body']
    assert results[0]['project'] == 'alpha'


def test_search_no_match_returns_empty(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_note(conn, project='alpha', body='something')

    assert mcp_server.cairn_search(conn, query='no-such-string') == []


def test_search_empty_query_returns_empty(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_note(conn, project='alpha', body='anything')

    assert mcp_server.cairn_search(conn, query='') == []


def test_search_filters_by_project(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_note(conn, project='alpha', body='shared TPS report')
    mcp_server.cairn_add_note(conn, project='bravo', body='shared TPS report')

    results = mcp_server.cairn_search(conn, query='TPS', project='alpha')

    assert len(results) == 1
    assert results[0]['project'] == 'alpha'


def test_search_unknown_project_filter_returns_empty(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_note(conn, project='alpha', body='match TPS')

    results = mcp_server.cairn_search(conn, query='TPS', project='ghost')

    assert results == []


def test_search_project_filter_case_insensitive(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_note(conn, project='Alpha', body='match TPS')

    results = mcp_server.cairn_search(conn, query='TPS', project='ALPHA')

    assert len(results) == 1


def test_search_excludes_deleted(conn: sqlite3.Connection) -> None:
    keep = mcp_server.cairn_add_note(conn, project='alpha', body='keep TPS')
    drop = mcp_server.cairn_add_note(conn, project='alpha', body='drop TPS')
    db.mark_deleted(conn, drop['id'])

    results = mcp_server.cairn_search(conn, query='TPS')

    ids = {r['id'] for r in results}
    assert ids == {keep['id']}


# ---------------------------------------------------------------------------
# cairn_list_projects
# ---------------------------------------------------------------------------


def test_list_projects_empty_returns_empty(conn: sqlite3.Connection) -> None:
    assert mcp_server.cairn_list_projects(conn) == []


def test_list_projects_returns_all_with_counts(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_note(conn, project='alpha', body='a1')
    mcp_server.cairn_add_note(conn, project='alpha', body='a2')
    mcp_server.cairn_add_note(conn, project='bravo', body='b1')

    results = mcp_server.cairn_list_projects(conn)

    by_name = {r['name']: r['item_count'] for r in results}
    assert by_name == {'alpha': 2, 'bravo': 1}


def test_list_projects_count_excludes_deleted(conn: sqlite3.Connection) -> None:
    mcp_server.cairn_add_note(conn, project='alpha', body='keep')
    drop = mcp_server.cairn_add_note(conn, project='alpha', body='drop')
    db.mark_deleted(conn, drop['id'])

    results = mcp_server.cairn_list_projects(conn)

    by_name = {r['name']: r['item_count'] for r in results}
    assert by_name == {'alpha': 1}


def test_list_projects_includes_empty_projects(conn: sqlite3.Connection) -> None:
    db.create_peer(conn, 'orphan')

    results = mcp_server.cairn_list_projects(conn)

    by_name = {r['name']: r['item_count'] for r in results}
    assert by_name == {'orphan': 0}


def test_unicode_in_project_and_body(conn: sqlite3.Connection) -> None:
    result = mcp_server.cairn_add_note(conn, project='résumé', body='café ☕ note')
    assert result['project'] == 'résumé'
    assert result['body'] == 'café ☕ note'
    notes = mcp_server.cairn_list_notes(conn, project='résumé')
    assert len(notes) == 1
    assert notes[0]['body'] == 'café ☕ note'


def test_add_note_empty_body_stores_empty_string(conn: sqlite3.Connection) -> None:
    result = mcp_server.cairn_add_note(conn, project='test', body='')
    assert result['body'] == ''
