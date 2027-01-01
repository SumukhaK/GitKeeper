# The final design

Agreed with the owner on 19 and 20 December 2026. It brings the earlier designs for the task queue (#527),
error details (#556), engines (#375) and the Home refresh (#534) together. Their behaviour and storage
rules stay; where the looks differ, this page wins. The live version is on
[the design canvas](https://claude.ai/artifact/1teaMRbo26hC8gwqhs4NEn). Tasks and numbers in the pictures
are examples.

| Screen | File |
| --- | --- |
| Home, both cards at work | [home.png](home.png) |
| Home, your turn | [home-your-turn.png](home-your-turn.png) |
| Home, a build stopped, with Details open | [details.png](details.png) |
| Home's cards with two rows, at work and waiting | [two-row-cards.png](two-row-cards.png) |
| Both cards in every state, as agreed in December 2026 with one row | [card-states.png](card-states.png) |
| Queue | [queue.png](queue.png) |
| Reviews | [reviews.png](reviews.png) |
| Settings, Models | [settings-models.png](settings-models.png) |
| Settings, the other sections | [settings-rest.png](settings-rest.png) |
| Kitsune's poses | [kitsune-poses.png](kitsune-poses.png) |
| Kitsune roaming Home, one 52 second loop | [recording](kitsune-roams.gif), [page](kitsune-roams.html) |
| Kitsune's surprises, one 43 second loop | [recording](kitsune-surprises.gif), [page](kitsune-surprises.html) |

## Decisions

1. **Three tabs:** Home, Reviews, Settings. Queue and Diagnostics are pages with a Back button.
2. **Two permanent cards on Home**, Builders and Reviewer, side by side and 150 px high, each with two rows
   (#914 to #923). Builders shows the build, then the fix of a PR; when no fix runs or waits, the second row
   can name the next task in the queue. Reviewer shows the two PRs that matter most: one that waits for the
   owner is always first, then a running review, the review that comes next, and what waits for a fix or CI. A
   running fix never shows there. A row shows the model's name, the repository, the task or PR, one live line
   with how long ago it happened, a timer, and at most two buttons. The header counts what works and what is
   stuck. This replaces the one-row cards in the December 2026 pictures.
3. **The Builders card replaces the Next up card.** With no build running, its first row shows the next task
   of the queue, and Start builder stands in the header (#533).
4. **Live steps are real:** they come from the events OpenCode prints while a model runs. After 5 minutes
   without one, the card says the run may be stuck.
5. **The headline's wording** is the table in #552.
6. **Reviews is grouped:** Needs you, In progress, On its way, Finished today. Copying and pasting by hand
   moves under More.
7. **Details and Why? open one sheet:** what happened, what you can do, then Error, Model output and Log.
8. **Settings has five sections:** Models, Repositories, Notifications, General, Diagnostics.
9. **One meaning per colour:** matcha is working or passed, tokiwa (#2ED573) is ready to merge, shu is a
   button or a question that waits for the owner, kincha is waiting, beni is a problem. The tokens are in
   #527.
10. **The cards and review rows have a thin edge** that shows their state. Other panels have no outline. A
    problem on a card is marked on its own row, never on the whole card, because the other row may work well.
11. **The Autopilot switch is left alone.** The owner plans to remove it. Start and Stop on Home are the
    control.
12. **Dialogs are plain sheets** with one small seal (#535).
13. **Home never lists the models chosen in Settings**, only the ones that ran (#593).
14. **Kitsune is a real fox** who roams Home (#615 to #618). She walks with jointed legs, sits on the cards,
    changes height by stepping on lines of text, and never gets in the way of a click.
