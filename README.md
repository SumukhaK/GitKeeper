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
  <img alt="release: v0.2.2" src="https://img.shields.io/badge/release-v0.2.2-orange">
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

[![Watch the walkthrough](docs/demo-video/thumbnail.png)](https://cdn.jsdelivr.net/gh/SumukhaK/GitKeeper@d9617a228357a9db04330ee46b94f909effb5fc4/docs/demo-video/demo.mp4)

**▶ [Watch the 123-second walkthrough](https://cdn.jsdelivr.net/gh/SumukhaK/GitKeeper@d9617a228357a9db04330ee46b94f909effb5fc4/docs/demo-video/demo.mp4)** (v0.2.2, January 2027), narrated
and captioned. The real app with sample data, showing what is new in v0.2.2:
- Kitsune as the app icon, and how she is drawn now;
- the **Builders** card with a build and a fix at the same time, and what comes next when one of them ends;
- the **Reviewer** card with the pull request that needs you above the review that runs;
- Sarvam Code fixing a pull request, and the checks that start again after its push;
- an approval without proof, which GitKeeper refuses, and **Reset**, which starts the review again;
- Kitsune waiting at the Reviewer card when it's your turn, the merge that only you click, and her nine tails after it.

Scenes and how it was made: [docs/demo-video](docs/demo-video/README.md).

## What's new in v0.2.2

**Home shows two jobs at a time**
- **The Builders card** has one row for the build and one for the fix, each with its own model, step and time. While
  one is running, the other row says what comes next.
- **The Reviewer card** has two rows as well: the review that runs, and the pull request that needs you or comes next.
- **The header of each card** says how its jobs stand, such as "2 working" or "1 blocked".
- **Activity** says "Builder" for everything a fix does.

**Kitsune is drawn anew**
- She has longer legs, taller ears, curved tails with a light tip, and a warm line of light along her back. She is the
  app's icon too.

**Sarvam Code can fix**
- Its fixes now reach the pull request, like its builds do.

**Proof before "done"**
- An approval has to name, for each acceptance criterion of the issue, what shows that it works. GitKeeper refuses one
  that doesn't.

> **Updating from v0.2.1:** close GitKeeper, copy `%LOCALAPPDATA%\GitKeeper` as a backup, then replace the app
> folder. Your model lists stay as they are, and v0.2.1 can still open the data.

## Release plan

| Version | Planned features |
| --- | --- |
| **v0.2.3** | Kitsune's face in the title bar and on the launch screen, and the first fixes for the problems left from v0.2.x. |
| **v0.2.4** | The rest of those fixes. Once you have set up a worker account, GitKeeper pushes with it instead of your own login. |
| **v0.2.5** | Sealed agents: once you switch it on, each agent works in a closed box in Linux and sees only its repository, not your files or your GitHub login. It never goes back to running them directly on Windows by itself; only you can choose that. |
| **v0.3.0** | Telegram remote control from your phone. GitKeeper asks for your OK before each review or fix, which replaces autopilot. |
| **v0.3.5** (in planning) | Add more AI agents yourself, with a short form in Settings. It works for agents that speak the [Agent Client Protocol](https://agentclientprotocol.com), and they run only in the closed box. |
| **v0.4.0** (in planning) | Up to three repositories at the same time, each with its own builder and reviewer, starting with two. See the [feature requirements](docs/three-repositories-frd.md). |

The plan can change. The issues behind each version are in the
[roadmap](https://github.com/SumukhaK/GitKeeper/issues/762).

## Home, first run and connections

The first launch opens a setup screen for your GitHub owner, first repository and required
checks. It writes `config.toml`; restart GitKeeper after saving. Settings → **Repositories**
adds or removes watched projects, and Settings → **Models** shows whether GitHub CLI and OpenCode
are signed in. **Sign in** opens Windows Terminal, or PowerShell where that isn't installed, and
asks for GitHub only when you aren't signed in to it.
OpenCode is listed only when one of your models runs on it.

**Home** is the landing tab. Kitsune walks around on it, the Builders and Reviewer
cards show the work in progress, the activity log shows what GitKeeper is doing, and Start/Stop
control the runtime without a restart. Start checks authentication first; Stop ends the running
model and starts nothing new. The Reviews tab keeps the per-PR detail.

## Choose your models

GitKeeper has no models of its own. It starts a coding tool on your PC, an **engine**, and that tool uses the
accounts you signed in to. Settings → **Models** has two lists, **Build and fix** and **Review**. GitKeeper starts at
the top of a list, and the next model takes over when one reaches its limit.

The lists GitKeeper starts with are for the OpenCode Go plan. With any other account, replace those models before
you press **Start**.

### Path A: OpenCode (the default)

1. Install [OpenCode 1.x](https://opencode.ai/v1/docs/) with `npm install -g opencode-ai@1`. GitKeeper doesn't work
   with OpenCode 2 yet, so `cmd /c opencode --version` must show a version that starts with 1.
2. Run `cmd /c opencode auth login` and pick your provider: Anthropic, OpenAI, Google, OpenRouter, GitHub Copilot,
   OpenCode Go or any other it offers. Run it again for a second provider.
3. In Settings → **Models**, press **Refresh models**. The models of every provider you signed in to appear.
4. Press **Add model** in each list, **Remove** the models you can't use, put the rest in order with ↑ and ↓, and
   press **Save**.

**Local models** (Ollama, LM Studio, llama.cpp) work through an OpenCode
[custom provider](https://opencode.ai/v1/docs/providers/). A model that builds or fixes must be reliable at calling
tools, because it edits files and runs commands. Many small local models aren't; try one on a small task first.

**Sarvam's API** works the same way:

1. Run `cmd /c opencode auth login`, choose **Other**, enter `sarvam` as the provider ID and paste your Sarvam API key.
   The key goes into OpenCode only, never into GitKeeper.
2. Add the provider to OpenCode's own config, `~/.config/opencode/opencode.json`:

   ```json
   {
     "$schema": "https://opencode.ai/config.json",
     "provider": {
       "sarvam": {
         "npm": "@ai-sdk/openai-compatible",
         "name": "Sarvam",
         "options": { "baseURL": "https://api.sarvam.ai/v2" },
         "models": { "sarvam-105b": { "name": "Sarvam 105B" } }
       }
     }
   }
   ```

3. Press **Refresh models** in Settings and add `sarvam/sarvam-105b`.

### Path B: another engine, Sarvam Code

Sarvam Code is Sarvam's own coding tool. It can build, fix and review. GitKeeper starts it inside WSL 2, in the distribution called `Ubuntu`.
The **Build and fix** list is used from the top for builds and fixes, whichever engine a model runs on.
**Reviews don't need OpenCode.** Without it you can leave the **Build and fix** list as it is: Home says that builds
are off, and a pull request that needs a fix waits for a build model.

1. Install Sarvam Code 0.69.1 or later inside Ubuntu.
2. In Settings → **Models**, press **Check again** in the **Engines** card. Sarvam Code should say that it's
   installed. Press **Sign in** in its row, or run `sarvam-code login` in Ubuntu yourself.
3. In the list you want it for, press **Add model**, choose **Sarvam Code** and type the model's name.
   With a wrong name, **Test** fails and shows the names that Sarvam Code offers.
4. Press **Test**. GitKeeper asks the model for a short reply and, for the Review list, checks that it can't write a
   file. Then add it to the list and press **Save**.

A review needs 600 MB of free memory inside WSL, and a build or a fix 1200 MB. With less, GitKeeper goes on to the next model.

Codex CLI, Claude Code and Gemini CLI are planned as engines for later.

### What GitKeeper keeps, and what it never does

- **It stores no provider keys.** Every engine uses its own sign-in. The one key you can save is the optional
  OpenCode Go key, which shows that plan's limits on Home. It lives in Windows Credential Manager.
- **A reviewer changes no files.** Each engine runs reviews read-only, and GitKeeper checks it: it compares
  the review folder before and after, and throws the review away if a file changed.
- **It never merges.** Only you do.

### What the usage card on Home means

The **Usage** card counts only runs that GitKeeper started, per model. Tokens are what the engine reported. The cost
is the engine's own estimate, not a bill, and it can be $0 on a subscription. It says `n/a` when an engine reports
no cost, as Sarvam Code does: Sarvam's Indus credits are counted in your Sarvam account.

## Languages

The interface ships in English, Español, Français, Deutsch and 简体中文. Pick one in
**Settings → General**: it applies as soon as you choose it, and the choice is kept in the local
store (`relay.sqlite3` under `%LOCALAPPDATA%\GitKeeper`), so the next start opens in the same
language. It is a display setting — nothing in your repos, PRs or prompts is translated.

The strings live in one catalogue per language in `src/gitkeeper/ui/i18n.py`, keyed from the
English one: the panel, Home, Reviews and Settings pages read their labels, buttons and
headings from it, and so does the first-run setup screen. A key a translation leaves out falls back to
English. Not translated yet: the live step on the cards, the activity log, and some error and notice lines, which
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

The Python packages have the versions in [`uv.lock`](uv.lock), which CI and the Windows release
install exactly. `pyproject.toml` sets minimums only, so plain `pip` can install newer ones. The other
version numbers are from 3 December 2026.

| Layer | What | Version |
| --- | --- | --- |
| Language | Python (CI runs the tests on 3.12 and 3.10) | 3.12 / ≥ 3.10 |
| Desktop UI | PySide6 (Qt for Python), Qt Quick / QML, Qt Quick Controls "Basic" style | PySide6 6.12.1, Qt 6.12.1 |
| GitHub | GitHub REST API over `urllib` (standard library), token from the GitHub CLI `gh auth token` | gh 2.89 |
| HTTPS | `certifi` CA certificates for `urllib` requests | certifi ≥ 2024.2.2 |
| Storage | SQLite through the standard `sqlite3` module (relay state, events, settings, resting models, run usage) | SQLite 3.53 |
| Config | TOML through the standard `tomllib` (`tomli` on Python 3.10) | tomli ≥ 2.0 on 3.10 |
| Tests | pytest, pytest-qt, pytest-cov | pytest 9.2.0, pytest-qt 4.5.0 |
| Lint and format | Ruff (E, W, F, I, B, UP, SIM, C90, ERA, TID, BLE; line length 100) | ruff 0.17.8 |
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

`pip` doesn't read `uv.lock`, so it installs whatever is newest. To get exactly the versions CI
tests with, use [uv](https://docs.astral.sh/uv/), which puts them in `.venv`:

```powershell
uv sync --locked --extra test --extra ui
.venv\Scripts\activate
```

After a change to the dependencies in `pyproject.toml`, run `uv lock` and commit `uv.lock` with it;
CI fails if the two don't match. Package versions change only in a PR of their own, on an
`upkeep/` branch:

```powershell
uv lock --upgrade                          # everything
uv lock --upgrade-package pyside6          # one package
```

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
