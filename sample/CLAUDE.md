# cairn

cairn is the note-capture and triage system for Claude Code sessions. It replaces `todo.md`, `/note`, `/read-notes`, and `defer.sh` with MCP-backed storage.

MCP server is registered as `cairn-mcp` and must be running (registered with `claude mcp add --scope user --transport stdio cairn-mcp -- cairn-mcp`).

## Project naming

Derived from cwd: strip a trailing `/repository` segment, take the basename, replace `_` with `-`.
Example: `/work/acme/my-app/repository` → `my-app`.

## Quick note capture

- `/note <text>` → calls `cairn_add_note(project=<derived>, body=<text>)`, reports the returned id.
- `/note` with no arguments → calls `cairn_list_notes(project=<derived>)` and prints the current project's notes.

## Triage

`/read-notes` → fetches notes via `cairn_list_notes(project=<derived>)`, walks through classify / clarify / confirm, appends promoted items as `- [ ]` tasks in `~/.claude/projects/<slug>/TODO.md`, and deletes promoted notes via `cairn_delete_note(id)`. Skipped notes remain in cairn.

## Commit pipeline

The commit pipeline's `defer.sh` calls `cairn-defer` (a thin CLI that writes directly to SQLite). Project is derived from cwd; sha comes from the commit. No changes needed to existing `/commit` usage — deferrals land in cairn automatically under the `defer` tag.

## MCP tools

Call these directly when the slash commands don't fit the situation:

- `cairn_add_note(project, body)` — capture a note
- `cairn_add_defer(project, body, sha='')` — capture a defer-tagged note (commit pipeline use)
- `cairn_list_notes(project='')` — list notes; omit project for all projects
- `cairn_delete_note(id)` — hard-delete a note by id
- `cairn_search(query, project='')` — search note bodies
- `cairn_list_projects()` — list all projects with note counts
