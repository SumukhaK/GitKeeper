# GitKeeper

**A desktop companion that runs the pull-request review relay between your AI reviewer and
your AI workers, so you only read and decide.**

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

> **Status: pre-alpha.** The scope was reset on 2026-11-26 around the review relay
> ([PRD](docs/PRD.md)). v1 was built from small tasks in the [tracker](docs/TRACKER.md); all of them are merged.
> Run it with `py -m gitkeeper`; the end-to-end test on a real PR is next.

[![Watch the walkthrough](docs/demo-video/thumbnail.png)](docs/demo-video/demo.mp4)

**▶ [Watch the 3½-minute walkthrough](docs/demo-video/demo.mp4)** (1 December 2026): narrated,
with subtitles. It shows the app as it works today on a full review round, then the planned
**autopilot**, in which GitKeeper runs review and fixes itself through the OpenCode CLI.
The video still shows the first plan's models (Opus and Sonnet); the models now chosen are
under [Autopilot models](#autopilot-models). Scenes and how it was made:
[docs/demo-video](docs/demo-video/README.md).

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

## What stays human

- **Judgement.** GitKeeper never calls a model. You choose when your reviewer's usage is spent.
- **The merge.** Nothing merges without your click, and never a commit that wasn't reviewed.
- **Your PRs only.** Only PRs you authored, from branches in the same repo, in repos you list.

## Autopilot models

Autopilot (planned, [tracker](docs/TRACKER.md) Phase 6) calls models only through the OpenCode
CLI, and only on the **OpenCode Go** provider, so everything bills to the Go subscription. Log
the CLI in once with `opencode auth login` → **OpenCode Go**. The `opencode/…` provider is
pay-per-token credits and answers `402 Insufficient balance` without them.

| Ladder | Models, in order (all `opencode-go/…`) |
| --- | --- |
| Review | `kimi-k3.1-pro` → `deepseek-v4-pro` |
| Fixes | `deepseek-v4.1-flash` → `deepseek-v4-pro` → `glm-5.3` → `glm-5.3-flash` |

GitKeeper moves down a ladder only when a model reports a quota, rate limit, missing credit or
retired model. Change either ladder in `[autopilot]` in `config.toml`.

<details>
<summary>Every model in the OpenCode Go plan (<code>opencode models opencode-go</code>, CLI 1.19.6, 2 Dec 2026)</summary>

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
| [`docs/TRACKER.md`](docs/TRACKER.md) | The v1 tasks in order; each links an issue with a ready worker prompt |

## Development

Requires Python 3.10+ and, for the desktop UI, PySide6. Developed on Windows.

```powershell
py -m pip install -e ".[test,ui]"
py -m pytest -q
```

Contributing a task: pick the next issue from the [tracker](docs/TRACKER.md), branch
exactly as the issue says, write the failing tests first, open one PR with verification,
and stop.

## Repository layout

```
src/gitkeeper/
  relay/      state machine, verdicts, packets, prompts, config, store, poller
  queue/      GitHub REST client, check and PR snapshot models, error types
  ui/         fox pet, handscroll panel, view models (QML + PySide6)
tests/        mirrors src/
docs/         PRD, technical design, tracker
```

An earlier design (v2: GitKeeper launching workers itself) was retired on 2026-11-30 and its
code removed; see [`docs/TECHNICAL.md`](docs/TECHNICAL.md) §14.
