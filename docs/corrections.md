# Corrections → rules

Every time an agent is corrected for a mistake that could happen again, it lands
here — and leaves as a check. The order is always:

1. **Rule** — a lint rule, type, test or architecture check that catches new
   occurrences (an `upkeep/` PR).
2. **Clean-up** — remove the old occurrences, so agents stop copying them.
3. **Verify** — make sure an agent can prove the right behaviour (test, screenshot,
   runtime check).

A correction that only ever becomes a sentence in `AGENTS.md` will be made again.

| Date | Mistake | Rule that now catches it | Clean-up PR | Verification |
| --- | --- | --- | --- | --- |
| 2026-12-10 | A UI test returned while a view model's worker thread still ran, so the QObject was destroyed on the worker thread and the suite crashed at random (#403) | `tests/conftest.py::view_models_die_on_the_main_thread` holds every `gitkeeper-*` worker's target until it is joined, and fails a test whose worker is still running | Fix for #403 | 40 runs of `test_settings_viewmodel.py` and 10 full-suite runs without a crash (was 10 of 20 crashing) |
| 2026-12-23 | Tests outside `tests/ui` dropped view models that a worker thread then destroyed, by letting go of them last or by collecting garbage, and CI crashed about once in 270 runs (#744) | `tests/conftest.py::view_models_die_on_the_main_thread` covers every test and pauses garbage collection until the workers have ended; `tests/test_workers.py` checks the pause | Fix for #744 | The `close()` test run 12,400 times without a crash (was 5 crashes and 1 hang in 11,600) |
| 2026-12-23 | The guard delivered a finished worker's result, which started another worker that nobody waited for, and that worker destroyed the view model (#809) | `WorkerTracker.finish` delivers results after each worker and waits for the workers they start; `tests/test_workers.py` checks it | Fix for #809 | The crashing Home test run 400 times without a crash (was 14 crashes in 400) |
| 2026-12-29 | The Add model popup was approved and merged without anyone looking at it, with its button on the window's edge (#1004) | `check_proof` in `tools/pr_guard.py` refuses a changed screen without a `Compared with:` line (#1015) | PR 1010 | The guard run over the popup's own PR 1000: refused |
| 2026-12-29 | The Sarvam Code engine was only tested against a stand-in, and the real program didn't start (#1001) | `check_proof` in `tools/pr_guard.py` refuses a changed engine without a `Real run:` and its output (#1015) | PR 1009 | The guard run over PR 1009: refused |
