# Design brief: the living title bar (GitKeeper v0.2.1), third version

For Kimi K3.1 Pro. This is a design task. You write moving drawings into this folder and change nothing
else in the repository.

## What the owner wants (30 Dec 2026)

> "add some graphics and animations on the title bar as well, lets keep some minimum glossy, dark effects like a katana
> shining in the dark or kitsune breathing slow fire or something similar. have 2-3 styles switching between them"

After seeing a plain orange gradient with a white light sliding across it:

> "pale colors and the white light walked around like a zombie, look up glossy water drop animations and
> effects on dribble or some other top ui/ux sites, this is not windows xp era"

The owner then saw the example `Drops` in the real header: "awesome, i love the quality of work". That is the level to beat: "the quality of work, amazing, keep that". And:

> "it doesnt always have to be water drop, use japene katana with dragon skin edges that glows in our saffron color we have in our app,
> kitsune breathing fire, take few more samples and keep rotating them on the title bar"

So: **black, glossy, alive, and a small collection that takes turns.** Each should look like a close-up film of a real material: steel, scales, fire, water,
lacquer. You have creative freedom in how. The bar is the front page of a design site.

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

## Five styles that take turns

GitKeeper shows one for about four minutes, then melts into the next in about 2 s, round and round. It doesn't matter what GitKeeper is doing. The owner may
also fix one in Settings, so each must be good all day. They share the same black, the same lamps and the same slow sense of time.

| File | What | Must have |
| --- | --- | --- |
| `Katana` | A blade lies along the strip in the dark, seen very close | Polished steel that mirrors a lamp as it turns by a degree or two; the wavy temper line; along its back or edge a skin of **dragon scales, whose rims glow in saffron**, scale after scale, like embers when someone breathes on them. The light must come from the steel's curve and grain, never a bar that slides along it. |
| `Breath` | Kitsune breathes slow fire | A long, soft tongue of flame that curls, thins and dies in black air, with a hot core and a few sparks. The fire is the hero. She may be there, see below. |
| `Water` | Clear drops, or whatever water does best | Further than `Drops`: weight, necks, one ring on black water. |
| `Wild1`, `Wild2` | Two you invent; give the files good names | Different from the rest and from each other. Not a third liquid. |

**Saffron** is GitKeeper's `#FF6B2C`: that hue in the glow, up to `#F2B544` only where it is hottest, down to a deep burnt orange in the dark.

**Kitsune in `Breath`.** GitKeeper has its own fox, who walks about on the page just below. If you draw her here, she must be recognisably the same one: orange fur `#E8894A`,
darker `#CF7238`, cream `#F6E3C5`, dark brown nose and paws, tall pointed ears, a slim muzzle, a full tail. Her drawing is in `src/gitkeeper/ui/qml/Kitsune.qml` (look at `Head`, and copy its
curves if you like, it is ours). In the band she stays in the dark: a head in profile with a rim of firelight, nearly still, eyes half closed. She must not draw the eye away from the one below. With 25 px of height, a close-up
that is cut off by the window's edge says more than a tiny whole fox. If she doesn't come out beautiful, show only her breath. A poor fox is worse than none.

**The dragon scales** are your own pattern, built from simple curves. Don't trace one.

## Two working examples

Open these first. They show the **technique and the level**: go further, don't hand in a variation of them.

- `Surface.frag`: a height field, its slope, and two lamps seen in it. That is all it takes to get folds of black lacquer.
- `Drops.frag`: clear drops over that surface, with refraction, colour split, a dark rim, a shadow, and two drops that join.

## Rules

1. **Text wins.** Behind the words of the header (the lower 48 px, x 0 to 400 and the last 320 px) and behind the window buttons,
   nothing brighter than `#3A3633` at any moment. The stage and the free middle may shine.
2. **Quiet.** No flashing: nothing gets bright and dark again within half a second. An animated fox, Kitsune, walks about just below.
   She is the star. Besides her in `Breath`, draw no animal and no person here.
3. **Cheap.** One pass, one `ShaderEffect` per style, no textures, no loops longer than 8, no noise with more than 3 octaves. (One exception: up to 32 steps for her outline, skipped for every pixel outside a box around her.) At most
   about 25 evaluations of your height or distance functions per pixel, as in `Drops.frag`. It must look good at 24 steps a second.
4. **Original.** Nothing copied, traced or named after a film, series, game or brand.
5. No text, no mouse or key handling, no Timer or Animation: everything comes from `clock`.

## How a style is built

`Katana.frag` with `Katana.qml`, and so on. Keep the uniform block and the QML exactly as in the examples: `clock` in seconds,
`size` in pixels. GitKeeper moves the clock. In the QML you set:

- `loopSeconds`: 20 to 40. The picture at the end equals the picture at 0. Use whole multiples of the loop in every sine, and close every one-time event.
- `stillAt`: the most beautiful moment. It is the only picture when motion is off.
- `moving(t)`: false while nothing changes at `t`, so that GitKeeper stops drawing. A blade may rest for half of its loop; fire never does.

GLSL 440, Vulkan style. Compile: `pyside6-qsb --glsl "100 es,120,150" --hlsl 50 --msl 12 -o Katana.frag.qsb Katana.frag`. Draw it under a stand-in for the header:
`python preview.py Katana.qml out`. If PySide6 isn't installed where you are, don't install it: write carefully, and leave the `.qsb` files out. They will be
compiled and looked at elsewhere, and you get the errors and pictures back for a second round.

## What to hand in, in two runs

**Run 1:** `IDEAS.md`, `Katana` and `Breath`. `IDEAS.md` starts with the brainstorm: eight to ten ideas in one or two sentences each, wild ones too. Then the two you want as `Wild1` and `Wild2`
and why, and what happens second by second in one loop of each of the five.

**Run 2:** `Water` and the two wild ones, after you have seen pictures of run 1. Superseded by `RUN-2.md`.

Each style is a `.frag` and a `.qml`, up to about 150 lines for a shader, with short comments. Before you finish a run, go through the six points under References for each new style, in writing,
at the end of `IDEAS.md`. Then stop. Don't edit any other file.
