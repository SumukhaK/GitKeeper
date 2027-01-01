# GitKeeper observations

Live notes from running GitKeeper. Issues stay canonical; this file is for observations only.

## 2027-01-02

- v0.2.2 prepared from `develop` (6257baf) and tested as the packaged Windows app, on copies of the data folder. Free
  OpenCode models made two builds (test pull requests #1211 and #1212, never merged) and two reviews of #1212: one
  approved it, one asked for a change. A build and a fix ran at the same time.
- Sarvam Code made a real fix: its commit a9efea0 reached #1212 (#1098). The request for it was put into the copied
  data by hand. On #1211 it ran the whole test suite in Ubuntu first, hung in it, and was stopped after 8 minutes.
- Also Stop during a build, a fix and a Sarvam Code run, the merge window (cancelled), a first start, a broken settings
  file, no connection, no OpenCode or GitHub CLI, tray, Queue, the "ready to merge" notification (the state was set by hand), every Settings page,
  a change of language while the app runs, and every page in 5 languages at two window sizes. v0.2.1 opens the data of
  v0.2.2.
- With Home open for 33 minutes, memory stayed level at 189 MB, beside 192 MB for v0.2.1.
- Nothing in the app had to be fixed first. One test failed on Windows, because of a font's width (#1207, fixed).
- Can wait: the mark beside Home's headline can contradict it, a card's header counts only the rows it shows, and Stop
  during the first clone says nothing for up to 40 seconds (#1213).
- Not tested: OpenCode Go's models, because the month's allowance was used up; GitKeeper's own Merge button pressed on a
  real pull request; saving the diagnostics file; Windows 11.

## 2027-01-01

- v0.2.1 prepared from `develop` (b31333d) and tested as the packaged Windows app, on copies of the data folder, with
  free OpenCode models: a build, its review, a fix asked for by hand and the second review (#1168, closed without
  merging). Also Stop during a build, a check that never ran, a third refusal, a broken settings file and a broken
  database, no connection, no OpenCode, a repository that isn't there, notifications, tray, Queue, and 9 pages in 5
  languages at two window sizes. The title bar ran for 21 minutes, and v0.2.0 opens the data of v0.2.1.
- One thing was fixed first: with Home open, memory grew by about 110 MB an hour, because each stored picture of
  Kitsune's steps stayed tied to her (#1172). The app was built again from `develop` with the fix (964a9cf). Its memory
  stayed at 209 to 211 MB from minute 9 to minute 30, and her looks, a change of repository and her processor use were
  checked again. v0.2.0 takes about 125 MB. The other parts of the test were not repeated on that build.
- Can wait: Kitsune needs 3 to 8% of one processor core while Home is in front (#1156),
  her outline is a little jagged on Windows (#1162), and some small texts (#1169). Known from before: a fix by Sarvam
  Code never reaches the pull request (#1098), and its used-up budget counts as a failed run, not as a limit (#1104).
- Not tested: OpenCode Go's models, because the month's allowance was used up; Sarvam Code's models; GitKeeper's own
  Merge button on a real pull request; Windows 11. Peek, teapot and the flames at night were only seen in the tests.

## 2026-12-29

- v0.2.0 prepared from `develop` (35456be) and tested as the packaged Windows app, on copies of the data folder, with
  real models: a build and two fixes with a free OpenCode model, and the reviews with Sarvam Code (#1071, closed
  without merging). Also Stop during each kind of run, a failed CI, both kinds of block, GitHub out of reach,
  notifications, sign-in windows, and 11 screens in 5 languages at 720x500.
- Nothing had to be fixed first. Can wait: a damaged settings file ends the app without a word (#1074); one repository
  that GitHub can't find stops the watch of all (#1075); the merge window counts a check that never ran as passed
  (#1082); a quiet model turns red after 5 minutes (#1080); **Why?** is empty after a third verdict by hand while
  Autopilot is off (#1081). The rest is in #1076 to #1085.
- The review of the documents found one more: without OpenCode, **Start** stops everything, reviews with Sarvam Code
  too (#1087).
- Not tested: OpenCode Go's models, because the month's allowance was used up; GitKeeper's own Merge button on a real
  pull request; Windows light mode.
- A test copy with Autopilot on watches every open pull request of the repository, not only the test's own. One that
  stayed open reviewed #1072. Turn Autopilot off and close the copy before leaving it.

## 2026-12-25

- v0.1.9 prepared from `develop` (b26fa25) and tested on Windows with real models, on copies of the data folder: a
  build (#894, opened as #895), its review, Stop, notifications, a second start and the packaged app.
- Nothing had to be fixed first. Can wait: a notification from the packaged app is headed "GitKeeper.exe"; an unclosed
  quote in a check name is saved as typed; Reviews says "idle: nothing to do" while a build runs; a pull request
  merged on GitHub while GitKeeper runs gets no line in Activity; on Windows the full test suite needs
  `QT_QPA_FONTDIR`, or 11 layout tests fail.

## 2026-12-24

- v0.1.8 prepared from `develop` and tested on Windows with real models, on copies of the data folder.
- Found and fixed before the release: a missing model was reported as a usage limit with a long log line (#821),
  and the Queue page listed the task being built twice (#824).
- Can wait: the Queue page takes 6 to 7 seconds to load; dragging doesn't scroll the list; the run list says
  "limit reached" for a missing model; a stopped run leaves empty files.

## 2026-12-23

- v0.1.7 prepared from `develop` (59d6024) and tested on Windows with real models, on a copy of the data folder
  that could only see the test's own issue and PR.
- Stop ended a real build and a real fix within a second. No process was left and no try was counted.
- On #772, round 1 found the three planted gaps. Round 2 checked only those and the fix, and approved. A planted
  duplicate test then became a follow-up instead of a new round.
- If GitKeeper itself crashes or is ended in Task Manager, `opencode.exe` keeps running. Closing the window
  normally ends it.
- Two tests in `tests/ui/test_role_card_qml.py` fail on Windows with `QT_QPA_PLATFORM=offscreen`, which has no
  fonts. They pass in CI and with the real Windows platform.

## 2026-12-20

- v0.1.6 prepared from `develop`: 1373 tests pass, and the trial Windows build starts.
- The usage card (#593) was first called fixed while its second model list was still there. The tests even
  required that list. Check a screen fix on the real screen, with real data, before calling it done.
- A failing test on #622 exposed a timing bug from #606 that had passed CI before: a late status reached Home
  after its store was closed.
- After a build or a fix, the owner's GitKeeper can point at the worker's folder (#580, still open).

## 2026-12-09

- v0.1.4 released from `main` (`a8c39b6`, tag `v0.1.4`); local `develop` fast-forwarded.
- Closed #306, #314, #316, #317 and #318 as shipped. They stayed open because `Closes` only
  auto-closes on the default branch.
- Setu-Desktop #50 was merged but stayed in the list while the poller was inside a long #327
  fix run. Restarting GitKeeper cleared it; the poller is single-threaded by design.
- #327 (Next-task card) took three review rounds. The useful catches were a `##306` label bug,
  a dead ladder guard, and the missing reduced-motion proof.
- #304 recovery work: review failures now return to `review_needed`; a no-push rotates to the
  next worker once before blocking; worker output is kept in `fix_output` events; poll errors
  surface once in the activity log.
- Kitsune animation: the roam glided because the whole item translated with one bob and no leg
  cycle. Replaced with four stepping legs, walk/trot/run gaits, sniff pauses and a run lean.
