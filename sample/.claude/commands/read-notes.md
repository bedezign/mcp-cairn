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
