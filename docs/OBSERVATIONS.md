# GitKeeper observations

Live notes from running GitKeeper. Issues stay canonical; this file is for observations only.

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
