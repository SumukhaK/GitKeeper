# 5. Problem details: local log file, Problems table and model run archive

**Status:** Proposed (2026-12-18). Built: the log file (#557, #672), the Problems
table (#558) and the run archive (#560, #675). The rest is planned.
Work: issues #557–#565 (ED1–ED9). Design: #556 and
[`design/problem-details/`](../design/problem-details/index.html).

## Context

When something fails, GitKeeper shows one status line, for example
`Autopilot stopped: VerdictError: ASKS list is missing an earlier ask. Restart GitKeeper.`
There is nowhere to see more:

- GitKeeper writes no log file, and `__main__._background` drops the traceback of a loop
  that crashed.
- The store records only an event kind (`review_failed`) or a blocked reason code
  (`review_unreadable`); worker failures keep their last 800 characters.
- `run_opencode` parses the model's reply and the OpenCode log, then discards both. An
  unreadable review reply is retried and lost, so nobody can tell whether the model or the
  parser was wrong.
- The advice is sometimes wrong ("Restart GitKeeper" when Home Start is enough), and
  reasons are internal codes.

TECHNICAL.md §10 says the store "holds metadata only … Reviewer text is posted to the PR,
not stored". Keeping model output for diagnosis needs a deliberate decision about where it
lives, for how long, and who can see it.

## Options

1. **A log file and an Open folder button.** Cheap, but raw text that isn't linked to the
   line the owner saw, and the model reply is still lost. Kept as the bottom layer.
2. **An expandable status line.** Shows the full error text in place. No history, no model
   output, gone after a restart. Rejected.
3. **A Problem record behind every error line, with a Details sheet.** Each failure is
   stored with a code, a plain explanation, a next step, the traceback, the model run and
   the log around it, and opens from any status line. Chosen.
4. **A fourth Logs tab.** Useful, but a permanent tab for something visited when things
   break. Kept as a tab of a Diagnostics page instead.
5. **A timeline on each review card.** Explains a stuck PR, not an app-wide failure. Kept
   as the card's Why? link, filtered to that PR.

## Decision

Option 3, built on option 1.

### Three local stores, each with one job

- **Log file:** `%LOCALAPPDATA%\GitKeeper\logs\gitkeeper.log` (`~/.gitkeeper/logs`
  elsewhere), 2 MB × 5 rotation. Every status line, activity entry, poll error and run
  outcome, and the full traceback of any crash (thread and app exception hooks too).
- **Problems table** in the relay store (schema v5): `problems(id, first_at, last_at, count,
  source, severity, code, repository, number, summary, detail, run_id, resolved_at)`, plus
  `run_usage.run_id`. A repeat of an open problem counts up instead of adding a row.
  Resolved problems are deleted after 30 days.
- **Run archive:** `…\GitKeeper\runs\<run_id>\` with `meta.json`, `reply.md`,
  `events.jsonl` and `opencode.log` for every review, fix and build run. Kept 14 days or
  200 MB, whichever comes first; the owner can shorten it or turn it off.

SQLite stays metadata only. Model replies and OpenCode logs live only in the run archive
files.

### Privacy

- Everything is local. GitKeeper adds no upload or telemetry; only Copy report and Export,
  pressed by the owner, move data out, and both leave model replies out unless the owner
  ticks them in.
- Redaction runs before every write: GitHub tokens (`gh?_…`, `github_pat_…`), `sk-…` keys,
  `Bearer …` values and the saved Go key become `[redacted]`.

### Explanations

A catalog (`relay/explain.py`) maps each failure to a code with a title, a next step and at
most one action (Start, Sign in, Open model settings, Re-review, Open PR), in every app
language. The status line shows the title, never an exception name.

### Where it shows

No new tab. Error lines on Home and Reviews get a Details link that opens a side sheet;
the footer counts open problems; a Diagnostics page (not in the tab bar) lists problems,
model runs and the log; Settings gets a Diagnostics section; a blocked review card says why
in words with a Why? link.

## Consequences

- The owner can find out why something failed without reading code, and paste a redacted
  report into a GitHub issue.
- A reviewer's reply is kept on disk for up to 14 days even when it is not posted to the PR.
  TECHNICAL.md §10 changes to say so when ED2 and ED4 land.
- Disk use grows by up to about 210 MB (logs, archive), bounded by rotation and pruning.
- Every failure path must record a Problem (ED5); a new failure path without one is a
  review finding.
- The planned Telegram bot (ADR 0003) can answer "why" from the same Problems table.
