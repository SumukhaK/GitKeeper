# Design brief: the whole app at the level of its title bar (GitKeeper v0.2.1)

For Kimi K3.1 Pro. This is a design task, and you lead it. You write design pages into this folder and change nothing
else in the repository. The owner asked for your opinion, so we want your eye, not agreement with ours.

## What the owner wants (30 Dec 2026)

> "make sure UI/UX of whole app stays consistent, it wont be nice to have amazing title bar and a drop in quality with rest of
> the app s UI/UX, if quality is less in rest of the app, improve it to match titlebar"

> "take kimis opinion for creative and ui/ux work"

GitKeeper gets a living title bar: five styles that take turns, all black and glossy, with an ember light and an indigo counterlight. The pictures here show the **katana**: the whole bar is the blade, and glowing
dragon scales are its upper edge, along the top of the window. The others are Kitsune's slow fire, water, black ceramic with cracks of glowing gold, and an eclipse. Your pages have to suit all five, so borrow
their light and their material, never their motifs: no scales, flames or drops in the page. Of the first sample the owner said "awesome, i love the quality of work". Of an earlier try they said "pale colors ... this is not windows xp era".
Everything below the title bar is still flat. Your job is to make one app of it.

GitKeeper is a Windows desktop app. AI models build code, review it and fix it, and the owner watches, answers and merges.
It is open for hours beside other work. So: **the front page of a design site when you look at it, silent when you don't.**

## The app as it is

The pictures are the real app with sample data, at twice the size.

| Picture | What |
| --- | --- |
| `now/now-home-under-title-bar.png` | **Start here.** The katana above today's Home. The drop in quality is right there at the line. |
| `now/now-home.png` | Home in four situations |
| `now/two-row-cards.png` | Home's two cards as they are planned: two jobs in each. Draw these, not the ones in the picture above. |
| `now/now-reviews-queue.png` | Reviews and Queue |
| `now/now-settings.png` | Settings |
| `now/now-diagnostics-start.png` | Diagnostics, a problem's sheet, the start screen, the first setup |
| `now/now-popups.png` | Popups |

The code is in `src/gitkeeper/ui/qml/` (`Theme.qml` has every colour and size). The approved design of 19 December is in
`docs/design/final/`. The title bar's brief is `design/title-bar/BRIEF.md` on the branch `claude/project-thread-mglmk0`.

## What we found. Do you agree?

Measured or seen in the pictures. **Tell us where we are wrong, and what we don't see.**

1. **No light.** The title bar has two lamps and every form in it catches them. Below it, a surface is one flat fill. Page `#0E0E0D`,
   card `#161615` and popup `#1E1E1C` are only 1.07 and 1.08 to 1 apart, so depth has to come from outlines. There isn't one gradient,
   shadow or lit edge in the app.
2. **Dusty colours.** Green `#9DBB86`, salmon `#EC7B70`, the four pastel letter tiles: exactly the "pale colors" the owner dislikes. The bar's
   ember is deep and saturated, in thin places. Beside a bright green outline, the orange button of the same card fights with it.
3. **Every button is the same outlined box.** Stop, Queue, Back, Refresh, Arrange, four times Details. "More" stands seven times in a list.
   Nothing says what matters. "Chosen" is shown in three ways: an underline, an outline, a grey fill.
4. **State is told three times:** a dot, a coloured outline round the whole card, and the text.
5. **No hierarchy in the type.** Nearly everything is 12 or 13 px. The one sentence the owner opens the app for ("Your turn · #606 is ready to merge") is 20 px
   in an empty strip 84 px high. Sizes from 9 to 23 px are written by hand all over the code, and so are 16 different gaps.
6. **Space is spent wrongly.** On Home titles are cut off ("Show a pai…") above an Activity panel that is mostly empty. Lists end in the middle of a row at the footer.
   In Diagnostics two lists are squeezed into one page.
7. **Standard parts.** The switch, whose black knob is bigger than its track, and the 28 px check box are Qt's own.
8. **Nothing answers.** Pages and states jump. Hovering changes a fill, pressing hardly anything. Only the popups fade in, and they are the best finished part.
9. **The first impression is the oldest page.** The start screen has a flat logo, spaced typewriter letters and a pill. Setup has its own small fields.
10. A plain bug: the sitting fox covers the mark and the first letter of Home's headline. Give her a place of her own.

## What you decide

Surfaces, depth, light, edges, the shades of every colour, type sizes and weights, spacing, alignment, corners, buttons, fields, switches, lists, how state is shown,
what is emphasised, how Home divides its space, what the empty parts look like, small answers to the mouse, and how pages change.

You may contradict the approved design in looks. List each difference plainly, because the owner approved it and has to agree again.

## What stays

- **What is there and what it's called:** three tabs, Queue and Diagnostics as pages with Back, two cards with two rows each on Home, the groups in Reviews, five sections in Settings.
  All words come from `Sample.js`. If something should go, move or merge, say so in `OPINION.md`, and draw it as an extra page if it matters to you.
- **One meaning per colour:** green is working or passed, a second, brighter green is ready to merge, orange is a button or question that waits for the owner, yellow is waiting, red is a problem.
  The shades are yours. State is never told by colour alone.
- **Only the stuck row is marked as a problem,** never the whole card. Both cards are always equally high, and nothing below them jumps.
- **Dark only.** Not a theme with neon, not a game, not a dashboard with charts nobody asked for.
- **Kitsune,** the owner's fox. She is the star of the page and later walks over the cards and sits on their upper edges (so cards need a clear top edge she can sit on). Load her from
  `src/gitkeeper/ui/qml/Kitsune.qml` and don't redraw her: `Kitsune { pose: "sit"; motionEnabled: false }`, 96 x 86. `poses` in that file lists the rest.

## Rules

1. **Text wins.** Text has at least 4.5 to 1 against what lies behind it, at every point of a gradient, and marks and borders that carry a meaning 3 to 1. Nothing under 12 px. Never text on a highlight.
2. **Calm.** The title bar and Kitsune are the only things that move by themselves, besides the small ring of a working job. The page has *still* light. Everything else moves only as an answer to the owner
   or to a change, for at most 250 ms, once. With `motion: false` nothing moves, and every state is still complete.
3. **Cheap.** The title bar redraws the window 24 times a second on a laptop's built-in graphics. So: at most one full-page layer behind everything, no blur of what lies behind a panel, no particles.
   Gradients, 1 px lit edges and drawn shadows are nearly free. `MultiEffect` or a `ShaderEffect` only for small parts or one still background, and the page must still look right without it, because
   some PCs draw without a graphics chip.
4. **The same scene.** The title bar has a warm ember lamp above, a little to the left, and an indigo to violet counterlight from below and behind, always much dimmer. Ember shows there as thin lines along folds,
   never as a filled area. Your surfaces stand in that same light. The bar is calm and dark at its bottom and ends in the page's colour, so if you change the page's black,
   name one value. Decide how the header ends (today it's a hairline). Of a straight bright line along the top of the bar the owner said it "looks linear": let light follow a form and fade, never draw it as a ruler line. Ember is GitKeeper's `#FF6B2C`.
5. **Real parts.** Every control has: rest, hover, pressed, keyboard focus, disabled. A click target is at least 32 px high.
6. **It fits:** from 720 x 500 (cards one below the other under 760 px) to a wide screen, and with German words, about a third longer. Titles may be cut with "…", buttons never.
7. **Fonts on the PC:** Segoe UI and Consolas (Cascadia Mono if it's there). No other font may be needed. If you want one, argue for it in `OPINION.md`: open licence, and what it gains.
8. **Original.** Nothing copied, traced or named after another app or brand. No picture files.
9. **Few rules.** One builder with little time will build this in small steps. Six surfaces and four text sizes that are used strictly beat twenty beautiful exceptions.

## How to draw

QML, Qt 6.12, QtQuick, QtQuick.Shapes and QtQuick.Effects only. Put every value in `Look.qml` and every part in its own file, so that a page holds only layout.

- `Sample.js` has all words and states: `Sample.home[situation]`, `Sample.reviews`, `Sample.queue`, `Sample.settings`, `Sample.merge`. A row with an empty headline stays empty and keeps its height.
- Each page is an `Item` with `property string situation`, `property bool motion: false`, and fills whatever size it gets.
- The top 73 px are the title bar: 25 for the window's own buttons, then 48 for the header. Put the picture `band-900.png` (or `-720`, `-1280`, whichever is next) behind them, stretched to the width. The words, tabs, switch and Close in those 48 px are yours,
  and they must stay readable while the band moves. How the chosen tab is shown is yours to decide. Behind words at x 0 to 400 and in the last 320 px it never gets brighter than `#3A3633`, and in between it may shine. If you move words out of those places, say so in `LOOK.md`.
  Keep the last 145 px of the upper 25 free. That strip is up to 32 px high on other PCs, so make it one value.
- Check: `python design/app-look/preview.py out` draws Home in all situations and sizes without opening a window, and prints QML errors. There, shaders and `MultiEffect` are invisible. **Never use `--screen` and never open a window: the owner is working on that PC.**
  If PySide6 isn't installed where you are, don't install it. Write carefully; the pages are drawn elsewhere, and you get errors and pictures back.

## What to hand in, in two runs

**You are the creative brain, and another model builds.** The owner wants your plan first, so good that a plain coding model can carry it out without taste of its own. So every decision needs an exact value (px, hex, weight, ms)
and one short reason. Words like "subtle", "slightly" or "elegant" are no instruction. Where two readings are possible, choose one.

Your budget is short. **Read little:** this brief, `Sample.js`, `src/gitkeeper/ui/qml/Theme.qml`, and the
pictures in `now/`. Leave everything else named above alone. Don't search the repository, and don't run its tests.
Decide once, write each file once, run `preview.py` once and fix only what it reports.

**Run 1: your opinion, the rules, the plan of every page, and Home.** Write in this order, so that whatever is finished is useful if the budget ends:

1. `OPINION.md`, at most one page. What is weakest, in order; where we are wrong above; what is good and must not be lost. Then two or three directions for the whole app in two sentences each, a wild one too,
   and which one you take and why.
2. `Look.qml` with every value, and `LOOK.md`, at most two pages: what each surface, text size and colour is for and why, how state is shown, one table with the exact five states of each control (button, quiet button, tab, field, switch, check box, list row),
   motion, what never to do, and the list of differences from the approved design. Name the values as in `Look.qml`.
3. `PAGES.md`, at most two pages: Home, Reviews, Queue, Settings, Diagnostics with its sheet, popups, the start screen and setup. For each: what the eye meets first, second and third; the layout in px from top to bottom; which surface and part each thing uses;
   what changes from today and why; what happens at 720 px. Someone who never saw the pictures must be able to draw it.
4. `Home.qml` and only the parts it needs. All situations in `Sample.home` come from the data, so don't draw them one by one.

End `LOOK.md` with four answers of one sentence each: Would someone who sees only the lower half of the window guess what the title bar looks like? Where does the eye land first in "your turn"?
What did you leave out? What is still weaker than the title bar?

**Run 2, only if it's needed:** after the owner has chosen, you may get pictures of all pages, drawn by Claude from your plan, and correct the plan where they fall short.

After a run, stop. Don't edit any file that you didn't write.
