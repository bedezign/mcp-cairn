# cairn — project brief

## Goal

Local app to capture and manage per-project engineering notes/todos.
SQLite is the source of truth. Replaces the todo.md / /note slash-command flow,
including the defer.sh commit-pipeline writes and the /read-notes triage workflow.

## Data model

- **project**: id, name, created_at, sort_order
- **note**: id, project_id, body (text, multi-line), created_at (UTC ISO; rendered
  DD/MM/YYYY HH:MM local), tags (json array — e.g. ["defer"], ["defer", "@sha"])
- Notes are deleted when done — no completion state in v1.

## Stack

- Python 3.12, FastAPI, SQLite, uvicorn
- Frontend: htmx + Sortable.js (both CDN), server-rendered HTML — no build pipeline
- Single-user, localhost only, no auth
- pyproject.toml, absolute imports, single quotes, PEP-compliant
- Schema migrations: alembic or hand-rolled versioned SQL

## Interfaces

### 1. MCP server (stdio — Claude Code interface)

Spawned per Claude session by the MCP harness. Talks to SQLite directly; no running
daemon required. Replaces all three todo.md flows:

| Tool | Replaces |
|---|---|
| cairn_add_note(project, body, tags?) | /note slash command |
| cairn_add_defer(project, body, sha?) | defer.sh commit-pipeline writes |
| cairn_list_notes(project?, tags?) | /read-notes triage |
| cairn_delete_note(id) | delete-on-done |
| cairn_search(query) | — |
| cairn_list_projects() | — |

Project name matched case-insensitively; created on first use.

### 2. HTTP server (web UI)

FastAPI + uvicorn. Serves htmx partials and the full web UI. Default port
configurable; opens browser on start (--no-browser to suppress).

Default DB: ~/.local/share/cairn/cairn.db (overridable via --db flag or CAIRN_DB env var).

## Web UI (v1)

- Project columns (kanban-ish) or grouped list
- Inline edit of note body; add note (timestamp auto); delete note
- Drag-to-reorder notes and projects (Sortable.js)
- Move note between projects; add / rename / delete project
- Filter by tag; filter by project; search across all bodies

## Claude Code integration

- MCP server registered in ~/.claude/settings.json (stdio transport)
- sample/.claude/commands/note.md in repo — Claude command that invokes
  cairn_add_note via MCP; install under ~/.claude/commands/

## Migration

cairn import path/to/todo.md — one-shot importer:

- "# heading" lines become projects
- "- [DD/MM/YYYY HH:MM] body" lines become notes (body may span lines)
- Inline tags [defer] and [defer @sha] extracted to tags array; prompts user
  whether to extract (default: yes)

## Non-goals (v1)

- Full notes CLI (cairn note ...) — out of scope; `cairn-defer` is the only CLI entry point (bash integration for defer.sh)
- Spool file — not needed (MCP is stdio/direct, no daemon dependency)
- Export (cairn export --format md) — v1.1
- Sync, multi-user, auth, mobile, completion/done state

## Deliverables

- uv run cairn serve — web UI + HTTP API
- MCP server entry point (registered via claude mcp add)
- sample/.claude/commands/note.md — ready-to-install Claude command
- cairn import — migration tool
- Tests: importer (fixture round-trip), API endpoints, MCP tools
- README: install, MCP registration, import instructions
