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

| Rank | Issue | Title | Depends on | Lane | Why here |
| --- | --- | --- | --- | --- | --- |
| 1 | [#250](https://github.com/SumukhaK/GitKeeper/issues/250) | Home: show re-review round count below the kitsune | — | home | Small, independent, visible win. |
| 2 | [#248](https://github.com/SumukhaK/GitKeeper/issues/248) | Data: OpenCode Go quota and per-model usage source | — | relay | Backend for the requested quota scoreboard. |
| 3 | [#249](https://github.com/SumukhaK/GitKeeper/issues/249) | Home: live OpenCode quota scoreboard beside the activity log | #248 | home | The user-facing scoreboard; cannot start before its data source. |
| 4 | [#242](https://github.com/SumukhaK/GitKeeper/issues/242) | First run reaches setup when the relay database cannot open | — | setup | Harden setup before translation work touches that path. |
| 5 | [#225](https://github.com/SumukhaK/GitKeeper/issues/225) | Languages: translate the interface and add a language picker | — | languages | Foundation for every other language slice. |
| 6 | [#230](https://github.com/SumukhaK/GitKeeper/issues/230) | Languages: translate the Settings page | #225 | languages | Broadest remaining English surface after Home. |
| 7 | [#238](https://github.com/SumukhaK/GitKeeper/issues/238) | Languages: translate the first-run setup screen | #225, #242 | languages | Uses the now-stable setup path. |
| 8 | [#231](https://github.com/SumukhaK/GitKeeper/issues/231) | Languages: translate the review cards | #225 | languages | User-facing review flow. |
| 9 | [#234](https://github.com/SumukhaK/GitKeeper/issues/234) | Languages: translate the view-model status text | #225 | languages | Needs catalogue keys in view models/relay. |
| 10 | [#236](https://github.com/SumukhaK/GitKeeper/issues/236) | Languages: translate the update messages | #234 | languages | Uses the template-key pattern from #234. |
| 11 | [#240](https://github.com/SumukhaK/GitKeeper/issues/240) | Languages: first run honours a saved language | #238 | languages | Setup must be translated before it can honour a saved language. |
| 12 | [#244](https://github.com/SumukhaK/GitKeeper/issues/244) | Languages: translate the configuration errors | #236, #238 | languages | Needs both the template-key pattern and translated setup. |
| 13 | [#246](https://github.com/SumukhaK/GitKeeper/issues/246) | Add a system tray icon | #225 | ui | New feature; menu labels should follow the chosen language. |

## Order at a glance

- **Current critical path:** #250 -> #248 -> #249 -> #242 -> #225 -> #230 -> #238 -> #231 -> #234 -> #236 -> #240 -> #244 -> #246.
- **Quota lane:** #248 (data) -> #249 (UI). #250 can run first because it is independent.
- **First-run lane:** #242 before #238/#240, so the setup path is stable before translation touches it.
- **Language lane:** #225 unblocks #230, #231, #238 and #234; #236 follows #234; #244 follows #236 and #238.
- **Historical v1 path:** R1 -> R7 -> R8 -> R12 -> R15a -> R15 -> R16, then R17 -> R18 -> R19. All merged.
- **Historical autopilot path:** A1 -> A4 -> A7 -> A9 -> A10 (A2, A3, A5, A6 alongside). All merged.
