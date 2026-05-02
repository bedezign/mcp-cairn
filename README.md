# cairn

Local notes and todo capture for Claude Code sessions. SQLite source of truth.

Replaces the `todo.md` / `/note` / `/read-notes` / `defer.sh` workflow with a proper
database and a web UI.

## Install

```sh
uv tool install cairn
```

This provides three entry points:

| Command | Purpose |
|---|---|
| `cairn` | CLI — `cairn import` to migrate from `todo.md` |
| `cairn-mcp` | MCP server — spawned per Claude session |
| `cairn-defer` | Commit-pipeline integration — thin `defer.sh` replacement |

## MCP registration

Register the MCP server once; Claude Code spawns it automatically per session:

```sh
claude mcp add --scope user --transport stdio cairn-mcp -- cairn-mcp
```

Verify:

```sh
claude mcp list
```

## Sample slash commands

Copy the bundled command files into your Claude commands directory:

```sh
cp sample/.claude/commands/note.md ~/.claude/commands/
cp sample/.claude/commands/read-notes.md ~/.claude/commands/
```

Then copy `sample/CLAUDE.md` (or its contents) into your project's `CLAUDE.md` so
sessions know to use cairn for notes and deferrals.

## Migrate from todo.md

```sh
cairn import ~/.claude/todo.md
```

The importer reads `# heading` sections as projects and `- [DD/MM/YYYY HH:MM] body`
lines as notes. `[defer]` and `[defer @sha]` tags are extracted automatically
(you are prompted to confirm).

## Data

Default database: `~/.local/share/cairn/cairn.db`

Override at runtime:

```sh
export CAIRN_DB=/path/to/cairn.db
# or
cairn --db /path/to/cairn.db import ...
```

## Web UI

```sh
uv run cairn serve
```

Opens `http://localhost:8000` — project columns, inline edit, drag-to-reorder,
tag filtering, full-text search. *(Web UI not yet implemented.)*

## MCP tools

Available once the MCP server is registered:

| Tool | Description |
|---|---|
| `cairn_add_note(project, body)` | Capture a note |
| `cairn_add_defer(project, body, sha?)` | Capture a commit-pipeline deferral |
| `cairn_list_notes(project?)` | List notes, optionally filtered |
| `cairn_delete_note(id)` | Delete a note by id |
| `cairn_search(query, project?)` | Substring search across note bodies |
| `cairn_list_projects()` | List all projects with note counts |

Project names are matched case-insensitively and created on first use.

## Project naming convention

cairn derives the project name from the current working directory: strip a trailing
`/repository` segment, take the basename, replace `_` with `-`.

Example: `/work/acme/my-app/repository` → `my-app`

The sample slash commands and `CLAUDE.md` fragment apply this rule automatically.
