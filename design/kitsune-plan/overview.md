# Kitsune: the little guardian of finished work

Kitsune is dignified, curious and just vain enough to pretend her mistakes were intentional. She takes the owner's work seriously but not herself: a butterfly can ruin her concentration, a leaf can turn her into teaware, and a merge restores all her ceremonial grandeur. Her tails record a repository's shared history; her colours and marks make each repository a familiar individual.

## Shared language
- `KitsuneLayer.qml` owns `activity`, `now`, `randomSource`, `advance(milliseconds)`, `canAnimate`, `needsOwner`, `obstacles()`, `freeSpans()`, `bodyBox` and `tailBox`; all antics use the same 33 ms clock and fixed-source tests.
- `Kitsune.qml` owns `pose`, `facing`, `phase`, `eyelid`, `earAngle`, `tails`, `FullTail`, and later `fur`, `furDark` and `identityMark`. `KitsuneSurprises.qml` owns only original overlay drawings, never a second clock.
- Existing gait timings stay: walk 0.84 s, run 0.40 s, new trot 0.44 s. Run speed is `31/(0.40*0.40)*0.8`, about 155 px/s, including gap jumps.
- **One idle tail rhythm:** `phase` runs linearly from 0 to 1 in 3600 ms; segment rotation is `7*sin(2*pi*(phase-segment*0.08))` degrees. Walking/running keeps the existing 5/7 degree amplitude and 0.12 lag.
- Every tail keeps all six segments, its original offsets and radii, and its cream tip. Fans rotate complete chains; sleep curls complete outlines; occlusion may hide a tail but nothing scales, crops or shortens it independently.
- Common beats: urgent arrival within 5 s, merge fan 8 s, ordinary/ninth growth 3.2/6 s, repository bow 2 s, three-fox handover 1.8 s, smoke under 1 s.
- Climbs are at most once per minute; Teapot and Fox-fire at most once per hour. Needs-owner always wins, and hidden, minimised or motion-off states run no animation.
- Real mapped items determine every perch, route, sleep spot and effect box. Text, controls and other foxes are obstacles; decoration remains `Accessible.ignored` and input-transparent.

## Ideas for later
- A rare human-shaped transformation whose single slipped tail gives her away, then a flustered return to fox form.
- Temporary growth into a larger guardian only inside a verified empty region, with a graceful shrink before any layout change.
- Busy-lane tail glow (#940), restricted to tails that repository has actually earned.
- Seasonal leaves, rain and snow reactions, plus distinct personalities beyond the six persistent colour-and-mark identities.
- A ninth-tail constellation for a repository milestone, only after the current per-repository growth and three-fox CPU budgets are proven.
