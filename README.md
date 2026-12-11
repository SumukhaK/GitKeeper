<p align="center">
  <img src="docs/kitsune-icon.png" alt="GitKeeper original nine-tailed kitsune app icon" width="128">
</p>

<h1 align="center">GitKeeper</h1>

---

<p align="center"><strong>A desktop companion that runs the pull-request loop between your AI reviewer and your AI workers. Do it by hand, or turn on autopilot and let OpenCode review and fix, headless. Only you click Merge.</strong></p>

<p align="center">
  <img alt="license: MIT" src="https://img.shields.io/badge/license-MIT-blue">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue">
  <img alt="platform: Windows" src="https://img.shields.io/badge/platform-Windows-0078D6">
  <img alt="release: v0.1.5" src="https://img.shields.io/badge/release-v0.1.5-orange">
  <img alt="status: pre-alpha" src="https://img.shields.io/badge/status-pre--alpha-yellow">
</p>

I build with one strong model as reviewer (Claude) and cheaper agents as workers (OpenCode,
Copilot). Reviewing is valuable; carrying text back and forth between them on every round
is not. GitKeeper does the carrying. It's a small fox that lives on a Windows desktop,
watches your PRs, and tells you when it's your turn.

<p align="center">
  <img src="https://raw.githubusercontent.com/SumukhaK/Vibe-code-Architect/main/assets/the-loop.svg" alt="The loop: issue, worker, PR, CI, review packet, reviewer, owner merges" width="820">
</p>

GitKeeper is the companion to
[Vibe-code-Architect](https://github.com/SumukhaK/Vibe-code-Architect), the project template
that defines the rules, prompts and verdict format this relay depends on.

> **Status: pre-alpha.** The review relay, autopilot and the owner-triggered builder work
> ([PRD](docs/PRD.md)). Open work, such as the Telegram remote control, is in the
> [tracker](docs/TRACKER.md). Run GitKeeper with `py -m gitkeeper`.

### Usage for any provider

<p align="center">
  <a href="docs/home-usage.png"><img src="docs/home-usage.png" alt="GitKeeper Home showing a GitKeeper usage card with runs, tokens, cost and rest time per ladder model, above an OpenCode Go plan card with 5h, week and month meters" width="960"></a>
</p>

*Home shows GitKeeper's own usage for every ladder model, whatever the provider: runs, rate-limited runs, tokens, estimated cost and when a rested model comes back, for today or the last 7 days. The OpenCode Go 5-hour, weekly and monthly windows appear in their own card only when a ladder holds a Go model or a Go key is saved. Numbers are representative. Design: [ADR 0004](docs/adr/0004-bring-your-own-provider.md).*

[![Watch the walkthrough](docs/demo-video/thumbnail.png)](https://cdn.jsdelivr.net/gh/SumukhaK/GitKeeper@a6b2002f55afbf00f33987408d61ff1882317f06/docs/demo-video/demo.mp4)

**▶ [Watch the 106-second walkthrough](https://cdn.jsdelivr.net/gh/SumukhaK/GitKeeper@a6b2002f55afbf00f33987408d61ff1882317f06/docs/demo-video/demo.mp4)** (v0.1.3, December 2026), narrated
and captioned. The real black-UI app, showing the Home update:
- first-run setup and the Connections sign-in status;
- Start/Stop without a restart and the live activity log;
- the two-failure auth fallback with a third retry;
- the focus PR in Reviews and the kitsune's merge state.

The same relay still runs the loop: read-only review, a fix on the same branch, a re-review, and a merge pinned to the reviewed commit. Scenes and how it was made:
[docs/demo-video](docs/demo-video/README.md).

## What's new in v0.1.5

**Models from any provider**
- **Bring your own provider.** Review, fix and build runs work with any provider OpenCode is
  signed in to (Anthropic, OpenAI, Google, OpenRouter, GitHub Copilot, a local model), not
  only OpenCode Go. Model IDs such as `openrouter/anthropic/claude-sonnet-4.5` are accepted.
  Design: [ADR 0004](docs/adr/0004-bring-your-own-provider.md).
- **No silent failures without models.** When none of a ladder's models is available, Home and
  Settings say so and runs wait with "waiting: pick models in Settings".
- **Usage for every run.** GitKeeper records the tokens and estimated cost of each run and shows
  them on Home. The Go plan meters and the Go key in Settings appear only for Go users, and the
  Go key now lives in Windows Credential Manager instead of `config.toml`.
- **A used-up plan ends the run.** When OpenCode reports that a model's plan or quota is
  exhausted, the run stops at once and the next ladder model takes over, instead of waiting.
- **Clearer OpenCode errors.** Failures, rate limits and quota limits are classified from
  OpenCode's structured output, and the 1.x CLI version is checked before any run.

**Only reviewed code merges**
- **Autopilot never merges.** Auto-merge is gone; only the owner clicks Merge.
- **Review pinned to the exact commit.** The review packet's diff and the verdict are tied to
  the reviewed head SHA, and a verdict for an older head is refused.
- **`gitkeeper/review` status.** Opt a repository in and GitKeeper posts a commit status on the
  commit it reviewed, so GitHub can block merges it hasn't approved
  ([docs/review-status.md](docs/review-status.md)).
- **Workers on their own token.** Workers can push with a separate GitHub account whose token is
  kept in Windows Credential Manager ([docs/worker-token.md](docs/worker-token.md)), and the PR
  rules check runs from the base branch, not the PR head.

**A steadier loop**
- **Smarter polling.** GitHub reads use ETags, polling speeds up while CI runs and backs off when
  idle, and model runs no longer hold up polling.
- **CI failures diagnosed from the job log.** GitKeeper reads the failed job's log, tells an
  infrastructure failure (download error, lost runner, timeout) from a real one, and re-runs an
  infrastructure failure once per head by itself. Missing required checks are named, and a
  repository with no required checks is allowed by explicit choice.
- **Builder works from `develop`.** Start builder branches from and opens PRs into `develop`
  when it exists, the task prompt names that base, and tasks already shipped into `develop` are
  no longer offered again. A failed build no longer blocks the next one, says why it ended
  without a commit, and its PRs can be fixed by autopilot.
- **Autopilot survives errors.** A failing review is bounded instead of repeated, quitting stops
  a running model, finished worktrees are removed, long Windows paths are cleaned, and model,
  git and gh output is read as UTF-8.
- **Owner follows the signed-in account**, and SHA-256 repositories with an old
  `actions/checkout` are shown as blocked instead of retried.

**Reviews and Home**
- A blocked PR says why and what to do next. A card is disabled while its action runs, says
  "Merging…" during a merge and leaves the list as soon as it merges. The verdict box wraps and
  scrolls, and "Copied" clears after three seconds.
- Home has a **Next task** card with **Start builder** (owner-triggered) behind a handscroll
  confirmation, and Settings shows the installed version.
- A rejected verdict says why, and Settings → Updates says when a pull needs a reinstall.

## What's new in v0.1.4

- **Quota scoreboard.** Home now shows the OpenCode Go 5-hour, weekly and monthly windows,
  their reset times and the reviewer/worker model rows beside the activity log.
- **Five languages.** English, Español, Français, Deutsch and 中文, switchable in Settings
  and remembered across restarts.
- **Live progress.** A running review or fix shows its elapsed time and model in the
  activity log; stale worker prompts are hidden and the current head is named.
- **A roaming kitsune.** On Home she walks the whole status row, sniffs near the edge and
  passes behind the status text. Reduced motion keeps her still.
- **Review polish.** Worker prompts collapse behind a chevron, and the merge confirmation
  reads as a ninja scroll closed with a hanko seal.
- **More resilient relay.** A worktree error no longer stops polling, a green rerun clears
  `ci_failed`, console windows stay hidden, and next-task data is exposed for the Home card.

## Home, first run and connections

The first launch opens a setup screen for your GitHub owner, first repository and required
checks. It writes `config.toml`; restart GitKeeper after saving. Settings → **Repositories**
adds or removes watched projects, and Settings → **Connections** shows GitHub CLI and OpenCode
sign-in status with a **Sign in** action for Windows Terminal.

**Home** is the landing tab. The nine-tailed kitsune follows the current stage, the activity log
shows what autopilot is doing, and Start/Stop control the runtime without a restart. Start checks
authentication first; Stop lets the current action finish and starts nothing new. The Reviews
tab keeps the per-PR detail and Pause switch.

## Languages

The interface ships in English, Español, Français, Deutsch and 简体中文. Pick one in
**Settings → Language**: it applies as soon as you choose it, and the choice is kept in the local
store (`relay.sqlite3` under `%LOCALAPPDATA%\GitKeeper`), so the next start opens in the same
language. It is a display setting — nothing in your repos, PRs or prompts is translated.

The strings live in one catalogue per language in `src/gitkeeper/ui/i18n.py`, keyed from the
English one: the panel, Home, Reviews and Settings pages read their labels, buttons and
headings from it, and a key a translation leaves out falls back to English. Two places are not
wired up yet: the first-run setup screen draws its own text in QML, and the Home status, stage
and activity log with some error and notice lines come from the Python view models.

## How a review round works (autopilot off)

1. A worker opens a PR that links its issue. GitKeeper notices it.
2. CI runs. If it fails, GitKeeper prepares a fix prompt with the failing checks and their
   annotations (up to 3 attempts).
3. CI passes: the fox shows a badge. One click copies a **review packet**: the issue, the
   PR, the CI results and the diff, wrapped in your review prompt.
4. You paste it into Claude and paste the reply back. GitKeeper reads the `VERDICT:` line
   and records the review on the PR.
5. **Changes requested:** GitKeeper hands you a ready worker prompt for the same branch.
   The worker pushes, and the round starts again (up to 3 rounds).
6. **Approved:** "ready to merge". **You** click Merge; it's pinned to the reviewed commit.
7. After the merge, GitKeeper shows the next open task with its prompt, and goes quiet.

## Autopilot (on)

Open **Home** and press **Start**, or set `enabled = true` under `[autopilot]` in `config.toml`.
GitKeeper then runs the same round itself through the OpenCode CLI. Reviews and fixes run in
that order, oldest PR first. Autopilot never merges:

1. **Review.** A model from the review ladder reads the review packet as the read-only agent
   `gitkeeper-review`, which can read files but can't edit them, run commands or browse.
   The verdict is recorded on the PR.
2. **Fix.** On changes requested or failed CI, a model from the fix ladder works in its own git
   worktree and pushes to the PR's branch. The new commit goes through CI and review again.
3. **Merge.** Only the owner merges, by clicking Merge. The merge is pinned to the reviewed
   commit and needs every required check green. Neither autopilot nor the builder merges.

Every step posts a PR comment naming the model and the commit. The Reviews tab shows what
autopilot is doing, which models are resting and until when, and the last model on each PR.
**Pause autopilot** stops it from starting anything new.

## Start builder (owner-triggered)

Home shows the next `task` issue. Press **Start builder**, confirm in the dialog, and GitKeeper:

1. claims the task (one in flight per repository);
2. creates `feature/<ticket>-<slug>` from `develop`, or the default branch when there is
   no `develop`;
3. renders `prompts/task.md` plus the issue and runs one worker pass;
4. requires a commit, pushes the branch and opens one PR with `Closes #N` and a **Verification**
   section;
5. stops. It never merges, never pushes the default branch, and never edits docs/status or
   guardrails.

A worker error or no commit opens no PR and shows the reason; press Start to try again. Start is
disabled while autopilot is paused or off.

## What stays yours

- **The switch.** Autopilot is off by default, and first-run setup leaves it off. With it off,
  GitKeeper never calls a model.
- **The merge.** Nothing merges without your click. GitKeeper has no auto-merge; an old
  `merge` key under `[autopilot]` in `config.toml` is ignored.
- **The limits.** 3 CI fixes and 3 review rounds; a fix that pushes nothing twice blocks the PR.
  A blocked PR waits for you, and Reset starts it again.
- **Only reviewed code merges.** A merge is always pinned to the commit that was reviewed.
- **Workers can't merge.** Give workers their own GitHub account and token, saved in Windows
  Credential Manager; a ruleset lets only you update `develop` and `main`. See
  [`docs/worker-token.md`](docs/worker-token.md). Without it, workers use your login.
- **GitHub enforces the review.** Opt a repository in with `review_status` and GitKeeper posts a
  `gitkeeper/review` status on the commit it reviewed; make it a required check on `develop` and
  GitHub blocks every merge GitKeeper hasn't approved. See
  [`docs/review-status.md`](docs/review-status.md).
- **Your PRs only.** Only PRs you authored, from branches in the same repo, in repos you list.
- **SHA-256 repositories.** GitKeeper accepts both 40-hex (SHA-1) and 64-hex (SHA-256) commit
  IDs. A SHA-256 repo's workflows need `actions/checkout` v6.0.3 or later; older versions cannot
  fetch its commits, so its CI never turns green. Settings shows this note beside the repository
  list, and such a PR is shown as blocked (`sha256_checkout`) instead of retried.

## Autopilot models

Autopilot calls models through the OpenCode CLI, on any provider OpenCode is signed in to:
OpenCode Go, Anthropic, OpenAI, Google, OpenRouter, GitHub Copilot, or a local server added as an
OpenCode custom provider. Sign the CLI in once per provider with `opencode auth login`; GitKeeper
stores no provider keys. Settings names the providers it sees. GitKeeper checks
`opencode --version` before it loads the catalog: the 1.x CLI is required, and a newer major
version is reported in Settings. Start uses that same catalog check before any worker runs, so
the app never calls the CLI with flags it does not understand. The `opencode/…` provider is
pay-per-token credits and answers `402 Insufficient balance` without them.

The default ladders use OpenCode Go models, so a Go subscription works out of the box:

| Ladder | Default models, in order (all `opencode-go/…`) |
| --- | --- |
| Review | `kimi-k3.1-pro` → `deepseek-v4-pro` |
| Fixes | `deepseek-v4.1-flash` → `deepseek-v4-pro` → `glm-5.3` → `glm-5.3-flash` |

GitKeeper moves down a ladder only when a model reports a quota, rate limit, missing credit or
retired model; that model then rests for `retry_after_minutes` (60). Change either ladder in
**Settings → Autopilot models**, which offers every model `opencode models` lists for your
signed-in providers. Or set them in `[autopilot]` in `config.toml`; **Reset to config file** goes
back to that. If none of a ladder's models is available (say you use Anthropic only and kept the
Go defaults), Home and Settings tell you to pick models, and runs wait instead of failing.

<details>
<summary>Every model in the OpenCode Go plan, for the default ladders (<code>opencode models opencode-go</code>, CLI 1.19.6, 2 Dec 2026)</summary>

```
opencode-go/beam-contributor        opencode-go/kimi-k3
opencode-go/claude-haiku-5-5        opencode-go/kimi-k3.1-pro
opencode-go/deepseek-v4-pro         opencode-go/longcat-2.5
opencode-go/deepseek-v4.1-flash     opencode-go/mimo-v2.6-flash
opencode-go/gemini-4-argon          opencode-go/mimo-v2.6-pro
opencode-go/glm-5.3                 opencode-go/minimax-m3
opencode-go/glm-5.3-flash           opencode-go/minimax-m3.1-flash
opencode-go/gpt-5.6-luna            opencode-go/muse-spark-1.2-contributor
opencode-go/gpt-6-luna              opencode-go/muse-spark-1.3-contributor
opencode-go/grok-4.7                opencode-go/qwen3.7-plus
opencode-go/hy3                     opencode-go/qwen3.8-flash
opencode-go/hy4                     opencode-go/qwen3.8-max
opencode-go/hy4-flash               opencode-go/qwen4-max
opencode-go/hy4-preview             opencode-go/step-5
opencode-go/iceman-contributor-free
```

</details>

## Documentation

| Doc | What's in it |
| --- | --- |
| [`docs/PRD.md`](docs/PRD.md) | What GitKeeper does and doesn't do (one page, non-technical) |
| [`docs/TECHNICAL.md`](docs/TECHNICAL.md) | Architecture, state machine, packet and verdict formats, GitHub API, storage |
| [`docs/CODEMAP.md`](docs/CODEMAP.md) | Every module with a one-line summary (generated) |
| [`docs/TRACKER.md`](docs/TRACKER.md) | The v1 and autopilot tasks in order; each links an issue with a ready worker prompt |
| [`docs/adr/`](docs/adr) | Architecture decisions, such as the builder (0002) and bring-your-own provider (0004) |
| [`docs/worker-token.md`](docs/worker-token.md) | Giving workers their own GitHub account and token |
| [`docs/review-status.md`](docs/review-status.md) | The `gitkeeper/review` commit status and how to require it |
| [`docs/RELEASING.md`](docs/RELEASING.md) | Bumping the version, tagging and the Windows release build |

## Tech stack

Version numbers are the ones CI and the walkthrough recording ran with on 3 December 2026.
`pyproject.toml` sets minimums only, so newer versions install too.

| Layer | What | Version |
| --- | --- | --- |
| Language | Python (CI runs 3.12; 3.10 checked by hand) | 3.12 / ≥ 3.10 |
| Desktop UI | PySide6 (Qt for Python), Qt Quick / QML, Qt Quick Controls "Basic" style | PySide6 6.12.0, Qt 6.12.0 |
| GitHub | GitHub REST API over `urllib` (standard library), token from the GitHub CLI `gh auth token` | gh 2.89 |
| HTTPS | `certifi` CA certificates for `urllib` requests | certifi ≥ 2024.2.2 |
| Storage | SQLite through the standard `sqlite3` module (relay state, events, settings, resting models, run usage) | SQLite 3.53 |
| Config | TOML through the standard `tomllib` (`tomli` on Python 3.10) | tomli ≥ 2.0 on 3.10 |
| Models | OpenCode CLI (`opencode run`, `opencode models`) on any signed-in provider; defaults on OpenCode Go | CLI 1.19.6 |
| Git | `git worktree` for each autopilot fix | git 2.43 |
| Tests | pytest, pytest-qt, pytest-cov | pytest 9.1.1, pytest-qt 4.5.0 |
| Lint and format | Ruff (E, W, F, I, B, UP, SIM, C90, ERA, TID, BLE; line length 100) | ruff 0.17.6 |
| Guardrails | `tools/pr_guard.py` (size, scope, branch), `tools/codemap.py`, jscpd for copy-paste | jscpd 4 (Node 20) |
| CI | GitHub Actions: `actions/checkout@v4`, `setup-python@v5`, `setup-node@v4` on ubuntu-latest | — |
| Walkthrough video | Pillow for cards, `edge-tts` (en-GB-RyanNeural) for narration, ffmpeg for H.264/AAC | Pillow 12.3.0, edge-tts 7.4.2, ffmpeg 6.1 |

The runtime dependencies are PySide6, `certifi` and, on Python 3.10, `tomli`. Apart from those, the relay, the
GitHub client and the autopilot use only the standard library.

## Development

Requires Python 3.10+ and, for the desktop UI, PySide6. Developed on Windows.

```powershell
py -m pip install -e ".[test,ui]"
py -m pytest -q
py -m ruff check .
py -m ruff format --check .
py tools/codemap.py
```

Run `py -m pip install -e ".[test,ui]"` again after every pull, not only after a fresh clone.
The editable install picks up changed source files, but it does not install a dependency that
`pyproject.toml` gained since, so the next start can fail with `ModuleNotFoundError`. Settings →
Updates says so when an update changes `pyproject.toml`.

Contributing a task: pick the next issue from the [tracker](docs/TRACKER.md), branch
exactly as the issue says, write the failing tests first, open one PR with verification,
and stop.

Packaged Windows builds are produced by the release workflow; see
[docs/RELEASING.md](docs/RELEASING.md).

## Updates

Settings → Updates checks for updates. A source checkout compares its branch with its upstream
and can fast-forward a clean tree; it never forces and never restarts itself. A packaged build
without `.git` checks the latest GitHub Release and opens its release page instead. No path
installs or restarts an update without the user.

Home → **Start** checks authentication and starts the loop at runtime; **Stop** pauses new
actions without a restart. Settings → Autopilot toggles the saved default, and the Reviews page
Pause switch is the immediate per-session control.

## Repository layout

```
src/gitkeeper/
  relay/      state machine, verdicts, packets, prompts, config, store, poller,
              autopilot (driver, review and fix runs, model ladders, worktrees, OpenCode runner)
  queue/      GitHub REST client, check and PR snapshot models, error types
  ui/         fox pet, handscroll panel, view models (QML + PySide6)
tests/        mirrors src/
docs/         PRD, technical design, tracker, demo video
tools/        PR guard and code-map generator used by CI
```

An earlier design (v2: GitKeeper launching workers itself) was retired on 2026-11-30 and its
code removed; see [`docs/TECHNICAL.md`](docs/TECHNICAL.md) §14.

## License

[MIT](LICENSE) © 2026 Sumukha Aithal K
