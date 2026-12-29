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

A9's auto-merge milestone is historical: it was removed on 10 December 2026
(TECHNICAL.md decision 12).

**Autopilot is done when** a real PR goes from opened to "ready to merge" on its own:
a Go model reviews, a fixer model pushes the requested changes, and the re-review
approves, with every step visible as a PR comment. Only the owner clicks Merge.

## Phase 7: Home, quota and languages (done Dec 2026)

Account control (#264), re-review count (#250), quota data and scoreboard (#248, #249) and the
language work (#234–#246) are merged into `develop`.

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
provider through OpenCode; Phase B (BYO5–BYO18) adds other engines, Sarvam Code first. Rows marked
done are merged into `develop`.

| Task | Issue | Depends on | Lane |
| --- | --- | --- | --- |
| BYO1 ADR 0004 and tracker — done | [#405](https://github.com/SumukhaK/GitKeeper/issues/405) | — | docs |
| BYO2 List models from every provider OpenCode is signed in to — done | [#406](https://github.com/SumukhaK/GitKeeper/issues/406) | — | relay |
| BYO3 Tell the owner to pick models when none are available — done | [#407](https://github.com/SumukhaK/GitKeeper/issues/407) | BYO2 | relay |
| BYO4 Record tokens and cost for every run — done | [#408](https://github.com/SumukhaK/GitKeeper/issues/408) | — | relay |
| BYO4b Home usage for any provider; Go key only for Go users — done | [#420](https://github.com/SumukhaK/GitKeeper/issues/420) | BYO2, BYO4 | ui |
| BYO5 Engine seam: `Run` request and `OpenCodeEngine` — done | [#409](https://github.com/SumukhaK/GitKeeper/issues/409) | — | engines |
| BYO6 Engine registry and `engine:model` ladder entries — done | [#410](https://github.com/SumukhaK/GitKeeper/issues/410), [#650](https://github.com/SumukhaK/GitKeeper/issues/650) | BYO5 | engines |
| BYO7 Claude Code engine | [#411](https://github.com/SumukhaK/GitKeeper/issues/411) | BYO6, BYO12 | engines |
| BYO8 Codex CLI engine | [#412](https://github.com/SumukhaK/GitKeeper/issues/412) | BYO6, BYO12 | engines |
| BYO9 Gemini CLI engine | [#413](https://github.com/SumukhaK/GitKeeper/issues/413) | BYO6, BYO12 | engines |
| BYO10 Detect engines and test a model on one — done | [#414](https://github.com/SumukhaK/GitKeeper/issues/414) | BYO2, BYO6 | engines |
| BYO10 Settings view model: test and add a typed model — done | [#651](https://github.com/SumukhaK/GitKeeper/issues/651) | #414 | ui |
| BYO10 Engines card in Settings — done | [#652](https://github.com/SumukhaK/GitKeeper/issues/652) | #651 | ui |
| BYO10 Add a model from any engine — done | [#653](https://github.com/SumukhaK/GitKeeper/issues/653) | #652 | ui |
| BYO10 Engine and state in the model lists — done | [#654](https://github.com/SumukhaK/GitKeeper/issues/654) | #653 | ui |
| BYO11 README: choose your models — done | [#415](https://github.com/SumukhaK/GitKeeper/issues/415) | BYO2–BYO4b, BYO10, BYO12–BYO14 | docs |
| BYO12 Shared base for coding-tool engines; throw away a review that changed a file — done | [#572](https://github.com/SumukhaK/GitKeeper/issues/572), [#655](https://github.com/SumukhaK/GitKeeper/issues/655) | BYO6 | engines |
| BYO13 Sarvam Code engine, reviews first — done | [#573](https://github.com/SumukhaK/GitKeeper/issues/573), [#970](https://github.com/SumukhaK/GitKeeper/issues/970) | BYO12 | engines |
| BYO14 Check only the engines the lists use; sign-in on Home without OpenCode — done | [#574](https://github.com/SumukhaK/GitKeeper/issues/574), [#656](https://github.com/SumukhaK/GitKeeper/issues/656) | BYO10 | ui |
| BYO15 Notice when an engine was updated | [#575](https://github.com/SumukhaK/GitKeeper/issues/575) | BYO10 | engines |
| BYO16 Sign in to an engine from Settings | [#578](https://github.com/SumukhaK/GitKeeper/issues/578) | BYO10, BYO14 | ui |
| BYO17 Per-engine timeouts, limit phrases and roles in config | [#576](https://github.com/SumukhaK/GitKeeper/issues/576) | BYO6, BYO10 | engines |
| BYO18 Home usage rows name models the way their engine does | [#577](https://github.com/SumukhaK/GitKeeper/issues/577) | BYO6 | ui |

**Phase A is done when** an owner signed in to any OpenCode provider sees its models in Settings,
runs a review on one, is told plainly when no ladder model is available, and sees GitKeeper's
usage on Home; the Go meters and the Go key show only for Go users.

## Phase 10: Problem details and logs (shipped in v0.1.8)

Keep the one-line status; put the explanation, the full error, the logs and the model's
output one click behind it. Design: [ADR 0005](adr/0005-local-diagnostics.md),
[`design/problem-details/`](design/problem-details/index.html) and #556. ED1 to ED4 shipped in v0.1.7 and
the rest in v0.1.8.

| Task | Issue | Depends on | Lane |
| --- | --- | --- | --- |
| ED1 Diagnostics log file, redaction and crash tracebacks | [#557](https://github.com/SumukhaK/GitKeeper/issues/557) | — | relay |
| ED2 Problems store: schema v5 | [#558](https://github.com/SumukhaK/GitKeeper/issues/558) | — | relay |
| ED3 Explanation catalog | [#559](https://github.com/SumukhaK/GitKeeper/issues/559) | — | relay |
| ED4 Model run archive | [#560](https://github.com/SumukhaK/GitKeeper/issues/560) | ED1, ED2 | relay |
| ED5 Record a Problem wherever GitKeeper fails | [#561](https://github.com/SumukhaK/GitKeeper/issues/561) | ED2, ED3, ED4 | relay |
| ED6 Details sheet from the status line | [#562](https://github.com/SumukhaK/GitKeeper/issues/562) | ED5 | ui |
| ED7 Diagnostics page | [#563](https://github.com/SumukhaK/GitKeeper/issues/563) | ED6 | ui |
| ED8 Reviews: say why a PR is stuck | [#564](https://github.com/SumukhaK/GitKeeper/issues/564) | ED6 | ui |
| ED9 Settings: Diagnostics section and export | [#565](https://github.com/SumukhaK/GitKeeper/issues/565) | ED1, ED4 | ui |

**Done when** every error line in the app has a Details link that explains the failure,
offers the next step and shows the traceback, the model's reply and the log around it, and
nothing of it leaves the computer unless the owner exports it.

## Phase 11: Task queue and Home refresh (planned Dec 2026)

Design: [#527](https://github.com/SumukhaK/GitKeeper/issues/527), with the looks of
[`design/final/`](design/final/README.md). QU1–QU8 are
[#528](https://github.com/SumukhaK/GitKeeper/issues/528)–[#535](https://github.com/SumukhaK/GitKeeper/issues/535).
QU1 to QU6, the Queue page, shipped by v0.1.8, and QU7 and QU8, the calmer look, in v0.1.9.

## Phase 12: Builder and Reviewer cards, and Kitsune (agreed 20 Dec 2026, from v0.1.7)

Design: [`design/final/`](design/final/README.md). HC1 to HC5 shipped in v0.1.7. Kitsune is planned for
v0.2.1; her tasks stay labeled `queued` until the owner relabels them `task`.

| Task | Issue | Depends on | Lane |
| --- | --- | --- | --- |
| HC1 Pass on live steps from a running model | [#607](https://github.com/SumukhaK/GitKeeper/issues/607) | — | relay |
| HC2 Builder card states in the view model | [#608](https://github.com/SumukhaK/GitKeeper/issues/608) | HC1 | ui |
| HC3 Reviewer card states in the view model | [#609](https://github.com/SumukhaK/GitKeeper/issues/609) | HC1, HC2 | ui |
| HC4 Builder and Reviewer cards side by side on Home | [#610](https://github.com/SumukhaK/GitKeeper/issues/610) | HC2, HC3 | ui |
| HC5 Live footer line and On its way in Reviews | [#611](https://github.com/SumukhaK/GitKeeper/issues/611) | HC1, HC2 | ui |
| KI1 Draw her from the side, with a real walk and run | [#615](https://github.com/SumukhaK/GitKeeper/issues/615) | — | ui |
| KI2 Let her roam Home, perch on the cards and chase a butterfly | [#616](https://github.com/SumukhaK/GitKeeper/issues/616) | KI1, HC4 | ui |
| KI3 Use the lines of text as stairs | [#617](https://github.com/SumukhaK/GitKeeper/issues/617) | KI2 | ui |
| KI4 Her surprises | [#618](https://github.com/SumukhaK/GitKeeper/issues/618) | KI3 | ui |

## Order at a glance

- **Across all phases:** [#762](https://github.com/SumukhaK/GitKeeper/issues/762) lists the open issues, release by release.
- **Home lane:** HC1 to HC5 merged; then KI1 -> KI2 -> KI3 -> KI4.

- **Telegram lane:** TG1–TG5 in parallel -> TG6 -> TG7 -> TG8 -> TG11; TG9 -> TG10 alongside TG7/TG8.
- **Problem details lane:** ED1 to ED9 merged.
- **Provider lane:** BYO1 -> BYO2 -> BYO3; BYO4 -> BYO4b; then BYO5 -> BYO6 -> BYO7/8/9 -> BYO10 -> BYO11.
- **Historical v1 path:** R1 -> R7 -> R8 -> R12 -> R15a -> R15 -> R16, then R17 -> R18 -> R19. All merged.
- **Historical autopilot path:** A1 -> A4 -> A7 -> A9 -> A10 (A2, A3, A5, A6 alongside). All merged.
