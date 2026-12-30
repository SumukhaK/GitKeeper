# Design brief: the living title bar (GitKeeper v0.2.1), second version

For Kimi K3.1 Pro. This is a design task. You write three drawings into this folder and change nothing
else in the repository.

## What the owner wants (30 Dec 2026)

> "add some graphics and animations on the title bar as well, lets keep some minimum glossy, dark effects like a katana
> shining in the dark or kitsune breathing slow fire or something similar. have 2-3 styles switching between them"

After seeing a plain orange gradient with a white light sliding across it:

> "pale colors and the white light walked around like a zombie, look up glossy water drop animations and
> effects on dribble or some other top ui/ux sites, this is not windows xp era"

So: **black, wet, glossy, alive.** It should look like a close-up film of a real material: lacquer, ink, water,
steel, molten glass. You have creative freedom in what it is and what it does. The bar is the front page of a design site.

## References

Looked at on 30 Dec 2026, as still pictures. For the feeling only: copy no artwork, shape or code.

| Reference | What makes it good |
| --- | --- |
| [Agency hero, Nadnova](https://dribbble.com/shots/27475335-Digital-Product-Agency-Dark-Hero-UI) | Folds of glossy black. You see no surface, only thin violet and blue light along the folds. Text sits on it with ease. |
| [Chromatic Liquid Orb, D. Cherkaoui](https://dribbble.com/shots/27165622-Chromatic-Liquid-Orb) | Clear liquid over black water with faint rings. Nearly everything is black; the colour is in the last few pixels of the edge. |
| [Liquid Glass Form, D. Cherkaoui](https://dribbble.com/shots/27727081-Liquid-Glass-Form) | One small hard highlight and broken rainbow edges are enough to say "glass". |
| [Liquid AI sphere, G. Kuznetsov](https://dribbble.com/shots/25338601-Liquid-AI-sphere-by-Gleb-Kuznetsov) | Light wraps round a volume. It turns in itself and doesn't travel. |
| [Ferrofluid, K. Sztarcsak](https://dribbble.com/shots/26136134-Ferrofluid-black-liquid-experiment) | Black on black, readable through sharp reflections of a window, stretched by the shape. |
| [Sign-in window, Roobinium](https://dribbble.com/shots/26536796-Liquid-Glass-UI-Modal-Window) | Liquid metal peeks in from the edges. The controls keep the quiet middle. |
| [Liquid glass grid, Codrops](https://tympanus.net/codrops/2026/09/08/building-an-infinite-liquid-glass-grid-with-three-js-webgpu-and-tsl/) | An article: the glass has no geometry. A flat plane and a shader do it all, as here. |

What they share, and what cheap effects lack:

1. **Light shows a form.** A highlight exists because a curved surface mirrors a lamp. It bends, stretches and breaks with that
   surface. A gradient that slides over a flat strip is the zombie: never do that.
2. **Mostly black.** At least 80% of the band is near `#050505`. The colour is saturated and deep, in thin places.
3. **Clean edges beside soft ones.** A crisp core with a soft fall-off. All soft looks like fog, all crisp like clip art.
4. **Refraction.** A drop shows what is behind it, upside down, and splits red from blue a little at the rim.
5. **Weight.** Liquid gathers, hesitates, lets go, overshoots once and settles. Two drops pull a neck before they join.
   Nothing moves at a constant speed, and nothing crosses the whole window.
6. **Depth.** A contact shadow, a dark rim, light that gathers on the far side.

## The canvas

A band across the top of the window, as wide as the window (720 to 1600 px and more). Its height is the window's title strip,
**25 px on the owner's PC and up to 32 px elsewhere**, plus GitKeeper's header, 48 px. So 73 to 80 px. Read `size`, don't assume.

| Part | What lies on top of your drawing |
| --- | --- |
| The strip, the top 25 px | Empty, except for the three window buttons in the last 140 px on the right. **Your stage.** |
| The header, the next 48 px | A small fox-head logo at x 20 to 40, "GitKeeper", three tabs up to about x 390, and the account, a switch and Close in the last 310 px. The middle is free in a wide window and gone at 720 px. |

Below is the page, `#0E0E0D`. The drawing melts into it: at the bottom of the band it is exactly that colour. A drop may hang
a few pixels into the header in the free middle.

Colours: ink black `#050505` to `#1E1E1C`; ember `#FF6B2C` (the logo), `#E4633F`, `#F2B544`; deep indigo and violet as the cold counterlight;
paper white `#ECE7DC` only for the smallest highlights. **No pastels, no beige or grey patches, no greens and no plain red**: green means
working and red means a problem in GitKeeper, and red drips look like blood.

## Three styles, one family

GitKeeper picks the style by what it is doing and cross-fades in about 1.5 s. All three share the same black, the same lamps and the
same speed of time, so that the change looks like one material that wakes up. The owner may also fix one style, so each must be good all day.

| File | When | Mood |
| --- | --- | --- |
| `Rest` | Nothing runs, or it waits | Blade-steel and still black water. Almost nothing happens; when it does, you are glad you saw it. |
| `Work` | A model builds, fixes or reviews | Slow fire inside black glass, at the pace of a sleeper's breath. |
| `Turn` | The owner is needed, or a pull request is ready | Yours to invent. It invites and doesn't alarm. |

## Two working examples

Open these first. They are **technique, not design**: don't hand in a variation of them, go further.

- `Surface.frag`: a height field, its slope, and two lamps seen in it. That is all it takes to get folds of black lacquer.
- `Drops.frag`: clear drops over that surface, with refraction, colour split, a dark rim, a shadow, and two drops that join.

## Rules

1. **Text wins.** Behind the words of the header (the lower 48 px, x 0 to 400 and the last 320 px) and behind the window buttons,
   nothing brighter than `#3A3633` at any moment. The stage and the free middle may shine.
2. **Quiet.** No flashing: nothing gets bright and dark again within half a second. An animated fox, Kitsune, walks about just below.
   She is the star. Draw no animal, no person and no object with a face here.
3. **Cheap.** One pass, one `ShaderEffect` per style, no textures, no loops longer than 8, no noise with more than 3 octaves. At most
   about 25 evaluations of your height or distance functions per pixel, as in `Drops.frag`. It must look good at 24 steps a second.
4. **Original.** Nothing copied, traced or named after a film, series, game or brand.
5. No text, no mouse or key handling, no Timer or Animation: everything comes from `clock`.

## How a style is built

`Rest.frag` with `Rest.qml`, and the same for Work and Turn. Keep the uniform block and the QML exactly as in the examples: `clock` in seconds,
`size` in pixels. GitKeeper moves the clock. In the QML you set:

- `loopSeconds`: 20 to 40. The picture at the end equals the picture at 0. Use whole multiples of the loop in every sine, and close every one-time event.
- `stillAt`: the most beautiful moment. It is the only picture when motion is off.
- `moving(t)`: false while nothing changes at `t`, so that GitKeeper stops drawing. In `Rest`, that is at least half of the loop.

GLSL 440, Vulkan style. Compile: `pyside6-qsb --glsl "100 es,120,150" --hlsl 50 --msl 12 -o Rest.frag.qsb Rest.frag`. Draw it under a stand-in for the header:
`python preview.py Rest.qml out`. If PySide6 isn't installed where you are, don't install it: write carefully, and leave the `.qsb` files out. They will be
compiled and looked at elsewhere, and you get the errors and pictures back for a second round.

## What to hand in

1. `IDEAS.md`: the brainstorm first, eight to ten ideas in one or two sentences each, wild ones too. Then the three you chose and why, what happens second by second in
   one loop, and up to three ideas for later.
2. `Rest.frag`, `Rest.qml`, `Work.frag`, `Work.qml`, `Turn.frag`, `Turn.qml`. Up to about 130 lines for a shader, with short comments.

Before you finish, go through the six points under References for each style, in writing, at the end of `IDEAS.md`. Then stop. Don't edit any other file.
