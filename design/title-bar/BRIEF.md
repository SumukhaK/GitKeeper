# Design brief: the living title bar (GitKeeper v0.2.1)

For Kimi K3.1 Pro. This is a design task. You write drawings in QML into this folder, and change nothing
else in the repository.

## What the owner asked for (30 Dec 2026)

> "add some graphics and animations on the title bar as well, lets keep some minimum glossy, dark effects
> like a katana shining in the dark or kitsune breathing slow fire or something similar. have 2-3 styles
> switching between them, brainstorm it first let kimi do the designs and effects"

So: dark, glossy, little of it, slow. You have the creative freedom. The katana and the slow fire are the
owner's examples; make them your own, and bring a third idea that they didn't think of.

## The canvas

A band across the top of the window, as wide as the window (720 to 1600 px and more) and **80 px high**:

| y | What lies on top of your drawing |
| --- | --- |
| 0 to 32 | The window's title strip. Empty, except for the three window buttons in the last 144 px on the right. **This is your stage.** |
| 32 to 80 | GitKeeper's header: a small fox-head logo at x 20 to 40, "GitKeeper", the tabs Home, Reviews and Settings up to about x 390, and the account, a switch and Close in the last 310 px. The middle is free in a wide window and gone at 720 px. |
| 80 | A thin line, `#2A2927`. Below it is the page. |

The page is `#0E0E0D`, a warm black. Your drawing has to fade into it at the bottom, without an edge.
It must also look finished when only the lower 48 px are shown, because that is the plan if Windows
doesn't let us draw in the strip.

GitKeeper looks like ink on paper: black ink, washi paper, one spark of vermilion. Colours:

- Ink and paper: `#0E0E0D` page, `#161615`, `#1E1E1C`, `#262624`, `#ECE7DC` paper white, `#A9A398`, `#8A857B`
- Fire: `#FF6B2C` the logo's orange, `#E4633F` vermilion, `#F2B544`, `#FBE9B0`. Fox-fire may be blue.
- In-between and darker tones are yours to mix. **Keep away from greens** and from a plain red: in GitKeeper green means
  working or ready, and red means a problem.

## When each style shows

GitKeeper chooses the style by what it is doing, with a slow cross-fade of about 1.5 s:

| Style | When | Mood |
| --- | --- | --- |
| 1. Rest, such as the katana in the dark | Nothing runs, or it waits | Nearly black. A glint now and then, long pauses between. |
| 2. Work, such as slow fox-fire breath | A model builds, fixes or reviews | Warm and alive, breathing at the pace of someone asleep. |
| 3. Yours | The owner is needed, or a pull request is ready to merge | Expectant, a little solemn. Not an alarm. |

The owner may also fix one style in Settings, so each must be good to look at all day. The three belong
together: same light, same darkness, same line.

## Rules

1. **Text wins.** Behind the header's text (y 32 to 80, x 0 to 400 and the last 320 px) and behind the
   window buttons (y 0 to 32, the last 144 px), nothing brighter than `#3A3633` at any moment. The free places may be
   brighter, for a short time.
2. **It is quiet.** No flashing: nothing gets bright and dark again within half a second. Kitsune, the
   animated fox, walks about just below this band. She is the star. So draw **no fox, no animal and no
   person** here. Fire may come from the small logo, or from outside the window.
3. **It costs little.** Move, scale and fade things that are drawn once. Don't change a shape's path while it moves. At
   most about 40 items in a style. Rest is still for at least 80% of its loop. Work may move all the time, but
   must look good at 12 steps a second.
4. **Only** `import QtQuick` and `import QtQuick.Shapes`. Gradients, shapes, clipping, opacity and transforms.
   No ShaderEffect, MultiEffect, Canvas, layers, particles, pictures or other files. (The tests draw without a graphics card.)
5. **Original.** Nothing copied, traced or named after a film, series, game or brand.
6. No text, no characters, no mouse or key handling.

## How a style is built

One file per style: an `Item` that draws everything from one number, `clock`, in seconds. No Timer and no
Animation inside. GitKeeper moves the clock. Then motion off is one still picture, and a test can look at any moment.

```qml
import QtQuick
import QtQuick.Shapes

Item {
    id: root                            // GitKeeper sets width and height
    property real clock: 0              // seconds; set from outside, counts on past one loop
    readonly property real loopSeconds: 24   // it repeats without a jump
    readonly property real stillAt: 3        // the best single picture, for motion off
    function moving(t) { return true }       // false while nothing changes at time t, so GitKeeper can rest
}
```

`Example.qml` shows this contract and nothing more. `preview.py` draws a style under a stand-in for the header, at
900, 720 and 1600 px: `python preview.py Rest.qml /tmp/out`. If PySide6 isn't installed where you are, don't
install it. Write carefully, and your files will be drawn and looked at elsewhere.

## What to hand in

1. `IDEAS.md`: first the brainstorm. Eight to ten ideas, one or two sentences each, wild ones too. Then the three
   you chose and why, what each does second by second in one loop, and up to three "ideas for later".
2. `Rest.qml`, `Work.qml` and `Turn.qml`: the three styles, finished, each under about 120 lines.

Check before you finish: does the loop close without a jump, does it work at any width, is every rule above kept?
Then stop. Don't edit `BRIEF.md`, `Header.qml`, `preview.py` or anything outside this folder.
