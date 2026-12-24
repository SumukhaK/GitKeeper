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
  <img alt="release: v0.1.8" src="https://img.shields.io/badge/release-v0.1.8-orange">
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
> Telegram remote control, is in the [tracker](docs/TRACKER.md). Download the Windows build from
> [Releases](https://github.com/SumukhaK/GitKeeper/releases/latest), or run the source with `py -m gitkeeper`.

[![Watch the walkthrough](docs/demo-video/thumbnail.png)](https://cdn.jsdelivr.net/gh/SumukhaK/GitKeeper@3f388e9ca9b643050833a35e8389a35de8605e22/docs/demo-video/demo.mp4)

**▶ [Watch the 118-second walkthrough](https://cdn.jsdelivr.net/gh/SumukhaK/GitKeeper@3f388e9ca9b643050833a35e8389a35de8605e22/docs/demo-video/demo.mp4)** (v0.1.8, December 2026), narrated
and captioned. The real app with sample data, showing the new pages:
- first-run setup and the fox that opens Home, for a quick start;
- the Queue page: drag a task up, group and arrange the list, and undo;
- the moved task being built while another model reviews;
- **Details** on a stopped build and **Why?** on a blocked pull request;
- the Diagnostics page, and the approved PR waiting for your click on Merge.

Scenes and how it was made: [docs/demo-video](docs/demo-video/README.md).

## What's new in v0.1.8

**A queue you can put in order**
- **The Queue page shows every open task across your repositories**, in the order they will be built. Open it
  from the Builder card or with Ctrl+Shift+Q.
- **Change the order your way:** drag a task or a whole repository, use Alt with the arrow keys, or pick a
  place from **More**. **Arrange** sorts them all: oldest first, take turns, repository by repository, or ready
  tasks first. Ctrl+Z undoes the last change.
- **See what is ready:** the next task, the blocked ones, the one being built now, and how many issues are
  parked. Tasks added since you last opened the queue are marked "New". Filter by repository or by text.
  **Copy worker prompt** moved here from the Builder card: it is under **More**.
- **The Builder card counts the tasks that wait** and says which ones come after the next.

**When something fails, you can see why**
- **Every problem has a Details view:** what happened, what you can do, and a button for it. Behind it are the
  error, the model's reply and the log from that time. **Copy report** makes a bug report to paste.
- **The Diagnostics page lists open and solved problems and the latest model runs**, with each reply and log
  that was kept. Open it from Home, from "3 problems" at the bottom of the window, or with Ctrl+Shift+L.
- **A blocked pull request says why in words**, with a **Why?** button in Reviews and on the Reviewer card.
- A model that no longer exists is named as the reason, instead of a long log line.
- Problems are marked as solved when a later try works, or when the pull request is merged or closed.

**You decide what is kept**
- **Settings → Diagnostics** turns saving replies and logs on or off, sets for how many days, shows the space
  used, and has **Clear**, which deletes the runs and logs and marks every problem as solved.
- **Export** saves the logs and problems as a zip. The model replies are left out unless you add them.

**Clearer Settings and Home**
- **Settings has a side menu** and shows one section at a time.
- Settings accepts a repository address without `https://`.
- Home and the bottom line say "2 open PRs", so they no longer say "queue empty" while tasks wait.

The new pages are in all five languages.

> **Updating from v0.1.7:** close GitKeeper, copy `%LOCALAPPDATA%\GitKeeper` as a backup, then replace the app
> folder. The database format didn't change.

## Release plan

| Version | Planned features |
| --- | --- |
| **v0.1.9** | Windows notifications when GitKeeper needs you. Reviews in four groups and Settings in sections. A calmer look for Home and the popups, and a kitsune taskbar icon. |
| **v0.2.0** | Other AI tools beside OpenCode, starting with Sarvam Code, with a choice of tool for each model. GitKeeper can then run without OpenCode. |
| **v0.2.1** | A new kitsune that walks around Home, climbs the text and has a few surprises. |
| **v0.3.0** | Telegram remote control from your phone. GitKeeper asks for your OK before each review or fix, which replaces autopilot. |

The plan can change. The issues behind each version are in the
[roadmap](https://github.com/SumukhaK/GitKeeper/issues/762).

## Home, first run and connections

The first launch opens a setup screen for your GitHub owner, first repository and required
checks. It writes `config.toml`; restart GitKeeper after saving. Settings → **Repositories**
adds or removes watched projects, and Settings → **Models** shows GitHub CLI and OpenCode
sign-in status with a **Sign in** action for Windows Terminal.

**Home** is the landing tab. The nine-tailed kitsune follows the current stage, the Builder and Reviewer
cards show the work in progress, the activity log shows what GitKeeper is doing, and Start/Stop
control the runtime without a restart. Start checks authentication first; Stop ends the running
model and starts nothing new. The Reviews tab keeps the per-PR detail.

## Languages

The interface ships in English, Español, Français, Deutsch and 简体中文. Pick one in
**Settings → General**: it applies as soon as you choose it, and the choice is kept in the local
store (`relay.sqlite3` under `%LOCALAPPDATA%\GitKeeper`), so the next start opens in the same
language. It is a display setting — nothing in your repos, PRs or prompts is translated.

The strings live in one catalogue per language in `src/gitkeeper/ui/i18n.py`, keyed from the
English one: the panel, Home, Reviews and Settings pages read their labels, buttons and
headings from it, and so does the first-run setup screen. A key a translation leaves out falls back to
English. Not translated yet: the Home headline, the live step on the cards, the activity log, and some error and notice lines, which
come from the Python view models.

## How a review round works

1. A worker opens a PR that links its issue. GitKeeper notices it.
2. CI runs. If it fails, GitKeeper prepares a fix prompt with the failing checks and their
   annotations (up to 3 attempts).
3. CI passes: the fox shows a badge. One click copies a **review packet**: the issue, the
   PR, the CI results, the earlier reviews and the diff, wrapped in your review prompt.
4. You paste it into Claude and paste the reply back. GitKeeper reads the `VERDICT:` line
   and records the review on the PR.
5. **Changes requested:** GitKeeper hands you a ready worker prompt for the same branch.
   The worker pushes, and the round starts again (up to 3 rounds).
6. **Approved:** "ready to merge". **You** click Merge; it's pinned to the reviewed commit.
7. After the merge, GitKeeper closes the linked issue, shows the next open task with its prompt, and goes
   quiet.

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
| [`docs/design/final/`](docs/design/final/README.md) | The agreed design for the next versions of Home, Reviews and Settings |
| [`docs/RELEASING.md`](docs/RELEASING.md) | Bumping the version, tagging and the Windows release build |

## Tech stack

Version numbers are the ones CI and the walkthrough recording ran with on 3 December 2026.
`pyproject.toml` sets minimums only, so newer versions install too.

| Layer | What | Version |
| --- | --- | --- |
| Language | Python (CI runs the tests on 3.12 and 3.10) | 3.12 / ≥ 3.10 |
| Desktop UI | PySide6 (Qt for Python), Qt Quick / QML, Qt Quick Controls "Basic" style | PySide6 6.12.0, Qt 6.12.0 |
| GitHub | GitHub REST API over `urllib` (standard library), token from the GitHub CLI `gh auth token` | gh 2.89 |
| HTTPS | `certifi` CA certificates for `urllib` requests | certifi ≥ 2024.2.2 |
| Storage | SQLite through the standard `sqlite3` module (relay state, events, settings, resting models, run usage) | SQLite 3.53 |
| Config | TOML through the standard `tomllib` (`tomli` on Python 3.10) | tomli ≥ 2.0 on 3.10 |
| Tests | pytest, pytest-qt, pytest-cov | pytest 9.1.1, pytest-qt 4.5.0 |
| Lint and format | Ruff (E, W, F, I, B, UP, SIM, C90, ERA, TID, BLE; line length 100) | ruff 0.17.6 |
| Guardrails | `tools/pr_guard.py` (size, scope, branch), `tools/codemap.py`, jscpd for copy-paste | jscpd 4 (Node 20) |
| CI | GitHub Actions: `actions/checkout@v4`, `setup-python@v5`, `setup-node@v4` on ubuntu-latest | — |
| Walkthrough video | Pillow for cards, `edge-tts` (en-GB-RyanNeural) for narration, ffmpeg for H.264/AAC | Pillow 13.0.0, edge-tts 7.4.2, ffmpeg 6.1 |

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
General says so when an update changes `pyproject.toml`.

Contributing a task: pick the next issue from the [tracker](docs/TRACKER.md), branch
exactly as the issue says, write the failing tests first, open one PR with verification,
and stop.

Packaged Windows builds are produced by the release workflow; see
[docs/RELEASING.md](docs/RELEASING.md).

## Updates

Settings → General checks for updates. A source checkout compares its branch with its upstream
and can fast-forward a clean tree; it never forces and never restarts itself. A packaged build
without `.git` checks the latest GitHub Release and opens its release page instead. No path
installs or restarts an update without the user.

Home → **Start** checks authentication and starts the loop at runtime; **Stop** ends the
running model and starts nothing new. The **Autopilot** switch in the header panel does the same.
GitKeeper remembers the choice after a restart.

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
