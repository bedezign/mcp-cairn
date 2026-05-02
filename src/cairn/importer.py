"""Parse todo.md and bulk-insert into cairn SQLite DB."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from cairn import db

_NOTE_RE = re.compile(r'^\[(\d{2}/\d{2}/\d{4} \d{2}:\d{2})\]\s+(.*)')
_TAG_DEFER_SHA_RE = re.compile(r'^\[defer @([0-9a-f]+)\]\s*')
_TAG_DEFER_RE = re.compile(r'^\[defer\]\s*')
_TAG_ANY_RE = re.compile(r'^\[([^\]]+)\]\s*')


@dataclass
class ParsedItem:
    created_at: str
    title: str
    tags: list[str] = field(default_factory=list)


@dataclass
class ParsedPeer:
    name: str
    items: list[ParsedItem] = field(default_factory=list)


@dataclass
class ImportResult:
    peers_created: int
    items_imported: int
    empty_sections_skipped: int
    warnings: list[str] = field(default_factory=list)


def _parse_timestamp(ts: str) -> str:
    naive = datetime.strptime(ts, '%d/%m/%Y %H:%M')
    utc = naive.replace(tzinfo=UTC)
    return utc.strftime('%Y-%m-%dT%H:%M:%SZ')


def _extract_tags(body: str, extract: bool, warnings: list[str]) -> tuple[str, list[str]]:
    if not extract:
        return body, []

    m = _TAG_DEFER_SHA_RE.match(body)
    if m:
        return body[m.end() :], ['defer', f'@{m.group(1)}']

    m = _TAG_DEFER_RE.match(body)
    if m:
        return body[m.end() :], ['defer']

    m = _TAG_ANY_RE.match(body)
    if m:
        warnings.append(f'Unrecognised tag at body start: [{m.group(1)}] — preserved verbatim')

    return body, []


def parse_todo_md(path: Path, extract_tags: bool = True) -> tuple[list[ParsedPeer], list[str]]:
    if not path.exists():
        raise FileNotFoundError(f'todo.md not found: {path}')

    lines = path.read_text(encoding='utf-8').splitlines()
    warnings: list[str] = []
    peers: list[ParsedPeer] = []
    current: ParsedPeer | None = None

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        if stripped.startswith('# '):
            if current is not None:
                peers.append(current)
            current = ParsedPeer(name=stripped[2:].strip())
            continue

        if stripped.startswith('- [') and current is not None:
            m = _NOTE_RE.match(stripped[2:])
            if m:
                ts_str, body = m.group(1), m.group(2)
                try:
                    created_at = _parse_timestamp(ts_str)
                except ValueError:
                    warnings.append(f'Failed to parse timestamp: {ts_str!r} — line skipped')
                    continue
                body, tags = _extract_tags(body, extract_tags, warnings)
                current.items.append(ParsedItem(created_at=created_at, title=body, tags=tags))

    if current is not None:
        peers.append(current)

    return peers, warnings


def import_all(
    conn: sqlite3.Connection,
    peers: list[ParsedPeer],
) -> ImportResult:
    peers_created = 0
    items_imported = 0
    empty_sections_skipped = 0

    for peer in peers:
        if not peer.items:
            empty_sections_skipped += 1
            continue

        row = db.get_peer_by_name(conn, peer.name)
        if row is None:
            row = db.create_peer(conn, peer.name)
            peers_created += 1
        peer_id = row['id']

        existing = {
            (r['created_at'], r['title'])
            for r in db.list_items(conn, peer_id, include_deleted=True)
        }

        for item in peer.items:
            if (item.created_at, item.title) in existing:
                continue
            db.create_item(
                conn,
                peer_id,
                item.title,
                tags=item.tags or None,
                created_at=item.created_at,
            )
            items_imported += 1

    return ImportResult(
        peers_created=peers_created,
        items_imported=items_imported,
        empty_sections_skipped=empty_sections_skipped,
    )
