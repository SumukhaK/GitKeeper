# GitKeeper — Technical Design

**Status:** current, 2027-01-02 (v0.2.2). Implements [`PRD.md`](PRD.md). Work is tracked in
[`TRACKER.md`](TRACKER.md) and GitHub issues. This document replaces the pilot design spec
and the seven plans formerly under `docs/superpowers/`; their safety rules that still apply
are carried over below, and the rest is in git history.

## 1. Scope

| | What | State |
| --- | --- | --- |
| **v1** | The **review relay**: watch PRs, prepare review packets, read verdicts, prepare worker prompts, let the owner merge | Built (R1–R19) |
| **v2** | **Automatic worker launch**: GitKeeper runs OpenCode itself behind per-command approval | Retired 2026-11-30; code removed (§14) |
| **v3** | **Owner-triggered builder**: one task, one branch, one PR, then stop | Built (#336, #338, #339) |

The relay itself never runs a model and never merges by itself. Autopilot and the
owner-triggered builder call OpenCode one model at a time; the owner still merges. v2's
per-command approval machinery is not needed because the builder uses the same OpenCode
worker flow that already owns its branch.

## 2. Architecture at a glance

```
            ┌──────────── GitHub (REST, outbound only) ────────────┐
            │  PRs · checks · annotations · diff · issues          │
            │  comment on PR · squash-merge (owner click only)     │
            └───────────────▲──────────────────────────┬───────────┘
                            │                          │
                   relay/poller.py  ──advance()──►  relay/state.py
                            │                          │
                            ▼                          ▼
                     relay/store.py            relay/packet.py
                   (one SQLite file)           relay/verdict.py
                            │                  relay/prompts.py
                            ▼                          │
                 ui/viewmodels/reviews.py ◄────────────┘
                            │
                 QML: fox pet badge · Reviews page
                            │
                     owner (clipboard ⇄ reviewer / worker)
```

One process, one poller thread and the Qt UI thread. No inbound listener, no webhooks.

## 3. Module map

[`CODEMAP.md`](CODEMAP.md) lists every module with a one-line summary and its top-level names. It is
generated from the code and CI fails when it is stale.

| Folder | Role |
| --- | --- |
| `__main__.py` | Builds every object, wires the threads together and starts the app |
| `relay/` | All behaviour: state machine, polling, packets, verdicts, autopilot, builder, storage. No Qt |
| `queue/` | GitHub REST client, the check and pull request snapshots, the error types |
| `ui/` | Qt only: view models, QML pages, translations, tray and taskbar |

Three threads share the store file, each with its own connection: `gitkeeper-relay` polls GitHub,
`gitkeeper-autopilot` runs reviews and fixes, and `gitkeeper-builder` exists only during a build.
View models start short `gitkeeper-*` workers for anything that blocks; `tools/ui_thread_guard.py`
fails CI when a slot blocks the UI thread.

## 4. State machine

`advance(record, facts) -> record` is pure. `facts` comes from GitHub on every poll; owner
actions are separate pure functions. Caps: `MAX_CI_ATTEMPTS = 3` fix attempts,
`MAX_REVIEW_ROUNDS = 3` reviews.

| From | Event | To | Effect |
| --- | --- | --- | --- |
| *(any)* | PR merged or closed | `done` | Poller offers the next task; a merge shows in the activity log once |
| `done` | PR on the open list, details say open and not merged (reopened) | from checks: `ci_pending` / `review_needed` / `ci_failed` / `blocked` | treated as first seen again; review rounds rebuilt from GitHub comments (#570) |
| `done` | PR on the open list, details say merged or closed | `done` | unchanged |
| *(none)* | first seen, checks `pending` | `ci_pending` | |
| *(none)* | first seen, checks `passed` | `review_needed` | |
| *(none)* / `ci_pending` | checks `failed` | `ci_failed` | `ci_attempts += 1` |
| `ci_pending` | checks `passed` | `review_needed` | |
| `ci_pending` | checks `failed` and `ci_attempts == 3` | `blocked` | reason `ci_attempts_exhausted` |
| *(any but done)* | checks `infra` (cancelled, timed out, startup failure, or a failure whose annotations show a network or rate-limit error) | `blocked` | reason `ci_infrastructure` — never a code failure. With autopilot on and not paused, GitKeeper re-runs those jobs once per head (`infra_rerun_due`); a second infrastructure failure on the same head stays blocked for the owner |
| *(any but done)* | checks `missing` (a required check still has no run 10 min after this process first saw the head) | `blocked` | reason `checks_missing: <names>` — usually a typo, a renamed job or CI that does not run |
| `review_needed`, `awaiting_verdict` | owner copies packet | `awaiting_verdict` | |
| `awaiting_verdict` | owner presses Re-review | `review_needed` | `state.unreviewed`; review-round count kept |
| `awaiting_verdict` | verdict APPROVE | `ready_to_merge` | `reviewed_sha = head_sha`; verdict posted as PR comment |
| `awaiting_verdict` | verdict CHANGES_REQUESTED | `changes_requested` | `review_rounds += 1`; worker prompt stored; comment posted |
| `awaiting_verdict` | 3rd CHANGES_REQUESTED | `blocked` | reason `review_rounds_exhausted` |
| `changes_requested`, `ci_failed`, `ready_to_merge`, `review_needed`, `awaiting_verdict` | **new head SHA** | from checks: `ci_pending` / `review_needed` / `ci_failed` | any verdict for the old SHA is void; a failure counts as an attempt and the CI cap applies (4th failure → `blocked`) |
| `ready_to_merge` | owner clicks Merge | (merge call) → `done` on next poll | merge pinned with `sha = reviewed_sha` |
| `blocked` | new head SHA | `blocked` | head updated; still needs the owner |
| `blocked`, a verdict on this head asked for changes (stored worker prompt) | owner Reset | `changes_requested` | counters reset to 0; prompt kept, so the fix runs next and the commit is not reviewed again; two new tries |
| `blocked`, no stored worker prompt | owner Reset | `ci_pending` | counters reset to 0; recomputed next poll |

Illegal owner actions raise `ValueError` and the UI shows why. Merge is allowed only in
`ready_to_merge` **and** when the current head equals `reviewed_sha`.

## 5. Review packet

The packet is the watched repo's `prompts/review.md` with its `<REVIEW PACKET>` placeholder
replaced by:

```
## Issue #<n>: <title>
<issue body>                      (or: _No linked issue — check the PR body._)

## Pull request #<n>: <title>
<url> · head <sha>
<PR body>

## CI results
- <check name>: <conclusion>

## Earlier reviews
### Ask <n> · VERDICT: CHANGES_REQUESTED · head <sha>
WORKER PROMPT:
<that review's whole worker prompt>

## Changed files in full
<rules that travel with the packet>
### <path>
<the file, whole, at the head commit>
Not shown: <path>

## Diff
```diff
<unified diff, cut at a line boundary after 60,000 characters>
```
[diff truncated: N of M characters shown — review the rest on GitHub: <url>/files]
```

The CI section and the PR body's **Verification** section carry the proof; the reviewer
judges it. GitKeeper never summarises or edits the diff. Each earlier review that carried a
worker prompt is one numbered **Ask**, even when its prompt holds a list. The diff's fence is
longer than any backtick run inside it, so the diff can't close it.

**Changed files in full** sits just before the diffs: paths come from the `diff --git` headers of
the full diff, deleted files are left out, a renamed file uses its new path, and each is read at
the pinned head through the contents API, not the branch. A name that git writes in quotes is turned
back into the real one; one that isn't UTF-8 or has a line break stays as git writes it and is named
as not shown. Code comes first, then files in a `tests` folder, then documents (`.md`, `.rst`,
`.txt`), each in diff order; a file is shown whole or not at all, with limits of 40,000 characters per file and
80,000 for the section, and a later file that fits is shown. Files that don't fit, aren't text, or
that GitHub answers with "not found" or an unreadable answer are named as not shown and never stop
the review; no sign-in or no connection still stops it. The section carries its own rules (each
repo has its own `prompts/review.md`): look here before saying something is missing, check every
use of a function that changed behaviour or can now raise, and for a file not shown say you
couldn't check it instead of guessing. First reviews and re-reviews both get it; its length never
changes the re-review scope.

**Re-reviews are narrower.** Recording a verdict saves the reviewed commit in the store. When the
head has new commits on top of it, the packet starts with a **Re-review scope** section and gets a
**Changes since the last review** diff before the full one. Only an open ask, a problem in the fix,
or something serious anywhere may block; the rest goes in `FOLLOW-UPS:` (§6) and costs no round.
The packet stays a full review for a first review, the same commit, a rewritten branch, or a diff
that GitHub can't give or that doesn't fit whole. PR comments never narrow it: anyone can write one.

## 6. Verdict format

The reviewer ends its reply with exactly one block (defined in `prompts/review.md`):

```
VERDICT: APPROVE
```
```
VERDICT: CHANGES_REQUESTED
WORKER PROMPT:
<self-contained numbered instructions>
```

Parsing (R4) takes the **last** `VERDICT:` line, is case-sensitive, tolerates code fences
and CRLF, and fails closed: no verdict, unknown value, conflicting verdicts, an empty
worker prompt, or text after APPROVE are all errors. A failed parse changes nothing.

When the packet has Asks, the review also ends with an `ASKS:` list just before the verdict,
one line per Ask label: `1. done`, `2. open` or `3. waived`. An approval with an open ask is
refused. Autopilot's handling of a missing or wrong list is in §15, Review run.

An approval also needs a `PROOF:` list (#1017), one line per acceptance criterion:
`- <criterion> | shown | <evidence>`. Without it, or with a `missing` line, it is refused, also when
the owner pastes it. Reviews already on GitHub are read as before.

A review may also carry a `FOLLOW-UPS:` list, one point per line, for small points that don't
block. It ends at a blank line or the next block. Follow-ups never change the verdict and never
reach the worker; the next packet lists them under their review as already noted, and an
approval's `gitkeeper/review` status counts them.

## 7. Prompts

Templates are read from the watched repo's `prompts/` folder on its default branch, so each
project's own wording is used; copies bundled in `relay/default_prompts/` are the fallback.

| Prompt | When | Built from |
| --- | --- | --- |
| Review packet | `review_needed` | `prompts/review.md` + §5 |
| Changes | `changes_requested` | `prompts/changes.md` + the verdict's worker prompt |
| CI fix | `ci_failed` | failing checks + up to 20 annotations each + summary (≤ 4,000 chars), "attempt N of 3" |
| Next task | after `done` | `prompts/task.md` + the first `task` issue in the saved queue order (new ones last, oldest first) that no open issue blocks and no open PR links to; `queued` issues are never picked |

## 8. GitHub API

All calls go through `GitHubRestClient` (synchronous, `urllib`, 20 s timeout, no hidden
retries; the poller owns backoff; errors are fixed categories with no response text).

| Need | Endpoint |
| --- | --- |
| Open PRs | `GET /repos/{o}/{r}/pulls?state=open&per_page=100` (paginated) |
| PR details | `GET /repos/{o}/{r}/pulls/{n}`: title, body, head sha/ref/repo, author, draft, merged |
| PR diff | same URL, `Accept: application/vnd.github.diff`, refused above 2 MB |
| Checks | `GET /repos/{o}/{r}/commits/{sha}/check-runs` |
| Annotations | `GET /repos/{o}/{r}/check-runs/{id}/annotations` (max 50) |
| Issue | `GET /repos/{o}/{r}/issues/{n}` (rejects PRs) |
| Next task | `GET /repos/{o}/{r}/issues?state=open&labels=task&sort=created&direction=asc` |
| Prompts | `GET /repos/{o}/{r}/contents/prompts/{name}?ref={default_branch_sha}` |
| Comment | `POST /repos/{o}/{r}/issues/{n}/comments` |
| Merge | `PUT /repos/{o}/{r}/pulls/{n}/merge` with `merge_method=squash`, `sha=reviewed_sha` |
| Close the linked issue | `PATCH /repos/{o}/{r}/issues/{n}`, after a comment naming the merge commit |
| Review status | `POST /repos/{o}/{r}/statuses/{sha}` (opt-in, [review-status.md](review-status.md)) |
| Job log | `GET /repos/{o}/{r}/actions/jobs/{id}/logs` |
| Re-run failed jobs | `POST /repos/{o}/{r}/actions/runs/{id}/rerun-failed-jobs` |

v1 writes no labels. GitHub closes an issue by itself only when the PR merges into the default
branch, so `relay/issue_close.py` closes it when a watched PR merges into `develop`.

## 9. Credentials

The token comes from `gh auth token`, run without a shell for each client call (R10). Nothing
stores it: not config, SQLite, logs, exceptions or QML. A missing or logged-out `gh` is a
`GitHubAuthorizationError` with a fixed message telling the owner to run `gh auth login`.

## 10. Storage

`%LOCALAPPDATA%\GitKeeper\relay.sqlite3` (or `~/.gitkeeper/` elsewhere), WAL, `user_version = 6`.
The path must not be inside a git checkout. Opening an older version (1 to 5) upgrades it in
place and keeps its data; any other version is refused.

- `pull_requests(repository, number, head_sha, phase, review_rounds, ci_attempts,
  reviewed_sha, blocked_reason, worker_prompt, updated_at, title)`, primary key repository +
  number.
- `events(repository, number, at, kind, detail)`, append-only, for the PRD metrics (review
  rounds, CI attempts, and later revert detection).
- `model_rest(model, until)` and `settings(key, value)` (pause switch, saved ladders, the last
  good model catalog, focus PR, last reviewed commit per PR). Secrets are not kept here: the optional Go key lives in
  Windows Credential Manager (below).
- `run_usage(at, repository, number, kind, model, input, output, reasoning, cache_read,
  cache_write, cost, outcome, run_id)`: one per review, fix or build call, kept for 90 days (older
  rows are deleted when the store opens). `usage_since(since)` totals it per model.

- `task_queue(repository, number, rank, first_seen, seen)`: the owner's order of the open
  tasks. All ranks are rewritten in one transaction; a closed task loses its row. The layout
  and the order of the groups are the settings `queue.mode` and `queue.group_order`. The rules
  are in `relay/queue_order.py`.
- `problems(id, first_at, last_at, count, source, severity, code, repository, number, summary,
  detail, run_id, resolved_at)`: one row per open failure. A repeat (same code and PR) counts
  up; `detail` keeps its last 20,000 characters; resolved rows are deleted after 30 days, when
  the store opens.

It holds metadata only: no diffs, model replies or GitHub tokens.

Beside the database, on this computer only ([ADR 0005](adr/0005-local-diagnostics.md)):

- `logs/gitkeeper.log` (`relay/diagnostics.py`) holds every status line and activity entry, and
  the full traceback of a crashed loop or an uncaught error. It is UTF-8, 2 MB with 5 backups.
- `runs/<run_id>/` (`relay/run_archive.py`) holds each review, fix and build run: `meta.json`,
  `reply.md`, `events.jsonl` and `opencode.log`. `run_usage.run_id` names the folder. So a
  reviewer's reply stays on the PC for 14 days, also when it is not posted to the PR; beyond
  200 MB the oldest runs go first. The settings `diagnostics.keep_runs` and
  `diagnostics.keep_days` change this. Old runs are deleted at the start and after each save.

GitHub tokens, `sk-` keys, `Bearer` values and the saved Go key become `[redacted]` before
anything is written to either. The details panel, the Diagnostics page and Settings → Diagnostics show them (§12).

## 11. Polling

- One loop on a daemon thread; waits use `threading.Event.wait`, never `sleep`.
- The interval is a pure function, `relay/cadence.py::next_delay`: 15 s while any PR is
  in `ci_pending` or right after activity; otherwise the previous delay doubles, capped at
  60 s while any PR waits on a person or a worker and at 300 s when nothing is open.
  Activity is a stored change, or the `wake` event (Home Start, a finished builder, and
  Telegram `/go`), which polls at once and calls `RelayPoller.hurry`. Failures back off
  from 30 s, doubling to 300 s.
- Reads are conditional: the GitHub client remembers each JSON answer's `ETag` and sends
  `If-None-Match`; a `304` (free against the rate limit) replays the remembered answer.
- Each pass: list open PRs per configured repo → keep **eligible** ones → read details and
  checks → `advance()` → persist → notify the UI of changed PRs. A PR that vanished from
  the open list is re-read once: merged or closed → `done`. A `done` record that is still on
  the open list is re-read once with `get_pr_details`: merged or closed keeps it `done`, and
  only an open, unmerged PR is treated as reopened. That extra request is made only for a
  `done` record on the open list, not on every poll. The stored record is read again when
  the pass writes its results: a stored `done` record is not overwritten unless this pass
  confirmed with `get_pr_details` that the PR was reopened, so a merge that lands mid-poll
  stays `done` and is not reported again. A merge the poller sees logs
  `#N was merged on GitHub` once; a merge by GitKeeper logs
  `Merged #N into <branch> (<short sha>)` once.
- Offline: keep last state, show "offline", make no transitions.

**Eligible** (unchanged from the pilot rules): repo in the local config, author equals the
configured owner, head repo equals base repo (no forks), not a draft. `owner` is the PR
author's GitHub login, not the repository owner. Every connection check (Start, Home's sign-in
check, Settings) reports the signed-in account; when it differs, Settings rewrites `owner` and
calls `RelayPoller.set_owner` so the running poller follows the switch. Each poll also lists
non-draft PRs by other authors, and the activity log names them once per change
("open PRs by @x are not watched"), so a filtered PR is never dropped without a message.

**Required checks** come from the local config only, per repository (v1 reads no
`.github/gitkeeper.json`):

```toml
owner = "SumukhaK"
repositories = ["SumukhaK/Setu-mobile"]

[required_checks]
"SumukhaK/Setu-mobile" = ["build", "test"]
```

Every listed repository needs an entry; an empty one is the owner's explicit choice to run
without required checks, and its PRs go straight to review. Mapping per PR head: any run of a required
check that failed → `failed`; every required check has only successful runs → `passed`;
cancelled, timed out or startup failure → `infra`. A required check with no run yet is
`pending` (workflows register a few seconds apart) and becomes `missing` only if it still has
no run 10 minutes after the poller first saw that head SHA (kept in memory; a restart
restarts the clock). Running checks are `pending`.

A SHA-256 repository is accepted (its 64-hex SHAs pass the shape check). Its workflows need
`actions/checkout` v6.0.3 or later, which runs `git init --object-format=sha256`; with an older
version the fetch fails (`mismatched algorithms`) and required checks never pass. Settings shows
this limit beside the repository controls. When a 64-hex head fails with a checkout error
(`couldn't find remote ref` or git exit 128), the poller blocks the PR at once as
`sha256_checkout` instead of spending the three CI attempts. Workspace clones use `git clone`,
which takes the hash algorithm from the server, so they need no change.

## 12. UI

- **Fox pet:** a badge with an accessible name when any PR waits on the owner. Works with
  reduced or disabled motion; state is always text, never colour alone.
- **Home** (first tab): Kitsune, the headline, Start/Stop, the Builders and Reviewer cards, the activity log
  and the usage card (§15). Each card has two rows, `buildersRows` (the build, then the fix) and
  `reviewerRows` (the two PRs that matter most, one that waits for the owner first), and a header that counts
  them. A fix is a row of the Builders card, because a build model does it. `HomeViewModel._headline_text`
  picks one headline; the first that applies wins: a running review or fix, a running build, autopilot off,
  the owner's turn (ready to merge or blocked), no usable model, waiting (CI or resting models), idle. Kitsune
  goes to the Reviewer card on the owner's turn and otherwise chooses what she does herself; the status dot
  shows the most urgent state of the two cards, and a failed sign-in or an error counts as a problem.
- **Kitsune** (`KitsuneLayer.qml`): one for each repository, with her colour. `kitsune.steps/<owner>/<repo>` in the
  store's settings counts its finished steps; 10, 30, 60, 100, 150, 210, 280 and 360 of them give the next tail.
- **Title bar** (`qml/titlebar/`): GitKeeper draws the strip behind Windows' own buttons with compiled shaders. With
  the animation off, the next start uses Windows' bar.
- **Reviews page:** four groups, Needs you, On its way, In progress and Finished today. Each PR is one row with its
  step strip, status line and main action, such as Merge (a dialog with the target branch, approval, checks and
  head SHA). The hand tools are under **More**: Copy review packet · paste box + Record verdict · Copy worker prompt.
- **Queue page** (`QueuePage.qml`, `viewmodels/queue.py`, Ctrl+Shift+Q): the open tasks of every repository in the
  saved order, mixed or by repository. The task being built is only in the Now row, not in the rows or counts.
- **Details panel and Diagnostics page** (`viewmodels/problems.py`, Ctrl+Shift+L): the stored problems and the
  newest 200 model runs, with their saved replies and logs.
  A PR that its checks or reviews block has one open problem until it is no longer blocked (`sync_blocks`).
- **Settings:** a side menu shows one section at a time: Models, Repositories, Notifications, General, Diagnostics.
- **Notifications** (`notifications.py`, `tray.py`): `Notifier` compares each read of the store with the last one and
  tells about a PR that is ready or blocked, a build that stopped, and a list whose models all rest. It says
  nothing about the page in front of the owner. A click opens the page it is about.
- **One instance** (`single_instance.py`): one window for each data folder; a second start shows the first.
- **Planned:** the rest of [`design/final/`](design/final/README.md), in the order of #762.

## 13. Testing and CI

- TDD for every slice: tests first, from the issue's acceptance criteria.
- Pure modules (`state`, `verdict`, `packet`, `prompts`) need no fakes. I/O modules use
  injected fakes (`opener`, `run`, store, clock). No test touches the network.
- CI (R2): ruff on every Python file, the full pytest suite. Windows-only tests are
  skipped on Linux CI.
- PR guard and generated code map come from Vibe-code-Architect (R1).
- **Screens** (#1014): when a PR changes a file under `src/gitkeeper/ui/`, CI draws every page and
  popup (`tests/ui/screens.py`) at the merge base and at the PR's commit. `tools/screens.py` keeps
  the ones that differ in the artifact `gitkeeper-screens` for 14 days: `<name>/before.png`,
  `after.png` and `design.png`, with `screens.json`. A new screen has no `before.png`. A difference
  never fails the check, only a screen that can't be drawn does. The job has no secrets.
  For a popup, `screens.json` also holds the measured margins from its edges to the nearest text
  or button (left, top, right, bottom; before, after and design). `closeup.png` shows the popup,
  or the changed part of a page, enlarged: before, after and, for a popup, design (#1192).

## 14. v2: automatic worker launch (retired)

Retired for good on 2026-11-30 and removed in R17–R19
([#105](https://github.com/SumukhaK/GitKeeper/issues/105)–[#107](https://github.com/SumukhaK/GitKeeper/issues/107)).
v2 had GitKeeper launch OpenCode workers itself behind per-command approval: launch
readiness, a command-approval broker, worktrees, git publication, a patch-scope policy and a
leased queue store. Its open defects ([#70](https://github.com/SumukhaK/GitKeeper/issues/70),
#38–#40) closed with it. Git history keeps the code (last present before the R19 merge) if
the idea ever comes back.

## 15. Autopilot (decided 2026-12-01)

Autopilot plays the owner's part of the relay through the OpenCode CLI. The state machine
(§4) does not change: autopilot calls the same owner actions (copy packet, record verdict),
plus a new `block(record, reason)`. It never calls merge; only the owner's click does. Manual
mode stays the fallback; with autopilot off or paused, GitKeeper behaves exactly as §1–§14
describe.

### Driver

After each poll, `relay/autopilot.py` picks **at most one** action, so only one model call
runs at a time across all repos. Steps run on their own `gitkeeper-autopilot` thread, so
polling keeps its cadence while a model runs; a poll during a step asks for one more step
after it. Priority, oldest PR first:

| Phase | Action |
| --- | --- |
| `review_needed` | review run (below) |
| `awaiting_verdict` | review run (below), unless a review run for that PR is already in progress |
| `changes_requested` | fix run with the stored worker prompt |
| `ci_failed` | fix run with the CI-fix prompt (§7) |

A fix run starts only when the stored head is still the PR's head on GitHub. After a push (by
autopilot or by hand) the stored review or CI result is out of date, so the PR waits for the
next poll; autopilot's own push asks for that poll at once.

A PR left in `awaiting_verdict` with no review run in progress (after a quit, crash or a
copied packet) is picked up again, so it cannot stay stuck there. The owner can also press
**Re-review** on its card, which moves it back to `review_needed` through `state.unreviewed`
without resetting the review-round cap.

Paused, or every model in the needed list resting → no action; the UI says why.

**Stop** also ends the model that is running: `interrupt_runs()` refuses new runs at once and
kills the process tree on its own thread. The run returns `interrupted`, which counts as nothing:
no failure event, no comment, no next model and no resting model. The PR keeps its phase, rounds
and CI attempts, so Start runs the same review or fix again.

**Test** in Add model is a run by hand (`Run.by_hand`): it starts after Stop too. Pressing Stop while
it runs ends it, and that saves no test result.

### Engines

An engine is the coding tool that runs a model ([ADR 0004](adr/0004-bring-your-own-provider.md), Part 2).

- **`Run` and `Engine`** (`relay/engine.py`). A `Run` holds the model, message, folder, files, read-only flag, timeout,
  limit patterns and environment; a read-only run refuses a `GH_TOKEN`. An `Engine` turns it into a `RunResult`,
  and `detect()` gives an `EngineStatus` whose state is `ready`, `missing`, `update` or `repair`.
- **`CliEngine`** (`relay/cli_engine.py`) is the base for a tool that takes its prompt on stdin. A subclass gives the
  command and reads the output; the base handles steps, Stop, the timeout and the version check.
- **Registry** (`relay/engines.py`). `REGISTRY` maps a name to its engine: `opencode` and `sarvam-code`. A list entry
  `<engine>:<model>` runs on that engine, and one without a prefix on OpenCode. A colon after a slash belongs to
  the model (`ollama/llama3:8b`). `used()` names the engines of both lists; Home and Settings check only those.
- **Tested models.** Only OpenCode has a catalog. Any other model name is typed and tested: `test_model` asks for a
  short reply and, for reviews, for a file it must not be able to write. The store's `tested_models` setting keeps the
  result with the engine's version, and Settings adds only a model that passed on the installed version.
- **Packet check.** `relay/autopilot_review.py` takes a fingerprint of the review folder before and after every review,
  on every engine, and throws the review away when a file changed.
- **Sarvam Code** (`relay/sarvam_code.py`) reviews and builds. A review starts through `wsl.exe` under a
  600 MB cap, with every tool switched off and the packet in the prompt. A build needs 1200 MB and refreshes a
  clone at `~/.cache/gitkeeper/<worktree>` in Ubuntu, keeping any `.venv`. GitKeeper commits the changed files
  there, then bundles that commit and fast-forwards the Windows worktree before the normal push. A fix runs the
  same way, and `_finish_fix` in `relay/autopilot_fix.py` pushes a commit that the remote branch doesn't have yet.
  A dirty worktree refuses before the model starts, and no GitHub token or `WSLENV` reaches WSL.
  `relay/codex_events.py` reads its
  output, and stops a run that called one of the account's connected servers.

### OpenCode runs

`OpenCodeEngine` in `relay/opencode.py` turns a `Run` into one command, with an injected `run` for tests:

```
opencode run -m <model> --format json --pure --dir <dir> [--agent <agent>] [--auto] -f <file> "<message>"
```

Those flags exist in OpenCode 1.x. `model_catalog.list_models` runs `opencode --version` first;
when the major version is not 1 it returns a clear error and never runs `opencode models`.
Start uses that catalog error as its auth gate, so a worker is not launched against a CLI that
rejects these flags. A run that still fails (for example after the CLI is upgraded while the app
runs) checks the version again and reports the version error instead of the CLI's help text.
Only a bare `x.y.z` (optionally `v`-prefixed) from a successful `--version` counts as a version.

It parses the JSON event stream into `RunResult(text, error_kind, raw_error, usage)`, where
`error_kind` is `none`, `limit` (quota, rate limit or model unavailable, matched against
`limit_patterns` in config) or `other`. Timeouts: review 15 min, fix 30 min; on timeout the
whole process tree is killed and the run counts as `other`. When a plan is used up, OpenCode
keeps retrying until it resets and prints no event, so GitKeeper reads its log (`--print-logs`)
as it arrives and ends the run at once as `limit`. `usage` is a `RunUsage` summed over
every `step_finish` event (input, output, reasoning, cache read and write tokens, and OpenCode's
estimated `cost`, which is `None` when no step reported one and can be 0 on a subscription);
it is `None` when the run reported no step. Review, fix and build each store one `run_usage`
row per call, including rate-limited and failed calls. A failed call's error text is shown in
the activity log, so a real limit message can be added to `limit_patterns`.

### Model ladders

`relay/ladder.py`: a ladder is an ordered list of model IDs. `next_model(ladder, now)` returns
the first model that is not resting. A `limit` result rests that model
until the reset time OpenCode reports ("resets in 3 hours"), else for
`retry_after_minutes` (default 60), in the store table `model_rest(model, until)`, and the
same step is retried on the next model straight away. `other` never switches models; a third
failed review of the same head blocks the PR as `review_failing`.

`ladder.unavailable(models, catalog)` lists the entries missing from the model catalog (a
failed catalog read makes none unavailable). Settings saves the last good catalog in the store;
while **every** model of a ladder is missing from it, the autopilot skips that kind of run and
Start (builder) refuses, both with the status "waiting: pick models in Settings". Home and
Settings name such a ladder and the other skipped entries.

### Review run

1. Build the packet (§5) and write it to a fresh folder under `%LOCALAPPDATA%\GitKeeper\review\`,
   together with an `opencode.json` defining agent `gitkeeper-review` whose permissions set
   `edit`, `bash`, `task`, `webfetch`, `websearch`, `skill` and `external_directory` to the plain
   action `"deny"` and `read`, `glob`, `grep` to `"allow"`. OpenCode 1.19.6 rejects the
   `{"*": "deny"}` form for `webfetch`/`websearch`. The reviewer also keeps OpenCode's
   in-session `todowrite` list, which can't touch files, the shell or subagents. Denying `task` matters: in A1's
   `denied_edit` probe, an agent without edit and bash started a subagent through `task`,
   and the subagent wrote the file. The same probe with this config (A7, `opencode-go/glm-5.3`)
   created nothing; it's recorded as `tests/relay/fixtures/opencode/denied_review_agent.jsonl`.
2. Run the review ladder with `--agent gitkeeper-review -f packet.md`. The message is the
   repo's `prompts/review.md` plus an autopilot addendum: *you are also the owner; decide
   every "For the owner" item yourself, state each decision in the review, and never leave
   one open.*
3. Parse the verdict (§6) and the earlier-ask labels. Unreadable or a mismatched
   `ASKS:` list → one retry on the same model, then the next model, then
   `block(review_unreadable)`. A valid verdict with no `ASKS:` list when one is
   expected → one follow-up asking only for that list; if it doesn't give exactly
   the expected asks, `block(asks_missing | asks_invalid)` naming the problem. An approval
   without a readable `PROOF:` list gets the same single follow-up, then `block(proof_missing)`.
   When CI kept an artifact `gitkeeper-screens` for this commit (#1016), its pictures are attached
   and only a model that can see them reviews; otherwise `block(screens_unseen | screens_missing)`.
   GitKeeper itself writes into the packet which measured popup margins differ from the design
   (#1193): a model overlooks them in a picture and makes up numbers when asked.
4. Post the whole review as a PR comment headed `GitKeeper autopilot review · <model> · <head sha>`,
   then apply it with the normal owner actions (packet copied → verdict recorded).

### Fix run

1. `relay/workspace.py` keeps one clone per repo under `%LOCALAPPDATA%\GitKeeper\work\<owner>__<repo>`
   and one git worktree per PR, checked out on the PR branch at the current head. It is
   removed when the PR is `done`. A folder git no longer lists as a worktree is deleted directly. A failed
   removal (a locked file, for example) is retried with a growing delay and then logged once.
2. Run the fix ladder with `--auto --dir <worktree>`. The message is the changes prompt or
   the CI-fix prompt (§7) plus: *commit on this branch and `git push origin HEAD:<branch>`;
   never push to another branch, never force-push, never merge.*
3. Read the PR head afterwards. A new head SHA is the normal path (CI and review follow). No
   new head → the run failed; after 2 failed runs for the same head and phase, `block(worker_no_progress)`.
   A reply that ends with `BLOCKED: size_cap <measured>/<limit>` and pushed nothing blocks at once with
   `size_cap: <measured>/<limit>`.
4. Post a PR comment: model, outcome, new head SHA.

Pushing uses the owner's git credentials (`gh auth setup-git`), the same as a manual push.

### Config

```toml
[autopilot]
enabled = true
review_models = ["opencode-go/kimi-k3.1-pro", "opencode-go/deepseek-v4-pro"]
worker_models = ["opencode-go/deepseek-v4.1-flash", "opencode-go/deepseek-v4-pro",
                 "opencode-go/glm-5.3", "opencode-go/glm-5.3-flash"]
retry_after_minutes = 60
limit_patterns = ["rate limit", "quota", "429", "insufficient", "usage limit",
                  "model not found", "deprecated", "410", "402"]
```

**Every default model is on the OpenCode Go provider (`opencode-go/…`)**, so it bills to the
owner's Go subscription. Any provider OpenCode is signed in to works in a ladder (ADR 0004);
a model ID is `provider/model`, and the model part may hold more slashes. `<engine>:<model>` names
another registered engine (see Engines). The `opencode/…` provider is pay-per-token OpenCode credits. With an
empty balance it answers `402 Insufficient balance … OpenCode Go covers only requests to the
OpenCode Go provider` (recorded 2026-12-02), which matches `insufficient`/`402`, so such a
model just rests. Claude Opus/Sonnet/Fable are not on Go, so they are not in the defaults.
Settings lists every model the signed-in providers offer.

The config rejects any `claude-fable` model. `limit_patterns` are case-insensitive
substrings. Real samples so far: `410 Model hy4-flash-free has been deprecated. Use hy4-flash
instead.` (2026-12-01) and the `402 Insufficient balance` above. The rest are a starting
guess until more are recorded.

### UI

The Reviews page gets an **Autopilot** line: on / paused, what it is doing now (e.g.
"reviewing #18 with kimi-k3.1-pro"), and any resting models with their resume times. The
**Autopilot** switch in the header panel, like Start and Stop on Home, turns every model call on
or off; it is stored, so it survives a restart.

### Model settings (A11, A12)

The owner picks both ladders on the **Settings** page, from the models of every provider OpenCode is
signed in to and from tested models of other engines; `config.toml` only supplies the defaults.

- **Catalog.** `relay/model_catalog.py` runs `opencode models` (30 s timeout, injected `run`)
  and returns every valid model ID in CLI order; `Catalog.providers()` lists the distinct
  providers, which Settings shows as "Signed in through OpenCode: …". Any `claude-fable`
  model is dropped. A failed run (for example the CLI isn't logged in) returns no models plus
  the error text, and the page says so; the saved ladders keep working.
- **Saved ladders.** Saving writes `review_models` / `worker_models` as JSON lists into the
  store's `settings` table. An OpenCode model must be in the current catalog; other engines' models were
  tested when they were added. The config's own rules hold too (non-empty, no duplicates, no Fable). `config.toml` is never rewritten:
  rewriting would lose the owner's comments and layout. **Reset to config file** deletes
  both settings.
- **Effective ladders.** `ladder.review_models(config, store)` and
  `ladder.worker_models(config, store)` return the saved list, else the config's. The review
  and fix runs call these instead of reading `config.autopilot` directly, so a change takes
  effect at the next autopilot step without a restart.
- **Page.** An **Engines** card with the state of every engine, then two ordered lists, Build and fix and
  Review, with Move up, Move down and Remove on each row, and **Save** and **Reset to config file**.
  **Add model** opens a sheet: OpenCode's models from the catalog, or a typed name with **Test** for
  another engine. Each row shows the model, its engine and one state: the engine's own when it can't run, "not in
  your model list" (OpenCode only), "Back HH:MM" or "Ready". A label says where the lists come from
  ("config.toml" or "set in the app"), and a notice above them says when a whole ladder has no
  available model. What is only about OpenCode is hidden when no list uses it. Every control has
  an accessible name.
- **Go key.** The optional OpenCode Go usage key sits under an **OpenCode Go** heading and is
  shown only when a ladder holds an `opencode-go/` model or a key is saved
  (`usage.tracks_go`). GitKeeper asks for no other provider key. The key is a generic
  credential `GitKeeper/opencode-go-key` in Windows Credential Manager (`relay/go_key.py`),
  never in the database. On start, a plaintext key left by an older version is moved there
  and wiped from SQLite (row deleted with `secure_delete`, `VACUUM`, WAL truncated); if
  Credential Manager can't be written, the old key stays until the next start.

### Home usage

Home's **GitKeeper usage** card lists each model that ran, with its runs, rate-limited runs,
tokens (cached tokens in a tooltip), the engine's estimated cost ("n/a" when it reports none, as Sarvam Code) and "resting until
HH:MM", for **Today** or **Last 7 days**, from `store.usage_since`. It counts only runs
GitKeeper started. The **OpenCode Go plan** box (5-hour, weekly and monthly meters,
`relay/usage.py`) sits above those rows. It is shown, and opencode.ai is asked, only when
`tracks_go` is true. Home never lists the models chosen in Settings.

## 16. Owner-triggered builder

Home's **Start builder** is the only path that creates a task branch. It is not autonomous:
the owner confirms in the dialog, the run claims one task per repository, creates
`feature/<ticket>-<slug>` from the integration branch (`develop` if it exists), renders
`prompts/task.md`, runs one worker pass, requires a commit, pushes the branch and opens one PR with `Closes #N` and a
**Verification** section, then stops.

`task.md` is written for a worker that creates its own branch and PR. `builder_addendum` in
`relay/prompts.py` replaces those steps: the branch is checked out, GitKeeper pushes and opens the
PR, and the worker ends its reply with **What changed** and **Verification**, which become the PR
body. A reply without proof says so under **What changed** and leaves **Verification** empty, so the
PR rules check fails until the proof is there.

It never merges, never pushes the default branch, and never edits docs/status or guardrails.
Paused/off refuses; a worker error or no commit opens no PR and reports the
reason. The claim exists only while a build runs, so one found at startup is recorded as a build
that GitKeeper's exit cut off (`builder_failed`); evidence (branch, model, PR, reason) lives in
the event log.

A build that was cut off, for example by the time limit, keeps its folder. The next Start on the
same issue carries on from those files and commits, and the worker is told so (`builder_resumed`).
That happens at most twice in a row; a build that opens a PR sets the count back. Before the folder
is wiped, for another issue or after two resumes, unfinished work is committed to a local
`saved/<branch>-<date and time>` branch, which is never pushed. If saving fails, the build stops
and the folder stays as it is.

`relay/worker.py` is the shared ladder pass; `relay/builder.py` is the orchestration.

## 17. Decisions

1. **v1 is a relay, not an executor.** The value is removing manual plumbing; executing
   model output on the owner's machine is the riskiest part and is deferred.
2. **The owner carries text to and from the reviewer.** It keeps model usage under the
   owner's control on a subscription plan; the reviewer is swappable because the packet and
   verdict formats are fixed.
3. **GitHub is the tracker and the record.** No hand-written status documents; issues,
   PRs and git history are the source of truth.
4. **A small new store instead of the v2 queue store.** v1 needs per-PR phase and counters,
   not leases and publication fencing.
5. **Prompts live in the watched repo**, so the template (Vibe-code-Architect) and GitKeeper
   share one contract.
6. **Watched repos need only ordinary CI.** v1 reads check runs by name from the local
   config; Setu-mobile PR #19 was cut down to its Android CI job.
7. **v2 is retired, not parked** (2026-11-30). Dead code that workers must be told to avoid
   is a trap; git history keeps it.
8. **Autopilot through OpenCode only** (2026-12-01). Review moved into OpenCode, so it no
   longer spends the owner's Claude plan; that removes the reason for hand-pasting.
   Owner choices: fixers on OpenCode's own permissions, reviewer decides owner
   items, switch models only on quota or rate limits. The caps, one-call-at-a-time, Pause
   and the PR audit comments are the brakes.
9. **Go models only** (2026-12-02; widened by decision 13). Opus/Sonnet turned out to be pay-per-token (`opencode/`),
   not part of the Go plan. The owner chose Go models for both ladders: review
   kimi-k3.1-pro → deepseek-v4-pro; fixes deepseek-v4.1-flash → deepseek-v4-pro → glm-5.3
   → glm-5.3-flash.
10. **Ladders are set in the app** (2026-12-02; from every signed-in provider since decision 13). The owner picks review
    and fix models on the Settings page from `opencode models opencode-go`; they're saved in
    the store and `config.toml` stays the default, so the owner's file is never rewritten.
11. **The builder is owner-triggered, not autonomous** (2026-12-09). Start requires a
    confirmation click; one task becomes one branch and one PR, then the run stops. Human
    merge only; no auto-start and no auto-merge.
12. **No auto-merge** (2026-12-10). Autopilot reviews and fixes; only the owner merges, by
    clicking Merge. The `merge` option is gone (an old key in `config.toml` is ignored), and
    first-run setup writes `enabled = false`.
13. **Bring your own provider, Phase A** (2026-12-10, [ADR 0004](adr/0004-bring-your-own-provider.md)).
    Every provider OpenCode is signed in to is accepted, not only `opencode-go/`. GitKeeper
    records its own runs' tokens and cost for any provider; the Go meters and key show only
    for Go users. Other agent CLIs (Phase B) come through the engine seam (§15, Engines).
14. **Problem details stay local** (proposed 2026-12-18, shipped in v0.1.8, [ADR 0005](adr/0005-local-diagnostics.md)).
    Every failure becomes a stored Problem with a plain explanation and a next step, opened
    from a Details link beside the one-line status. Logs and model replies are kept on the
    owner's computer only, redacted and time-limited; SQLite keeps metadata only.
