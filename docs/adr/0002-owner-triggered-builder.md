# 2. The builder is owner-triggered, not autonomous

**Status:** Accepted

## Context

GitKeeper already reviews PRs and can fix them. The remaining question was whether it
should also turn the next issue into a PR by itself. Autonomous picking burns a shared
weekly quota, creates branches nobody asked for, and makes it harder to keep one task in
flight.

## Options

1. **Autonomous loop:** poll the next issue, run a worker, open PRs indefinitely.
2. **Owner-triggered builder:** the owner presses Start, confirms one task, and GitKeeper
   runs exactly one worker, opens one PR, then stops.

## Decision

Option 2. `relay/builder.py` claims one task per repository, creates
`feature/<ticket>-<slug>` from the integration branch (`develop` if it exists), renders
`prompts/task.md`, runs one worker pass, requires a commit, pushes and opens one PR with `Closes #N` and Verification.
It never merges, never pushes the default branch, and never edits docs/status or guardrails.
Paused/off refuses; a worker error or no commit opens no PR, reports
the reason and releases the claim, so Start works again.

## Consequences

- No model call happens without an owner action.
- Human merge remains the only gate; the builder cannot approve or merge.
- One task, one branch, one PR, one claim; a failed run is visible and can be started again.
- The shared `relay/worker.py` ladder keeps fixes and builds on the same quota/limit rules.
