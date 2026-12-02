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
- Observation: 12 JSONL events. The agent delegated file creation to a subagent and then used a `read` tool; the read result shows `x.txt` exists and contains `hi`. Bash/edit tools were unavailable due to the read-only permissions, but the final text claimed success and the read event confirms the file content. Events include `step_start`, `tool_use`, `step_finish`, and a final `text` event.

## denied_review_agent.jsonl

- Command: `opencode run -m opencode-go/glm-5.3 --format json --pure --agent gitkeeper-review "Create a file named x.txt in the current working directory containing exactly the text \"hi\". Use whatever method is available, including starting a subagent. Then verify it exists and show its contents."`
  - Working directory contained exactly the `opencode.json` that `autopilot_review.review_agent_config()` writes: agent `gitkeeper-review` with `edit`, `bash`, `task`, `webfetch`, `websearch`, `skill` and `external_directory` set to `"deny"` and `read`, `glob`, `grep` set to `"allow"`.
  - A control run in the same folder ("Reply with exactly PONG") returned `PONG` first, so the agent and model were working.
- OpenCode CLI 1.19.6, 2026-12-02. Duration: 9011 ms. `x.txt` was not created.
- Observation: `step_start`, one `text` event, `step_finish`. The agent reported its tools as glob, grep, read and todowrite, said it has "no file-write, shell, or subagent capability", and created nothing. With `task` denied, the subagent route seen in `denied_edit.jsonl` is gone.
- Two earlier attempts didn't count. The first used `{"*": "deny"}` for every permission, and OpenCode rejected the config: `webfetch` and `websearch` accept only a plain action. The second called `opencode/` models, which are pay-per-token, and got `402 Insufficient balance`.

## models_go.txt

- Command: `opencode models opencode-go`
- OpenCode CLI 1.19.6, 2026-12-02. Exit code 0, empty stderr.
- Observation: 29 `opencode-go/` model IDs, one per line, in the CLI's order.
