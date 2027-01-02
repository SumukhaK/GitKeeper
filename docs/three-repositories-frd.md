# Several repositories at a time: feature requirements

**Status:** in planning, as a possible feature for v0.4.0. Nothing is built, and building is not
approved. **Written:** 2 January 2027. **Overview of the work:** [#924], with its parts [#925] to [#940].

This document says what the feature must do, what can go wrong, and what has to be true before the
first line of code. The issues say how each part is built. Where the two differ, this document is
newer, and [What changes in the issues](#what-changes-in-the-issues) lists the differences.

## Summary

Today GitKeeper watches several repositories but works on one thing at a time: one review or fix, and
beside it at most one build. With this feature, up to three repositories work side by side. Each has a
**lane**: one builder, which builds and fixes, and one reviewer.

It starts with **two** lanes. Three are allowed only if the measurement shows that the computer and the
model plan can carry them. One lane stays the default and behaves exactly as GitKeeper does today.

## Problem

- An owner with three active repositories waits. A build takes about 18 minutes and a fix about 11
  (medians of real runs in December 2026), and meanwhile the other two repositories stand still.
- Home has one builder and one reviewer card, so "how is this repository doing?" has no direct answer.

## Goals

1. Work in one repository never waits for work in another, up to the chosen number of lanes.
2. The owner sees at a glance what each repository does and which one needs them.
3. Nothing gets mixed up or lost: no result, commit, message or problem lands in the wrong place.
4. The computer stays usable, and the model plan isn't used up by surprise.

## Not goals

- More than three lanes, or more than one builder or one reviewer in a lane.
- Spending less. The same work costs the same; it only happens sooner, so a plan's limit comes sooner.
- Coordinating changes that span repositories. Blockers between issues are respected, nothing more.
- Spreading lanes over several computers, or over different models on purpose.

## What we know and what we don't

Checked on 2 January 2027 on a laptop with 8 processor cores and 16 GB of memory, and in the cloud.

| Question | Answer | How we know |
| --- | --- | --- |
| Where do the models think? | At the provider. Locally only the tools, git and the tests run | The design |
| Graphics card | Almost nothing; GitKeeper itself used 0% | Measured |
| Processor | Low on average, short peaks during tests. An Android build can fill it | Partly measured |
| Memory | The tightest part. About 4.6 GB was free before any work started | Measured |
| Memory of one real build | **Unknown.** Assumed 0.6 to 1.2 GB for the tool, plus the tests | Estimate |
| Linux (WSL 2) | All of it shares one memory limit, by default half of the computer's | Microsoft's documentation |
| Tests during a build | A sealed build runs only the tests it touches and leaves the whole suite to GitHub | Planned in [#1223] |
| Output of six runs at once | Never mixed in 20 rounds | Trial with stand-ins |
| Stop during six runs | All six ended, in 20 of 20 rounds | Trial with stand-ins, on Linux |
| Twelve writers on the database | No error and nothing lost | Trial |
| Two real builds at once | **Never tried** | |

The trials with stand-ins show that the structure holds. They don't replace the measurement below.

## Before we start

Building starts only when every line is true. The first one that fails stops the plan.

| # | Condition | Where |
| --- | --- | --- |
| G1 | v0.2.4 (fixes), v0.2.5 (sealed agents), v0.3.0 and v0.3.5 (adding agents) are released | Milestones |
| G2 | Linux's memory is handed out by one counter, and too little memory means waiting | [#1229] |
| G3 | An interrupted build in Linux keeps its unfinished work | [#1230] |
| G4 | After a crash, GitKeeper ends its own leftovers on Windows and in Linux, and nothing else | [#783] (done), [#1232] |
| G5 | The step approval of v0.3.0 works, and Autopilot is removed | [#758] to [#761] |
| G6 | The measurement is done and recommends at least two lanes | [#925] |
| G7 | The issues [#926] to [#940] are brought in line with this document and with the code of that day | [#924] |
| G8 | The open decisions at the end of this document are answered | The owner |
| G9 | Pictures of two and three lanes are agreed by the owner | [#938] |
| G10 | The owner says "build it" | The owner |

### The measurement ([#925])

- Real builds and reviews, started the way the released app starts them: sealed, in Linux.
- One worker, then two (one lane), then four (two lanes). Each round is run twice. Six workers only if
  four pass.
- At least one round includes the repository with the heaviest tests, because that one sets the limit.
- It notes the highest memory on Windows and in Linux, free memory, processor load, the time of each
  run, every error, and how much of each plan limit was used.
- One round is interrupted with Stop and one with the computer's sleep.
- **The rule:** the highest number of lanes with at least 2 GB of memory left free, runs at most 1.5
  times as long as alone, and no errors. If that is one, the plan stops.
- It uses the owner's computer and plan, so the owner agrees to the day.

## How it works for the owner

1. In Settings, Repositories, the owner picks **Repositories at a time**: 1, 2 or 3. It counts after a
   restart, like every change there.
2. Home shows one lane per repository: its name, the builder on the left, the reviewer on the right.
3. Each lane asks for its own OK before a step, as v0.3.0 introduces it. An OK names the repository.
4. **Start builder** belongs to a lane and starts the next task of that repository.
5. **Stop** ends everything in all lanes. There is no Stop for one lane.
6. If more repositories have work than there are lanes, one line names those that wait.

## Requirements

**Must** is needed for the release. **Should** can follow later if it turns out to be large.

### Lanes

| ID | Requirement | Level | Issue |
| --- | --- | --- | --- |
| L1 | With 1, everything behaves as it does without this feature | Must | all |
| L2 | With more than one lane, each has one builder and one reviewer. Builds and fixes of a repository never overlap | Must | [#931] |
| L3 | When a build and a fix both wait, the fix goes first | Must | [#931] |
| L4 | A repository with a running model keeps its lane. Free lanes go to the next repository with work, in Settings' order | Must | [#928] |
| L5 | A waiting repository gets a lane as soon as one runs out of work, and is never skipped | Must | [#928] |
| L6 | The number on offer is never higher than the measurement recommends for a computer like this one; choosing more shows a plain warning | Should | [#939] |

### Keeping work apart

| ID | Requirement | Level | Issue |
| --- | --- | --- | --- |
| K1 | Every run has its own id, repository, kind, number and commit, and its own folder and output channel | Must | [#926] |
| K2 | A result counts only for the run that asked for it, and only for the commit it was made from | Must | [#929] |
| K3 | One pull request is never reviewed and fixed at the same time. Its state is read again right before a step starts | Must | [#929] |
| K4 | Two lanes never take the same step, and only a lane's own builder removes its folders | Must | [#929] |
| K5 | A failure is stored and shown for its own repository and pull request only | Must | [#927] |
| K6 | A limit of the model plan rests that model for all lanes. A rest is never shortened by another lane | Must | [#927] |
| K7 | A run that pushed nothing rests the model for that pull request only | Must | [#927] |

### Memory, plan and GitHub

| ID | Requirement | Level | Issue |
| --- | --- | --- | --- |
| R1 | A run reserves its memory before it starts and gives it back however it ends. Without enough, it waits and says so | Must | [#1229] |
| R2 | The same holds for runs on Windows, where the owner uses that fallback | Should | new |
| R3 | Waiting for memory or a plan uses up no review round and no fix attempt | Must | [#1229] |
| R4 | Work is taken in the order it became ready, so no lane starves while another keeps all the memory | Must | new |
| R5 | GitHub is polled by one thread, no more often than today | Must | [#930] |
| R6 | Home says how fast the plan is being used when more than one lane works | Should | new |

### Stop, crash and sleep

| ID | Requirement | Level | Issue |
| --- | --- | --- | --- |
| S1 | Stop ends all runs at once, not one after the other. Nothing is left running after 15 seconds | Must | [#930] |
| S2 | A crash in one lane is reported with its repository, and the other lanes go on | Must | [#930] |
| S3 | After a crash of GitKeeper or Linux, the next start ends leftovers first, then offers each interrupted step again | Must | [#1232] |
| S4 | Finished work is handed over whole or not at all. Unfinished work is kept | Must | [#1230] |
| S5 | The computer doesn't go to sleep by itself during a run. Closing the lid and choosing Sleep still work | Should | new |
| S6 | After waking up, a run that lost its connection ends with a clear reason within its normal time limit and can be started again | Must | new |

### Windows and Linux in step

GitKeeper on Windows is the only one that decides. It owns the database, the list of runs and every
step on GitHub. Linux only runs the tool and returns its output. So there are no two copies of the
state that could drift apart.

| ID | Requirement | Level | Issue |
| --- | --- | --- | --- |
| W1 | Nothing in Linux writes to GitKeeper's database | Must | [#1228] |
| W2 | One channel per run. It carries text only, and its end is the end of the run | Must | [#926] |
| W3 | A run is successful only with a clean end **and** a complete answer. A cut-off answer is a failure, never half a result | Must | new test |
| W4 | Code comes back as one complete package that must fit on the expected commit | Must | [#1228] |
| W5 | If Linux stops, every run in it ends as interrupted. No model rests, and no attempt is used up | Must | new |
| W6 | GitKeeper never shuts Linux down. The owner's own sessions may be running there | Must | [#1232] |

### Screens

| ID | Requirement | Level | Issue |
| --- | --- | --- | --- |
| U1 | One lane per repository; a lane keeps its place while it has one | Must | [#937], [#938] |
| U2 | Only the side that is stuck is marked. Other lanes don't change | Must | [#938] |
| U3 | Every status line, activity row, notification and log line says which repository it is about | Must | [#934] |
| U4 | Three or more runs are counted: "Working · 5 models in 3 repositories" | Must | [#935] |
| U5 | Reviews shows on every pull request who works on it | Must | [#936] |
| U6 | Keyboard focus survives the updates, and a screen reader hears the repository first | Must | [#938] |
| U7 | All texts exist in the five languages | Must | all |
| U8 | Telegram commands and questions name the repository | Must | new |
| U9 | Kitsune shows one tail for each active repository, builder and reviewer | Should | [#940] |

## Edge cases

| Case | What must happen |
| --- | --- |
| **Work** | |
| Two repositories both have a #12 | Each run, line and button belongs to its own repository |
| Only one repository is set up | Home looks as it does today, whatever number is chosen |
| A pull request gets a new commit during its review | The review of the old commit doesn't count, and a new one is offered |
| A pull request is merged or closed during its fix | The fix is ended, nothing is pushed, and the folder is removed afterwards |
| A task waits for an issue in another repository | It stays blocked. The lane takes its next task that can start |
| A repository is removed in Settings while it works | The change counts after the restart. The running work ends normally |
| One repository can't be read on GitHub | Its lane says so, and the others go on |
| **Shared things on the computer** | |
| Two test runs want the same network port | A failed check in one lane must not count against the other. The measurement looks for it; if it happens, the affected repository's tests need a free port |
| Two builds download the same packages | The package tools' own locks are enough, or each repository gets its own cache |
| Two Android builds at once | Only one heavy build runs at a time; the other waits for memory |
| The disk is nearly full | No new run starts, and one message says why |
| **Models** | |
| A plan's limit is reached in one lane | The model rests everywhere. Other lanes finish their runs if the provider lets them |
| The provider refuses several requests at once | It counts as "busy", with a short wait, not as a used-up plan |
| The sign-in expires | One message for all lanes, not one per run |
| All models rest | Every lane says until when |
| **Stop and restart** | |
| Stop during the hand-over of finished code | Either all of it arrives or none, and the unfinished work is kept |
| Stop while a run waits for memory | It leaves the queue and doesn't start later |
| Start right after Stop | New runs wait until the old ones have really ended |
| GitKeeper is started twice | The second start shows the open window, as today |
| An update is ready while models work | It waits until nothing runs |
| Power loss | As after a crash (S3) |
| **Sleep and Linux** | |
| The computer sleeps for hours during a run | S6. The time asleep alone never turns a finished run into a failure |
| The computer sleeps during a push | The next start asks GitHub what arrived before it pushes again |
| Linux is stopped by the owner or an update | W5, and the lanes offer the steps again |
| Linux's own clock is wrong after waking up | Times come from Windows only |
| **The owner** | |
| Three lanes wait for an OK | Each stands on its own lane. On the phone they are separate questions |
| An OK arrives for something that has changed | It is refused with a reason, and the new step is offered |
| The same step is approved on Home and on the phone | It starts once |
| The window is narrow | The two sides of a lane stand one below the other, and Home scrolls |

## How we prove that it works

Each part has its own tests in its issue. On top of that, before lanes can be switched on:

1. **Race tests:** two lanes on one database, with the order forced to the worst case. Needed for K2,
   K3, K4, R1 and the double OK.
2. **Breaking on purpose:** end a run, the whole of Linux and GitKeeper itself at every stage
   (starting, working, handing over, pushing). After a restart nothing is lost, doubled or left running.
   This runs on a test computer or a separate Linux, never where the owner's sessions are open.
3. **A hundred rounds** of six stand-in runs with random delays, failures and Stops. Every result has
   to arrive at its own run.
4. **The real thing:** on Windows, two real repositories work for at least an hour, with one Stop and
   one sleep. Nothing may be left running, and all results are on the right pull requests.
5. **Lane 1 unchanged:** all tests from before pass without being edited.

Every pull request is reviewed by someone who didn't write it.

## Done means

- Two repositories build and review at the same time, and the proof above is in the pull requests.
- With 1 chosen, the owner notices no difference.
- No result, problem or message appeared in the wrong repository during the hour of real work.
- At least 2 GB of memory stayed free, and runs took at most 1.5 times as long as alone.

## Order and release

1. The measurement ([#925]). It can end the plan.
2. Under the surface, each part released with the setting at 1: [#926], [#927], [#928], [#929], [#932], then
   [#930] and [#931].
3. The screens: [#933] to [#938].
4. The proof above, then the setting ([#939]), with 1 as the default and 2 as the highest choice.
5. Three lanes, only if the measurement allows them, and Kitsune's tails ([#940]).

If something goes wrong after the release, setting it back to 1 and restarting is the way back. No
data has to be converted for that.

## Risks

| Risk | What we do about it |
| --- | --- |
| Rare timing errors that tests don't show | Race tests, breaking on purpose, and 1 as the default |
| The computer gets slow or runs out of memory | The measurement, reserved memory, two lanes at first |
| The plan is used up in days | R6, and the measurement says how long it lasts with two lanes |
| v0.2.5 or v0.3.0 change the code under these issues | G7: the issues are read again before building |
| More open questions for the owner at once | Each lane asks for one thing at a time |

## What changes in the issues

Not edited yet. This belongs to G7.

- [#925] measures sealed runs in Linux, with one, two and four workers first.
- [#929] and [#930] speak of Autopilot, which v0.3.0 removes. They then limit the approved steps instead.
- [#939] makes 1 the default and offers 2 at first.
- [#643], [#646] and [#759] offer one step at a time. With lanes, each lane has its own.
- New issues are needed for R2, R4, R6, S5, S6, W3, W5 and U8.

## Open decisions for the owner

1. In a lane, a fix waits for a running build of the same repository. Today the two can run together.
   In return, a review and a fix can. Is that fine? (Proposed: yes.)
2. Do lanes go to repositories by themselves, in Settings' order, or does the owner pick them?
   (Proposed: by themselves.)
3. May GitKeeper keep the computer awake during a run, also on battery? (Proposed: only when plugged in.)

[#643]: https://github.com/SumukhaK/GitKeeper/issues/643
[#646]: https://github.com/SumukhaK/GitKeeper/issues/646
[#758]: https://github.com/SumukhaK/GitKeeper/issues/758
[#759]: https://github.com/SumukhaK/GitKeeper/issues/759
[#761]: https://github.com/SumukhaK/GitKeeper/issues/761
[#783]: https://github.com/SumukhaK/GitKeeper/issues/783
[#924]: https://github.com/SumukhaK/GitKeeper/issues/924
[#925]: https://github.com/SumukhaK/GitKeeper/issues/925
[#926]: https://github.com/SumukhaK/GitKeeper/issues/926
[#927]: https://github.com/SumukhaK/GitKeeper/issues/927
[#928]: https://github.com/SumukhaK/GitKeeper/issues/928
[#929]: https://github.com/SumukhaK/GitKeeper/issues/929
[#930]: https://github.com/SumukhaK/GitKeeper/issues/930
[#931]: https://github.com/SumukhaK/GitKeeper/issues/931
[#932]: https://github.com/SumukhaK/GitKeeper/issues/932
[#933]: https://github.com/SumukhaK/GitKeeper/issues/933
[#934]: https://github.com/SumukhaK/GitKeeper/issues/934
[#935]: https://github.com/SumukhaK/GitKeeper/issues/935
[#936]: https://github.com/SumukhaK/GitKeeper/issues/936
[#937]: https://github.com/SumukhaK/GitKeeper/issues/937
[#938]: https://github.com/SumukhaK/GitKeeper/issues/938
[#939]: https://github.com/SumukhaK/GitKeeper/issues/939
[#940]: https://github.com/SumukhaK/GitKeeper/issues/940
[#1223]: https://github.com/SumukhaK/GitKeeper/issues/1223
[#1228]: https://github.com/SumukhaK/GitKeeper/issues/1228
[#1229]: https://github.com/SumukhaK/GitKeeper/issues/1229
[#1230]: https://github.com/SumukhaK/GitKeeper/issues/1230
[#1232]: https://github.com/SumukhaK/GitKeeper/issues/1232
