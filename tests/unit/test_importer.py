"""Unit tests for the todo.md importer."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest

from cairn import db, importer
from cairn.importer import ParsedItem, ParsedPeer, import_all, parse_todo_md

FIXTURE = Path(__file__).resolve().parent.parent / 'fixtures' / 'canonical_todo_md_snapshot.md'

# ---------------------------------------------------------------------------
# parse_todo_md — basic parsing
# ---------------------------------------------------------------------------


def test_parse_empty_file_returns_no_peers(tmp_path: Path) -> None:
    empty = tmp_path / 'empty.md'
    empty.write_text('')
    peers, warnings = parse_todo_md(empty)
    assert peers == []
    assert warnings == []


def test_parse_heading_only_creates_peer_with_no_items(tmp_path: Path) -> None:
    f = tmp_path / 'todo.md'
    f.write_text('# my-project\n')
    peers, _ = parse_todo_md(f)
    assert len(peers) == 1
    assert peers[0].name == 'my-project'
    assert peers[0].items == []


def test_parse_note_under_peer(tmp_path: Path) -> None:
    f = tmp_path / 'todo.md'
    f.write_text('# alpha\n- [01/05/2026 10:00] do the thing\n')
    peers, _ = parse_todo_md(f)
    assert len(peers) == 1
    assert len(peers[0].items) == 1
    assert peers[0].items[0].title == 'do the thing'


def test_parse_multiple_peers(tmp_path: Path) -> None:
    f = tmp_path / 'todo.md'
    f.write_text('# alpha\n- [01/05/2026 10:00] item a\n\n# bravo\n- [02/05/2026 11:00] item b\n')
    peers, _ = parse_todo_md(f)
    assert len(peers) == 2
    assert peers[0].name == 'alpha'
    assert peers[1].name == 'bravo'


def test_parse_blank_lines_within_section_ignored(tmp_path: Path) -> None:
    f = tmp_path / 'todo.md'
    f.write_text('# alpha\n- [01/05/2026 10:00] first\n\n- [01/05/2026 11:00] second\n')
    peers, _ = parse_todo_md(f)
    assert len(peers[0].items) == 2


def test_parse_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        parse_todo_md(tmp_path / 'does_not_exist.md')


# ---------------------------------------------------------------------------
# parse_todo_md — timestamps
# ---------------------------------------------------------------------------


def test_parse_timestamp_is_iso_utc_format(tmp_path: Path) -> None:
    f = tmp_path / 'todo.md'
    f.write_text('# p\n- [15/04/2026 11:18] something\n')
    peers, _ = parse_todo_md(f)
    ts = peers[0].items[0].created_at
    assert re.match(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$', ts), f'bad format: {ts!r}'


def test_parse_invalid_timestamp_skipped_with_warning(tmp_path: Path) -> None:
    f = tmp_path / 'todo.md'
    f.write_text('# p\n- [99/99/9999 99:99] bad timestamp\n- [01/05/2026 10:00] good\n')
    peers, warnings = parse_todo_md(f)
    assert len(peers[0].items) == 1
    assert peers[0].items[0].title == 'good'
    assert any('99/99/9999' in w for w in warnings)


# ---------------------------------------------------------------------------
# parse_todo_md — tag extraction
# ---------------------------------------------------------------------------


def test_parse_defer_sha_tag_extracted(tmp_path: Path) -> None:
    f = tmp_path / 'todo.md'
    f.write_text('# p\n- [01/05/2026 10:00] [defer @abc1234] the body\n')
    peers, _ = parse_todo_md(f)
    item = peers[0].items[0]
    assert item.tags == ['defer', '@abc1234']
    assert item.title == 'the body'


def test_parse_defer_tag_extracted(tmp_path: Path) -> None:
    f = tmp_path / 'todo.md'
    f.write_text('# p\n- [01/05/2026 10:00] [defer] the body\n')
    peers, _ = parse_todo_md(f)
    item = peers[0].items[0]
    assert item.tags == ['defer']
    assert item.title == 'the body'


def test_parse_unrecognised_tag_preserved_verbatim_with_warning(tmp_path: Path) -> None:
    f = tmp_path / 'todo.md'
    f.write_text('# p\n- [01/05/2026 10:00] [priority:high] the body\n')
    peers, warnings = parse_todo_md(f)
    item = peers[0].items[0]
    assert item.tags == []
    assert '[priority:high]' in item.title
    assert any('priority:high' in w for w in warnings)


def test_parse_no_tags_when_extract_false(tmp_path: Path) -> None:
    f = tmp_path / 'todo.md'
    f.write_text('# p\n- [01/05/2026 10:00] [defer] the body\n')
    peers, _ = parse_todo_md(f, extract_tags=False)
    item = peers[0].items[0]
    assert item.tags == []
    assert '[defer]' in item.title


# ---------------------------------------------------------------------------
# import_all
# ---------------------------------------------------------------------------


def test_import_all_creates_peers_and_items(conn: sqlite3.Connection) -> None:
    peers = [
        ParsedPeer('alpha', [ParsedItem('2026-05-01T10:00:00Z', 'do something')]),
        ParsedPeer('bravo', [ParsedItem('2026-05-01T11:00:00Z', 'do another thing')]),
    ]
    result = import_all(conn, peers)
    assert result.peers_created == 2
    assert result.items_imported == 2
    assert db.get_peer_by_name(conn, 'alpha') is not None
    assert db.get_peer_by_name(conn, 'bravo') is not None


def test_import_all_skips_empty_sections(conn: sqlite3.Connection) -> None:
    peers = [
        ParsedPeer('active', [ParsedItem('2026-05-01T10:00:00Z', 'something')]),
        ParsedPeer('empty-section', []),
        ParsedPeer('also-empty', []),
    ]
    result = import_all(conn, peers)
    assert result.empty_sections_skipped == 2
    assert db.get_peer_by_name(conn, 'empty-section') is None
    assert db.get_peer_by_name(conn, 'also-empty') is None


def test_import_all_is_idempotent(conn: sqlite3.Connection) -> None:
    peers = [ParsedPeer('alpha', [ParsedItem('2026-05-01T10:00:00Z', 'do something')])]
    first = import_all(conn, peers)
    second = import_all(conn, peers)
    assert first.items_imported == 1
    assert second.items_imported == 0  # already exists, not duplicated
    peer = db.get_peer_by_name(conn, 'alpha')
    assert peer is not None
    assert len(db.list_items(conn, peer['id'])) == 1


def test_import_all_preserves_created_at(conn: sqlite3.Connection) -> None:
    ts = '2026-04-15T09:18:00Z'
    peers = [ParsedPeer('p', [ParsedItem(ts, 'my item')])]
    import_all(conn, peers)
    peer = db.get_peer_by_name(conn, 'p')
    assert peer is not None
    items = db.list_items(conn, peer['id'])
    assert items[0]['created_at'] == ts


def test_import_all_tags_land_in_db(conn: sqlite3.Connection) -> None:
    import json

    peers = [
        ParsedPeer(
            'p', [ParsedItem('2026-05-01T10:00:00Z', 'deferred', tags=['defer', '@abc1234'])]
        )
    ]
    import_all(conn, peers)
    peer = db.get_peer_by_name(conn, 'p')
    assert peer is not None
    items = db.list_items(conn, peer['id'])
    assert json.loads(items[0]['tags']) == ['defer', '@abc1234']


def test_import_all_reuses_existing_peer(conn: sqlite3.Connection) -> None:
    db.create_peer(conn, 'alpha')
    peers = [ParsedPeer('alpha', [ParsedItem('2026-05-01T10:00:00Z', 'new item')])]
    result = import_all(conn, peers)
    assert result.peers_created == 0
    assert result.items_imported == 1


# ---------------------------------------------------------------------------
# contract tests — canonical fixture
# ---------------------------------------------------------------------------

_NOTE_LINE = re.compile(r'^- \[\d{2}/\d{2}/\d{4} \d{2}:\d{2}\]')


def test_canonical_fixture_note_line_count_matches_parsed_count() -> None:
    raw_lines = FIXTURE.read_text().splitlines()
    raw_note_count = sum(1 for line in raw_lines if _NOTE_LINE.match(line.strip()))

    peers, _ = parse_todo_md(FIXTURE)
    parsed_count = sum(len(p.items) for p in peers)

    assert parsed_count == raw_note_count


def test_canonical_fixture_all_expected_peers_present() -> None:
    peers, _ = parse_todo_md(FIXTURE)
    names = {p.name for p in peers if p.items}
    assert names == {
        'claude-peers',
        'dot-claude',
        'claude-collective',
        'nephoscope',
        'agora-collective',
    }


def test_canonical_fixture_empty_sections_identified() -> None:
    peers, _ = parse_todo_md(FIXTURE)
    empty = {p.name for p in peers if not p.items}
    assert 'secrets-concierge' in empty
    assert 'codeatlas' in empty


def test_canonical_fixture_defer_tags_extracted() -> None:
    peers, _ = parse_todo_md(FIXTURE)
    by_name = {p.name: p for p in peers}

    nephoscope_items = by_name['nephoscope'].items
    # [defer @8cb5ccf] on first item
    assert nephoscope_items[0].tags == ['defer', '@8cb5ccf']
    # [defer] on third item
    assert nephoscope_items[2].tags == ['defer']

    agora_items = by_name['agora-collective'].items
    assert agora_items[0].tags == ['defer', '@df02dcf']
    assert agora_items[1].tags == ['defer', '@df02dcf']


def test_canonical_fixture_round_trip_into_db(conn: sqlite3.Connection) -> None:
    peers, warnings = parse_todo_md(FIXTURE)
    result = import_all(conn, peers)

    assert result.peers_created == 5
    assert result.items_imported == 16
    assert result.empty_sections_skipped == 2
    assert warnings == []


def test_parse_timestamp_value_is_utc_not_shifted() -> None:
    result = importer._parse_timestamp('01/05/2026 10:00')
    assert result == '2026-05-01T10:00:00Z'


def test_unicode_in_peer_name_and_body(tmp_path: Path) -> None:
    f = tmp_path / 'todo.md'
    f.write_text('# café-project\n- [01/05/2026 10:00] résumé note ☕\n', encoding='utf-8')
    peers, warnings = parse_todo_md(f)
    assert len(peers) == 1
    assert peers[0].name == 'café-project'
    assert peers[0].items[0].title == 'résumé note ☕'
    assert not warnings
