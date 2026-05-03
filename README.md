<p align="center"><img src="docs/images/logo.svg" width="128" alt="cairn" /></p>
<h1 align="center">cairn</h1>
<p align="center"><em>A local SQLite-backed note and task store with an MCP server and web UI that lets AI coding assistants and their humans capture, query, and triage project-scoped notes and deferrals through a single structured interface.</em></p>

## Why

Notes captured during a Claude Code session need to go somewhere. A plain text file works until you have more than one project, want to search across them, or need a commit pipeline to append without stepping on edits already in the buffer. cairn replaces the text file with SQLite and exposes it through the MCP interface Claude Code already speaks.

Same workflow: jot a note, triage later. Just structured.

## Install

```sh
pip install git+https://github.com/bedezign/mcp-cairn
```

Three entry points:

| Command | Purpose |
|---|---|
| `cairn` | CLI — `cairn import` to migrate from a flat `todo.md` |
| `cairn-mcp` | MCP server — spawned by Claude Code per session |
| `cairn-defer` | Commit-pipeline integration — writes a deferral note to SQLite |

## MCP registration

Register once; Claude Code spawns the server automatically for each session:

```sh
claude mcp add --scope user --transport stdio cairn-mcp -- cairn-mcp
```

Verify:

```sh
claude mcp list
```

## MCP tools

| Tool | What it does |
|---|---|
| `cairn_add_note(project, body)` | Capture a note |
| `cairn_add_defer(project, body, sha?)` | Capture a commit-pipeline deferral, optionally tied to a commit SHA |
| `cairn_list_notes(project?)` | List notes, optionally scoped to one project |
| `cairn_delete_note(id)` | Delete a note by id |
| `cairn_search(query, project?)` | Substring search across note bodies |
| `cairn_list_projects()` | List all projects with note counts |

Project names are matched case-insensitively and created on first use.

## Slash commands

cairn works best with two Claude slash commands. Create the files below in `~/.claude/commands/` and they're available in every session.

**`~/.claude/commands/note.md`** — captures a note for the current project:

```markdown
---
description: Capture a note in cairn for the current project
---
Capture the following note via the cairn MCP server.

Project: derive from the current working directory's basename (strip a trailing `/repository` segment if present).
Body: "$ARGUMENTS"

Call `cairn_add_note(project=<derived>, body=<body>)` and report the returned id back to the user.
```

**`~/.claude/commands/read-notes.md`** — triages the current project's notes into tasks:

````markdown
---
description: Triage cairn notes for the current project into TODO.md tasks
---
# Read Notes

Interactive triage for the current project's notes in cairn. Each entry is classified (promote, clarify, skip) and promoted items are appended as persistent tasks in `.claude/projects/<cwd-slug>/TODO.md`.

Companion to `/note`: `/note` captures, `/read-notes` processes.

## Procedure

### Step 1 — Resolve the current project

Use the same rule as `/note`: strip a trailing `/repository` segment from the current working directory, take the basename, replace `_` with `-`. This is the `<project>` to fetch from cairn.

### Step 2 — Fetch notes

Call `cairn_list_notes(project=<derived>)`. Each item has `{id, project, body, created_at}`.

If the list is empty, print `(no notes for <project>)` and stop.

### Step 3 — Classify each note

For every note in order, decide an action and a proposed task description:

- **`promote`** — clear and actionable. Propose a one-line imperative task (rewording welcome).
- **`clarify`** — ambiguous or missing key information. Note the specific gap.
- **`skip`** — transient, already handled, stale, or too vague to be worth acting on.

### Step 4 — Batched clarification (at most one round)

If any notes were classified `clarify`, ask the user **one consolidated question** listing every ambiguous note with its specific gap. After the user answers, re-classify. **Do not loop.** If a note is still ambiguous after one round, silently reclassify it as `skip`.

If every note was already `promote` or `skip`, skip this step entirely.

### Step 5 — Preview and confirm

Before applying anything, show the plan compactly:

```
Promoted (N):
  • <task text 1>
  • <task text 2>
Skipped (M):
  • <original note text>
```

Ask for a short confirmation (`go` / redirect). On redirect, apply the adjustment and re-preview. On `go`, proceed to Step 6.

If there's nothing promoted (everything skipped), don't ask — just report and stop.

### Step 6 — Apply

1. Compute the project slug: a leading `-`, then the current working directory with every `/` and `_` replaced by `-`. This matches the auto-memory layout under `~/.claude/projects/`.
2. Target file: `~/.claude/projects/<slug>/TODO.md`. If the directory doesn't exist, create it (`mkdir -p`). If `TODO.md` doesn't exist, start it with `# TODO — <project>`.
3. For each promoted note, append a `- [ ] <task text>` line to `TODO.md`.
4. For each promoted note, call `cairn_delete_note(id=<id>)` to remove it from cairn. Skipped notes are left in cairn.

### Step 7 — Report

One short line: `Promoted N, skipped M → <absolute TODO.md path>`. Nothing else.

## Constraints

- No step-by-step narration. The user sees: the clarification question (if any), the preview, and the final one-line report.
- One clarification round, maximum.
- Don't commit.
- Skipped notes remain in cairn unchanged.
````

## CLAUDE.md integration

To teach a project's Claude session to use cairn, add this block to the project's `CLAUDE.md`:

```markdown
## Notes and deferrals

cairn is the note-capture and triage system for this session. MCP server registered as `cairn-mcp`.

Project name is derived from cwd: strip a trailing `/repository` segment, take the basename, replace `_` with `-`.
Example: `/work/acme/my-app/repository` → `my-app`.

- `/note <text>` → `cairn_add_note(project=<derived>, body=<text>)`
- `/note` with no arguments → `cairn_list_notes(project=<derived>)`
- `/read-notes` → triage notes, promote to `~/.claude/projects/<slug>/TODO.md`

The commit pipeline writes deferrals via `cairn-defer`. They land under the `defer` tag and appear in `/read-notes` triage.
```

## Commit-pipeline integration

`cairn-defer` appends a deferral note to SQLite directly — no daemon, no append-to-file races:

```sh
cairn-defer --sha "$(git rev-parse --short HEAD)" "split the validator into two files"
```

The project name is derived from the current working directory. The note is tagged `defer` (and `@<sha>` when a SHA is provided) and surfaces during the next `/read-notes` triage.

## Migration from todo.md

```sh
cairn import ~/.claude/todo.md
```

Reads `# heading` sections as projects and `- [DD/MM/YYYY HH:MM] body` lines as notes. `[defer]` and `[defer @sha]` markers are extracted into tags automatically. A summary is shown before anything is written.

## Data

Default database:

```
~/.local/share/cairn/cairn.db
```

Override:

```sh
export CAIRN_DB=/path/to/cairn.db
# or
cairn --db /path/to/cairn.db import ~/.claude/todo.md
```

The MCP server reads `CAIRN_DB` on startup, so the same override applies to Claude Code sessions.

## Project naming

Strip a trailing `/repository` segment from the current working directory, take the basename, replace `_` with `-`:

```
/work/acme/my-app/repository  →  my-app
/home/me/projects/some_tool   →  some-tool
```

## Coming soon

A web UI (`cairn serve`) for triage outside of a Claude session — project columns, drag-to-reorder, tag filtering, full-text search. The entry point is present; the implementation lands in v0.2.

## Requirements

- Python 3.12 or later
- Claude Code
