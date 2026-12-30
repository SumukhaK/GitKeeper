# Run 2: three styles

Your ideas for `Katana` and `Breath` stay. The first drawings (now in `kimi-run-1/`) were too small and too flat,
so Claude redrew both from your ideas: `Katana.frag`, `Breath.frag`, pictures `katana.png`, `breath.png`.
They are finished for this run: don't change them. Read them as the level to reach.

**Draw now, in this order:** `Kintsugi`, `Eclipse`, `Pool` (your water; the name `Water` is taken by Claude's drops), each as `Name.frag` and `Name.qml`, as you described them in `IDEAS.md`.
`BRIEF.md` still holds for everything else. Read only `BRIEF.md`, `IDEAS.md`, this file, `Katana.frag`, `Water.frag`.
New since the brief: take the page colour from the uniform `vec4 page`, as these two do. Leave `moving(t)` out.

## What went wrong in run 1, so that it doesn't happen again

1. **Too small.** The strip is only 25 px high. A blade of 12 px or a flame of 6 px reads as a line.
   Go very close: the subject fills 18 to 25 px of the strip and may leave it at the top and the sides.
2. **Flat colour.** Give everything a form: a height, a normal, and lamps mirrored in it. One long soft warm
   light, one dim indigo one. A bright line is only as bright as the lamp that it mirrors.
3. **Detail finer than 3 px turns into dots.** Smallest feature 3 px, every edge softened over 1 px.
4. **Everything alike.** Repeated parts need their own heat and their own moment (a hash per part).
5. **Hard ends.** Nothing starts or stops in the open: it comes from outside the window, or fades into the dark.
6. **A grey step above the line under the header.** Fade the ground from near-black to the page colour over
   y 24 to 67, as `Katana.frag` does.
They also disliked a straight bright line along the top ("looks linear") and liked the uneven dragon's back.
So a bright outline is never a ruler line: let the material shape it.
7. **Too little happens.** In seven pictures spread over the loop, each must differ from the one before at a glance.
   Slow, never sliding across at a constant speed.

## The three

Sumukha likes a style that takes over the whole title bar: "the whole titlebar looking like katana would be nicer".
So in `Katana` the bar itself is the blade, not a picture of one inside it. Do the same: the whole band is the water's
surface, the glazed ceramic, the sky around the disc. Keep the words' ground dark, as `Katana.frag` does.

- **Pool** must not be the drops of `Water.frag` again. It replaces them only if it is better. One dark surface seen from very low, with a slow swell and one drop
  falling now and then: its rings bend the warm lamp's reflection as they pass.
- **Kintsugi:** few seams (3 to 5 across the whole width), 2 to 4 px wide, raised like poured metal with their own
  highlight. The glaze between them is black and mirrors one broad soft window of light that bends at every seam.
- **Eclipse:** only the lower rim of a huge disc hangs into the strip. The corona is thin at the rim and falls off
  softly, with fine uneven streamers. No full circle, no lens flare.

Commit after each style. If budget runs short, two good styles are worth more than three weak ones.
