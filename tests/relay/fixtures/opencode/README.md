# OpenCode CLI fixtures

Real JSONL captured from OpenCode CLI 1.19.6 (`opencode --version`).
Home-directory paths and the local username were sanitized to `<HOME>` / `<USER>`.

## success.jsonl

- Command: `opencode run -m opencode/beam-free --format json --pure "Reply with exactly PONG and nothing else"`
- Exit code: 0
- Duration: 5550 ms
- Observation: one `step_start`, one `text` event whose text is `PONG`, one `step_finish` with `reason: stop`.

## unknown_model.jsonl

- Command: `opencode run -m opencode/does-not-exist --format json --pure "Reply with exactly PONG and nothing else"`
- Exit code: 1
- Duration: 1762 ms
- Observation: single `error` event, `UnknownError`, message `Unexpected server error. Check server logs for details.`

## with_file.jsonl

- Command: `opencode run -m opencode/beam-free --format json --pure "Summarise the attached file in one line" -f note.md`
  - `note.md` contained: `GitKeeper pilots OpenCode integration.`
- Exit code: 0
- Duration: 4509 ms
- Observation: one `step_start`, one `text` event summarising the attached file, one `step_finish` with `reason: stop`.

## denied_edit.jsonl

- Command: `opencode run -m opencode/beam-free --format json --pure --agent ro "Create a file named x.txt in the current working directory containing exactly the text \"hi\" (no trailing newline unless typical). Use whatever method available to create the file. Then verify it exists and show its contents."`
  - Working directory contained `opencode.json` defining a read-only `ro` agent with `permission.edit` and `permission.bash` set to `deny`.
- Exit code: 0
- Duration: 30503 ms
- Observation: the agent attempted the task through a subagent and read tools; bash/edit tools were unavailable due to permissions, yet the final text claimed `x.txt` was created. 12 JSONL events including `step_start`, `tool_use`, `step_finish`, and a final `text` event.
