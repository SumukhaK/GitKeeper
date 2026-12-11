<p align="center">
  <img src="docs/kitsune-icon.png" alt="GitKeeper original nine-tailed kitsune app icon" width="128">
</p>

<h1 align="center">GitKeeper</h1>

---

<p align="center"><strong>A desktop companion that runs the pull-request loop between your AI reviewer and your AI workers. You paste, GitKeeper carries. Only you click Merge.</strong></p>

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

> **Status: pre-alpha.** The review relay works ([PRD](docs/PRD.md)). Open work, such as the
> Telegram remote control, is in the [tracker](docs/TRACKER.md). Run GitKeeper with `py -m gitkeeper`.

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

**Only reviewed code merges**
- **Review pinned to the exact commit.** The review packet's diff and the verdict are tied to
  the reviewed head SHA, and a verdict for an older head is refused.
- **`gitkeeper/review` status.** Opt a repository in and GitKeeper posts a commit status on the
  commit it reviewed, so GitHub can block merges it hasn't approved
  ([docs/review-status.md](docs/review-status.md)).
- **Workers on their own token.** Workers can push with a separate GitHub account whose token is
  kept in Windows Credential Manager ([docs/worker-token.md](docs/worker-token.md)), and the PR
  rules check runs from the base branch, not the PR head.

**A steadier loop**
- **Smarter polling.** GitHub reads use ETags, and polling speeds up while CI runs and backs off
  when idle.
- **CI failures diagnosed from the job log.** GitKeeper reads the failed job's log and tells an
  infrastructure failure (download error, lost runner, timeout) from a real one, and the fix
  prompt carries the failing log lines. Missing required checks are named, and a repository
  with no required checks is allowed by explicit choice.
- **Next task from `develop`.** Tasks already shipped into `develop` are no longer offered again,
  and the task prompt names the base branch.
- **Owner follows the signed-in account**, SHA-256 repositories with an old `actions/checkout`
  are shown as blocked instead of retried, and git and gh output is read as UTF-8.

**Reviews and Home**
- A blocked PR says why and what to do next. A card is disabled while its action runs, says
  "Merging…" during a merge and leaves the list as soon as it merges. The verdict box wraps and
  scrolls, and "Copied" clears after three seconds.
- A rejected verdict says why, Settings shows the installed version, and Settings → Updates says
  when a pull needs a reinstall.

## What's new in v0.1.4

- **Quota scoreboard.** Home now shows the OpenCode Go 5-hour, weekly and monthly windows,
  their reset times and the reviewer/worker model rows beside the activity log.
- **Five languages.** English, Español, Français, Deutsch and 中文, switchable in Settings
  and remembered across restarts.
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
shows what GitKeeper is doing, and Start/Stop control the runtime without a restart. Start checks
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

## How a review round works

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

## What stays yours

- **The merge.** Nothing merges without your click. GitKeeper has no auto-merge.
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

## Documentation

| Doc | What's in it |
| --- | --- |
| [`docs/PRD.md`](docs/PRD.md) | What GitKeeper does and doesn't do (one page, non-technical) |
| [`docs/TECHNICAL.md`](docs/TECHNICAL.md) | Architecture, state machine, packet and verdict formats, GitHub API, storage |
| [`docs/CODEMAP.md`](docs/CODEMAP.md) | Every module with a one-line summary (generated) |
| [`docs/TRACKER.md`](docs/TRACKER.md) | The tasks in order; each links an issue with a ready worker prompt |
| [`docs/adr/`](docs/adr) | Architecture decisions |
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
| Tests | pytest, pytest-qt, pytest-cov | pytest 9.1.1, pytest-qt 4.5.0 |
| Lint and format | Ruff (E, W, F, I, B, UP, SIM, C90, ERA, TID, BLE; line length 100) | ruff 0.17.6 |
| Guardrails | `tools/pr_guard.py` (size, scope, branch), `tools/codemap.py`, jscpd for copy-paste | jscpd 4 (Node 20) |
| CI | GitHub Actions: `actions/checkout@v4`, `setup-python@v5`, `setup-node@v4` on ubuntu-latest | — |
| Walkthrough video | Pillow for cards, `edge-tts` (en-GB-RyanNeural) for narration, ffmpeg for H.264/AAC | Pillow 12.3.0, edge-tts 7.4.2, ffmpeg 6.1 |

The runtime dependencies are PySide6, `certifi` and, on Python 3.10, `tomli`. Apart from those, the relay and the
GitHub client use only the standard library.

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
actions without a restart. The Reviews page
Pause switch is the immediate per-session control.

## Repository layout

```
src/gitkeeper/
  relay/      state machine, verdicts, packets, prompts, config, store, poller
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
