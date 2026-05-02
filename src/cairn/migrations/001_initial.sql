CREATE TABLE IF NOT EXISTS schema_migrations (
    version    TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE peers (
    id         INTEGER PRIMARY KEY,
    name       TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    created_at TEXT    NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE items (
    id         INTEGER PRIMARY KEY,
    peer_id    INTEGER NOT NULL REFERENCES peers(id) ON DELETE CASCADE,
    title      TEXT    NOT NULL,
    content    TEXT    NOT NULL DEFAULT '',
    priority   INTEGER NOT NULL DEFAULT 1,
    created_at TEXT    NOT NULL,
    updated_at TEXT    NOT NULL,
    done       INTEGER NOT NULL DEFAULT 0,
    done_at    TEXT,
    deleted    INTEGER NOT NULL DEFAULT 0,
    deleted_at TEXT,
    tags       TEXT    NOT NULL DEFAULT '[]'
);

CREATE INDEX items_peer_idx    ON items(peer_id);
CREATE INDEX items_created_idx ON items(created_at);
CREATE INDEX items_deleted_idx ON items(deleted);
