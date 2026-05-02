---
description: Capture a note in cairn for the current project
---
Capture the following note via the cairn MCP server.

Project: derive from the current working directory's basename (strip a trailing `/repository` segment if present).
Body: "$ARGUMENTS"

Call `cairn_add_note(project=<derived>, body=<body>)` and report the returned id back to the user.
