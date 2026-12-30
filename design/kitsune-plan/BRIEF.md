# Kitsune: you plan, others may build

You drew this Kitsune and gave her her walk, so nobody knows her better. Eight issues about her are left. The owner wants your creative brain in all of them, even if another, less gifted model builds some. So write down what you see in your head, precisely enough that a model which never saw her can build it without inventing anything.

The owner's words: she is a pet and the artistic part of this app. Surprise them with her character and her antics. Her tail is a must: long, full and expressive in every pose, never squeezed. She comes from the nine-tailed fox of Japanese folklore. The design in the issues is a guideline, not a rule. If your idea is better, use it.

("The owner" is Sumukha.)

## Read
- `issues/698.md` completely, then the other seven issues in `issues/`.
- `src/gitkeeper/ui/qml/Kitsune.qml`, `KitsuneLayer.qml` and `KitsuneGait.js`: what she can do today, with the names that exist.
- `docs/design/final/README.md` only where an issue needs it. Don't read the rest of the project.

## Write
One file per issue in this folder: `698.md`, `699.md`, `617.md`, `700.md`, `618.md`, `701.md`, `1099.md`, `1100.md`. Work in this order and save each one as soon as it's done. Each has at most 90 lines and these headings:

1. **The idea**: two or three sentences on what one sees and feels, and what the surprise is.
2. **Key poses**: for each new pose, real numbers in the coordinates of `Kitsune.qml` (bones, angles, points or path data), what the tail does, ears and eyes.
3. **Timing**: a table with each moment, its milliseconds, its easing and what moves.
4. **Where and when**: which real item she uses, what starts it, how often, and what ends or interrupts it.
5. **How to build it**: which existing states, properties and functions to use, and the new names. No complete code; a few lines where a number or formula is hard to put in words.
6. **Mistakes to avoid**: what would make her look wrong.
7. **Tests**: one line for each behaviour.

Finish with `overview.md`, at most 40 lines: her character in a few sentences, what the eight parts share (names, timings, one tail rhythm), and ideas for later that are too big now.

## Still open from the parts that are built
Give each of these a place in one of the plans, where it fits:
- The jump over the gap between the two cards, at running speed, isn't built yet.
- `freeSpans` in `KitsuneLayer.qml` should drop a span whose end is not after its start (a card narrower than she is).
- When a chosen perch has no room, she may do the same thing twice in a row. She should pick something else.

## Fixed
- She never covers text or a button, takes no mouse or key input, and nothing moves while the page is hidden or motion is off.
- Each issue stays below about 330 changed lines with its tests. Leave out what doesn't fit and put it under ideas for later.
- Keep the acceptance criteria about counting and repositories in #1099 and #1100 as they are. The looks are yours.
- Write only in this folder. Change no code, install nothing, open no window, run no tests, make no pull request.
- The budget is small: read little, think well, write each file once.
