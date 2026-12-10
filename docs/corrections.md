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
| 2026-12-10 | A UI test returned while a view model's worker thread still ran, so the QObject was destroyed on the worker thread and the suite crashed at random (#403) | `tests/ui/conftest.py::view_models_outlive_their_workers` holds every `gitkeeper-*` worker's target until it is joined, and fails a test whose worker is still running | Fix for #403 | 40 runs of `test_settings_viewmodel.py` and 10 full-suite runs without a crash (was 10 of 20 crashing) |
