# GitKeeper — Tracker

The plan for v1 (the review relay) as small, execution-ready tasks. **Each task is a
GitHub issue whose body is the full worker prompt**: context, acceptance criteria, the
files the worker may change, how to verify, and the exact branch name.

**Status lives in GitHub, not here.** An issue is done when its PR merges with `Closes #N`.
This file only changes when the plan changes.

## How to run a task

1. Pick the lowest-numbered open issue whose dependencies are all closed
   ([open relay-v1 issues](https://github.com/SumukhaK/GitKeeper/issues?q=is%3Aopen+label%3Arelay-v1)).
2. Paste the "Start a task" prompt from [`worker-prompts.md`](worker-prompts.md) with the issue number into OpenCode or Copilot.
3. The worker opens one PR and stops. Review it with the reviewer prompt, send changes back
   with the change prompt, and follow the owner checklist; all three are in
   [`worker-prompts.md`](worker-prompts.md).

Tasks in the same lane can run in parallel with tasks in other lanes once their
dependencies are merged.

## Phase 0: Foundations

| Task | Issue | Depends on | Lane |
| --- | --- | --- | --- |
| R1 Adopt the Vibe-code-Architect core rules | [#54](https://github.com/SumukhaK/GitKeeper/issues/54) | — | setup |
| R2 Python CI: ruff and tests on every PR | [#55](https://github.com/SumukhaK/GitKeeper/issues/55) | R1 | setup |

## Phase 1: Pure relay logic (no I/O; can run in parallel)

| Task | Issue | Depends on | Lane |
| --- | --- | --- | --- |
| R3 Relay state machine | [#56](https://github.com/SumukhaK/GitKeeper/issues/56) | R1 | core |
| R4 Verdict parser | [#57](https://github.com/SumukhaK/GitKeeper/issues/57) | R1 | core |
| R5 Review packet builder | [#58](https://github.com/SumukhaK/GitKeeper/issues/58) | R1 | core |
| R6 Worker prompt builders | [#59](https://github.com/SumukhaK/GitKeeper/issues/59) | R1 | core |

## Phase 2: GitHub I/O

| Task | Issue | Depends on | Lane |
| --- | --- | --- | --- |
| R7 Make the GitHub client synchronous | [#60](https://github.com/SumukhaK/GitKeeper/issues/60) | R1 | github |
| R8 GitHub reads: PR details, issue, diff, annotations, next task | [#61](https://github.com/SumukhaK/GitKeeper/issues/61) | R7 | github |
| R9 GitHub writes: PR comment, squash merge | [#62](https://github.com/SumukhaK/GitKeeper/issues/62) | R7 | github |
| R10 Token from the gh CLI | [#63](https://github.com/SumukhaK/GitKeeper/issues/63) | R1 | github |

## Phase 3: State and loop

| Task | Issue | Depends on | Lane |
| --- | --- | --- | --- |
| R11 Relay store | [#64](https://github.com/SumukhaK/GitKeeper/issues/64) | R3 | core |
| R12 Relay poller | [#65](https://github.com/SumukhaK/GitKeeper/issues/65) | R3, R8, R11 | core |

## Phase 4: UI and a running app

| Task | Issue | Depends on | Lane |
| --- | --- | --- | --- |
| R13 Reviews view model | [#66](https://github.com/SumukhaK/GitKeeper/issues/66) | R4, R5, R6, R9, R11 | ui |
| R14 Reviews page and pet badge | [#67](https://github.com/SumukhaK/GitKeeper/issues/67) | R13 | ui |
| R15a Local config loader | [#100](https://github.com/SumukhaK/GitKeeper/issues/100) | R12 | relay |
| R15 Composition and `python -m gitkeeper` | [#68](https://github.com/SumukhaK/GitKeeper/issues/68) | R12, R14 | ui |
| R15b Per-repository prompt templates | [#111](https://github.com/SumukhaK/GitKeeper/issues/111) | R15 | relay |
| R16 Remove remote config publication | [#69](https://github.com/SumukhaK/GitKeeper/issues/69) | R15 | cleanup |

**v1 is done when** `py -m gitkeeper` shows Setu-mobile's open PRs, a review round trip
(packet → verdict → worker prompt → new push → approve → merge) works end to end, and the
PRD's success criteria hold.

## Phase 5: Retire v2 (decided 2026-11-30)

v2 (automatic worker launch) is retired for good; GitKeeper is the review relay. The
code was removed in three steps. Files a PR deletes outright don't count toward the
size limit (#103).

| Phase | Issue | Depends on | Lane |
| --- | --- | --- | --- |
| R17 Remove the v2 UI pages | [#105](https://github.com/SumukhaK/GitKeeper/issues/105) | R15 | ui |
| R18 Cut the relay loose from v2 | [#106](https://github.com/SumukhaK/GitKeeper/issues/106) | R17 | cleanup |
| R19 Delete the v2 code | [#107](https://github.com/SumukhaK/GitKeeper/issues/107) | R18 | cleanup |

R19 closes [#70](https://github.com/SumukhaK/GitKeeper/issues/70) and the v2 bugs
[#38](https://github.com/SumukhaK/GitKeeper/issues/38),
[#39](https://github.com/SumukhaK/GitKeeper/issues/39) and
[#40](https://github.com/SumukhaK/GitKeeper/issues/40).

## Phase 6: Autopilot (decided 2026-12-01)

GitKeeper runs review and fixes itself through the OpenCode CLI (`docs/TECHNICAL.md` §15).
A1, A2, A3 and A6 can start at once; A1 must run on the owner's machine because it calls
real models.

| Task | Issue | Depends on | Lane |
| --- | --- | --- | --- |
| A1 Record real OpenCode output (runs OpenCode on the owner's machine) | [#118](https://github.com/SumukhaK/GitKeeper/issues/118) | — | autopilot |
| A2 Move owner actions into `relay/actions.py` | [#119](https://github.com/SumukhaK/GitKeeper/issues/119) | — | relay |
| A3 `[autopilot]` config | [#120](https://github.com/SumukhaK/GitKeeper/issues/120) | — | relay |
| A4 OpenCode runner and output parser | [#121](https://github.com/SumukhaK/GitKeeper/issues/121) | A1 | autopilot |
| A5 Model ladders and Pause in the store | [#122](https://github.com/SumukhaK/GitKeeper/issues/122) | A3 | relay |
| A6 Per-PR git worktrees | [#123](https://github.com/SumukhaK/GitKeeper/issues/123) | — | autopilot |
| A7 Autopilot review run | [#124](https://github.com/SumukhaK/GitKeeper/issues/124) | A2, A4, A5 | autopilot |
| A8 Autopilot fix run | [#125](https://github.com/SumukhaK/GitKeeper/issues/125) | A2, A4, A5, A6 | autopilot |
| A9 Driver, auto-merge and wiring | [#126](https://github.com/SumukhaK/GitKeeper/issues/126) | A3, A7, A8 | autopilot |
| A10 Status line and Pause switch in the UI | [#127](https://github.com/SumukhaK/GitKeeper/issues/127) | A9 | ui |
| A11 Model catalog and saved ladders | [#144](https://github.com/SumukhaK/GitKeeper/issues/144) | A7, A8 | relay |
| A12 Model settings on the Settings page | [#145](https://github.com/SumukhaK/GitKeeper/issues/145) | A10, A11 | ui |

**Autopilot is done when** a real PR goes from opened to merged with no owner action:
a Go model reviews, a fixer model pushes the requested changes, the re-review
approves, and GitKeeper merges, with every step visible as a PR comment.

## Phase 7: Current queue (ranked 7 Dec 2026)

Status still lives in GitHub. This table is only the order in which a worker should
take the next open issue; one issue, one branch, one PR.

### Worker queue — take the next one

| Rank | Issue | Title | Depends on | Lane | Why here |
| --- | --- | --- | --- | --- | --- |
| 1 | [#264](https://github.com/SumukhaK/GitKeeper/issues/264) | GitHub account control: sign in on launch, sign out in Settings | — | home | Owner priority: account visibility and switching before other Home work. |
| 2 | [#250](https://github.com/SumukhaK/GitKeeper/issues/250) | Home: show re-review round count below the kitsune | — | home | Small, independent, visible win. |
| 3 | [#248](https://github.com/SumukhaK/GitKeeper/issues/248) | Data: OpenCode Go quota and per-model usage source | — | relay | Backend for the requested quota scoreboard. |
| 4 | [#249](https://github.com/SumukhaK/GitKeeper/issues/249) | Home: live OpenCode quota scoreboard beside the activity log | #248 | home | The user-facing scoreboard; cannot start before its data source. |

### Review/promotion queue — do not start a worker on these

#225, #230 and #231 are already merged into `develop`. The rest are a stacked PR chain
aimed at `develop`; review and promote in this order, then close the linked issues:

| Order | PR | Issue | Base |
| --- | --- | --- | --- |
| 1 | [#235](https://github.com/SumukhaK/GitKeeper/pull/235) | #234 | `develop` |
| 2 | [#237](https://github.com/SumukhaK/GitKeeper/pull/237) | #236 | `feature/languages-status-tokens` |
| 3 | [#239](https://github.com/SumukhaK/GitKeeper/pull/239) | #238 | `feature/languages-update-messages` |
| 4 | [#241](https://github.com/SumukhaK/GitKeeper/pull/241) | #240 | `feature/languages-setup-flow` |
| 5 | [#243](https://github.com/SumukhaK/GitKeeper/pull/243) | #242 | `feature/languages-setup-saved-language` |
| 6 | [#245](https://github.com/SumukhaK/GitKeeper/pull/245) | #244 | `bugfix/first-run-store-unavailable` |
| 7 | [#247](https://github.com/SumukhaK/GitKeeper/pull/247) | #246 | `develop` |

## Phase 8: Telegram remote control (planned 10 Dec 2026)

Phone updates and a fixed set of commands; no merge from Telegram. Design:
[ADR 0003](adr/0003-telegram-remote-control.md). Each issue body is the full worker prompt,
written so DeepSeek or GLM can follow it alone. TG1–TG5 can start at once.

| Task | Issue | Depends on | Lane |
| --- | --- | --- | --- |
| TG1 Telegram Bot API client with token-safe errors | [#381](https://github.com/SumukhaK/GitKeeper/issues/381) | — | telegram |
| TG2 Bot token in Windows Credential Manager | [#382](https://github.com/SumukhaK/GitKeeper/issues/382) | — | telegram |
| TG3 Fixed command parser and sender check | [#383](https://github.com/SumukhaK/GitKeeper/issues/383) | — | telegram |
| TG4 Message texts for phases, builds and /status | [#384](https://github.com/SumukhaK/GitKeeper/issues/384) | — | telegram |
| TG5 `[telegram]` config that refuses a token | [#385](https://github.com/SumukhaK/GitKeeper/issues/385) | — | relay |
| TG6 Pair with the owner's chat | [#386](https://github.com/SumukhaK/GitKeeper/issues/386) | TG3 | telegram |
| TG7 Bot loop: commands, replies, notifications | [#387](https://github.com/SumukhaK/GitKeeper/issues/387) | TG1, TG3, TG4, TG5, TG6 | telegram |
| TG8 Run the bot with the app and send PR updates | [#388](https://github.com/SumukhaK/GitKeeper/issues/388) | TG2, TG7 | relay |
| TG9 Settings view model: token and pairing | [#389](https://github.com/SumukhaK/GitKeeper/issues/389) | TG1, TG2, TG5, TG6 | ui |
| TG10 Telegram card on Settings + README setup | [#390](https://github.com/SumukhaK/GitKeeper/issues/390) | TG9 | ui |
| TG11 Wait for /go before each review or fix run | [#391](https://github.com/SumukhaK/GitKeeper/issues/391) | TG8, #379 | autopilot |

**Telegram is done when** the owner pairs the bot from Settings, gets a phone message for each
PR phase change, starts one task with `/next` + `/go`, sees the PR link when it opens, and a
review run waits for `/go`. Merging still happens only on GitHub.

## Phase 9: Bring your own provider (planned 10 Dec 2026)

Any model provider, and later other agent CLIs, for review, fix and build runs. Design:
[ADR 0004](adr/0004-bring-your-own-provider.md) and #375. Phase A (BYO1–BYO4b) runs every
provider through OpenCode; Phase B (BYO5–BYO11) adds other engines.

| Task | Issue | Depends on | Lane |
| --- | --- | --- | --- |
| BYO1 ADR 0004 and tracker | [#405](https://github.com/SumukhaK/GitKeeper/issues/405) | — | docs |
| BYO2 List models from every provider OpenCode is signed in to | [#406](https://github.com/SumukhaK/GitKeeper/issues/406) | — | relay |
| BYO3 Tell the owner to pick models when none are available | [#407](https://github.com/SumukhaK/GitKeeper/issues/407) | BYO2 | relay |
| BYO4 Record tokens and cost for every run | [#408](https://github.com/SumukhaK/GitKeeper/issues/408) | — | relay |
| BYO4b Home usage for any provider; Go key only for Go users | [#420](https://github.com/SumukhaK/GitKeeper/issues/420) | BYO2, BYO4 | ui |
| BYO5 Engine seam: `Run` request and `OpenCodeEngine` | [#409](https://github.com/SumukhaK/GitKeeper/issues/409) | — | engines |
| BYO6 Engine registry and `engine:model` ladder entries | [#410](https://github.com/SumukhaK/GitKeeper/issues/410) | BYO5 | engines |
| BYO7 Claude Code engine | [#411](https://github.com/SumukhaK/GitKeeper/issues/411) | BYO6 | engines |
| BYO8 Codex CLI engine | [#412](https://github.com/SumukhaK/GitKeeper/issues/412) | BYO6 | engines |
| BYO9 Gemini CLI engine | [#413](https://github.com/SumukhaK/GitKeeper/issues/413) | BYO6 | engines |
| BYO10 Settings engines card and tested models | [#414](https://github.com/SumukhaK/GitKeeper/issues/414) | BYO2, BYO6 | ui |
| BYO11 README: choose your models | [#415](https://github.com/SumukhaK/GitKeeper/issues/415) | BYO2, BYO3, BYO4, BYO4b, BYO10 | docs |

**Phase A is done when** an owner signed in to any OpenCode provider sees its models in Settings,
runs a review on one, is told plainly when no ladder model is available, and sees GitKeeper's
usage on Home; the Go meters and the Go key show only for Go users.

## Order at a glance

- **Worker critical path:** #264 -> #250 -> #248 -> #249.
- **GitHub account lane:** #264 is first; sign-in on launch, real CLI account and sign-out in Settings.
- **Quota lane:** #248 (data) -> #249 (UI). #250 can run after #264 because it is independent.
- **Review lane:** #235 -> #237 -> #239 -> #241 -> #243 -> #245 -> #247; #225/#230/#231 are already in `develop`.
- **Promotion:** after the review chain is merged into `develop`, promote `develop` to `main` and close the linked issues before opening new worker tasks from that lane.
- **Telegram lane:** TG1–TG5 in parallel -> TG6 -> TG7 -> TG8 -> TG11; TG9 -> TG10 alongside TG7/TG8.
- **Provider lane:** BYO1 -> BYO2 -> BYO3; BYO4 -> BYO4b; then BYO5 -> BYO6 -> BYO7/8/9 -> BYO10 -> BYO11.
- **Historical v1 path:** R1 -> R7 -> R8 -> R12 -> R15a -> R15 -> R16, then R17 -> R18 -> R19. All merged.
- **Historical autopilot path:** A1 -> A4 -> A7 -> A9 -> A10 (A2, A3, A5, A6 alongside). All merged.
