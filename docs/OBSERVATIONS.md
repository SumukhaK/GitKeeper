# GitKeeper observations

Live notes from running GitKeeper. Issues stay canonical; this file is for observations only.

## 2026-12-09

- v0.1.4 released from `main` (`a8c39b6`, tag `v0.1.4`); local `develop` pulled to `14587f0`.
- Closed #306, #314, #316, #317 and #318 as shipped. They stayed open because `Closes` only
  auto-closes on the default branch.
- Setu-Desktop #50 was merged but stayed in the list while the poller was inside a long #327
  fix run. Restarting GitKeeper cleared it; the poller is single-threaded by design.
- Started #307 (Next-task card). GitKeeper caught a real `##306` bug in the “Next after this”
  label; fixed, and the test now asserts rendered text rather than visibility alone.
- Kitsune animation: the roam glided because the whole item translated with one bob and no leg
  cycle. Replaced with four stepping legs, walk/trot/run gaits, sniff pauses and a run lean.
