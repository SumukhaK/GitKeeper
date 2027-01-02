# GitKeeper — Product Requirements

**Status:** Approved direction, 2026-11-26; **autopilot added 2026-12-01** (below). It replaces
the original pilot design spec (removed; see git history). Technical design: [`TECHNICAL.md`](TECHNICAL.md). Tasks: [`TRACKER.md`](TRACKER.md).

## Problem

I build projects with one reviewer (Claude) and cheaper worker agents (OpenCode, Copilot).
Every pull request goes through the same loop:

> worker opens PR → I copy it to Claude → Claude reviews → I copy the requested changes back
> to the worker → worker updates the PR → repeat until approved → merge → Claude updates the
> tracker, docs and memory → Claude writes the next task prompt.

The reviewing is valuable. The relaying and the bookkeeping are not: they cost my attention
on every round and spend Claude's limited usage on clerical work.

## Goal

GitKeeper runs the relay so that, for each review round, my only jobs are to read and to decide.
The judgement stays with the reviewer and with me.

## Founding principle: prove it works

Work is done when someone checked the real thing, not when it was written. A command with its output,
or a picture of the real screen, counts. A test against a stand-in, a clean compile and the worker's own
summary don't count on their own. What nobody could check is named as not proven.

GitKeeper gives this rule to every builder, fixer and reviewer it starts (`relay/prompts.py`), and the
**PR rules** check refuses a pull request without a Verification section. The idea comes from
[Prove It Works](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-prove-it-works/SKILL.md)
in Lauren Tan's pstack.

## Autopilot (decided 2026-12-01)

The manual relay below stays as the fallback. With **autopilot** on, GitKeeper runs the whole
loop itself through a coding tool on my PC, OpenCode by default, and no Claude app or Claude CLI is involved:

- **Models: any provider OpenCode is signed in to, and Sarvam Code** (ADR 0004). My own
  defaults stay on my OpenCode Go plan (`opencode-go/…`), so nothing is billed per token;
  someone else can pick models from Anthropic, OpenAI, OpenRouter, a local server and so on.
- **Review:** the first available model of the review list I set in Settings. Fable is never used.
  The reviewer only reads the packet.
- **Fixes:** the reviewer's worker prompt (or a CI-fix prompt) goes to the first available
  model of the fix list in Settings, which the builder uses too. The fixer works in its own checkout of the PR
  branch with OpenCode's own permissions and pushes the branch itself.
- **The next model is used only when a model hits its quota or rate limit** (or is
  unavailable). A bad fix is a normal attempt and counts toward the caps.
- **"For the owner" items:** the reviewer decides them and says so on the PR.
- **Merge:** only the owner merges, by clicking Merge with every required check green, pinned
  to the reviewed commit. Neither autopilot nor the builder can merge (auto-merge removed
  2026-12-10).
- **Brakes that always stay:** the 3 CI-attempt and 3 review-round caps (then the PR is
  blocked and I'm notified), one model call at a time, a Pause switch that stops every model
  call, and a PR comment for every review and fix run so I can audit it.

## Who it is for

Me, working alone on my own repositories, on one Windows machine. There are no collaborators.

## The loop GitKeeper runs

1. **PR raised.** A worker opens a PR from a `feature/`, `bugfix/` or `upkeep/` branch that links
   the issue it implements. GitKeeper wakes up for that PR.
2. **CI runs.** If CI fails, GitKeeper hands the failure to the worker to fix (this is the
   *secondary* trigger, capped at 3 attempts). If CI passes, the PR is ready for review.
3. **Review needed.** The desktop pet tells me a review is waiting. One click copies a
   ready-made **review packet**: the PR, its linked issue and acceptance criteria, the diff,
   the CI result, and my standard review instructions.
4. **I review with Claude.** I paste the packet into Claude myself. GitKeeper never calls
   Claude, so Claude's usage stays under my control.
5. **I bring the verdict back.** I paste Claude's reply into GitKeeper. It reads the verdict:
   *approve* or *changes requested*.
6. **Changes requested.** GitKeeper records the review on the PR as a comment and prepares the
   change request for the worker on the same branch. The worker updates the PR and the loop
   returns to step 2. A second review checks the earlier points, the fix and anything serious; small new
   points become follow-ups. After 3 review rounds without approval, GitKeeper stops and asks me what to do.
7. **Approved.** GitKeeper shows "ready to merge". I click Merge. Autopilot never merges.
8. **After merge.** GitKeeper closes the linked issue, also when the PR merged into `develop`. GitKeeper shows the next open issue with a
   ready-to-copy worker prompt. The owner can press **Start builder** to run that one task.

## How work reaches the worker

- **Manual:** GitKeeper prepares the worker prompt and tells me. I paste it into OpenCode or
  Copilot. This works with any worker and any model.
- **Owner-triggered builder (built):** I confirm **Start builder** on Home. GitKeeper claims one
  task, creates `feature/<ticket>-<slug>` from `develop` (or the default branch), runs one worker
  pass, opens one PR with `Closes #N` and **Verification**, and stops. It never merges, never pushes the
  default branch, and never edits docs/status or guardrails. A failed or no-commit run
  reports why and can be started again.

## What I no longer do by hand

- Copy reviews between the reviewer and the worker. GitKeeper prepares both directions.
- Update trackers or status docs after a merge. Status comes from GitHub: issues are the
  tracker, PRs and git history are the record.
- Write the next task prompt. It comes from the next open issue.

Documentation changes only when a decision changes, and always inside the PR that changes it.

## Success criteria

- Each review round costs me at most two pastes and one click.
- A review packet is ready within one minute of CI passing.
- No hand-written status, tracker or "record the merge" updates.
- For every PR I can see the number of review rounds, the CI attempts, and whether it was
  later reverted.

## Not doing

- Calling Claude through the Claude apps or Claude CLI. Autopilot reaches models only through
  the OpenCode CLI.
- Using `claude-fable-*` models.
- Writing docs, trackers or memory updates with AI after a merge.
- Watching repositories the user only collaborates on and doesn't own. Other people can run
  GitKeeper on their own machines with their own model providers (decided 2026-12-10), but
  each person points it only at repositories they own.

## Guardrails that stay

- Only my own PRs, from branches in the same repository, are eligible.
- Workers never merge, approve, force-push, or push to `main`.
- At most 3 automatic fix attempts for CI failures and 3 review rounds per PR before GitKeeper
  stops and asks me.
- Autopilot never merges; only I do.
- Autopilot can be paused at any time; while paused, nothing calls a model.

## Shipped in v0.1.6 (2026-12-20)

- **Reviews build on each other:** every re-review and fix gets the points raised before, and an approval is
  refused while one is open. An interrupted review is picked up again, and I can press Re-review.
- **Home says what is going on:** one headline that names the PR or task and whose turn it is. The usage card
  shows my Go plan first, then only the models that ran.
- **One autopilot control:** the header switch and Start/Stop on Home always agree.
- **Less cleaning up:** GitKeeper closes the issue after a merge into `develop` and removes the work folders
  of finished PRs. A model limit names the model and when it is back.

## Shipped in v0.1.7 (2026-12-23)

- **Home shows who is doing what:** two permanent cards, Builder and Reviewer, name the model, the task or PR,
  the latest real step and the time. Reviews lists a build that is on its way.
- **Stop ends the running model**, and that never counts as a failed try. A build that was cut off is
  reported, and Start builder carries on from its files.
- **Second reviews finish:** they block only on an earlier point, the fix, or something serious. The rest
  becomes follow-ups. A fix that can't fit the PR size limit stops at once.
- **Kept on my computer:** a log file and every model run with its reply, for 14 days or up to 200 MB, without
  tokens or keys. The pages that show them come next.

## Shipped in v0.1.8 (2026-12-24)

- **I set the order of the work:** the Queue page lists the open tasks of all my repositories. I can drag them,
  move them with the keyboard, sort them in four ways and undo. Design: #527.
- **Details behind every problem:** Home, Reviews and the footer lead to what happened, what I can do (with one
  button for it), the full error, the model's reply and the log from around that time. Design:
  [ADR 0005](adr/0005-local-diagnostics.md), #556 and [`design/problem-details/`](design/problem-details/index.html).
- **History:** the Diagnostics page lists open and solved problems and the newest model runs. A blocked PR says
  why in words, with a Why? button.
- **Kept on my computer only:** Settings shows the folder and the space used, how long things are kept, Export
  (.zip) and Clear. Tokens and keys are removed before anything is written.
- **Easy bug reports:** Copy report gives a ready-to-paste GitHub issue.

## Shipped in v0.1.9 (2026-12-25)

- **GitKeeper calls me:** a Windows notification when a PR is ready or blocked, a build stopped, or every model is
  at its limit. A click opens the right page, and Settings turns them off.
- **Reviews in four groups:** Needs you, On its way, In progress and Finished today. One row for each PR shows
  its step and what it waits for.
- **A calmer look:** one line and one button at the top of Home, colours only where they mean something, and
  plain sheets that say what a build or a merge will do.
- **Settings in five sections**, with both model lists side by side and a bar for unsaved changes.
- **One window:** a second start shows the open one. The kitsune is the app icon.

## Shipped in v0.2.0 (2026-12-29)

- **More than one AI tool:** each model runs on its own engine, OpenCode or Sarvam Code. Sarvam Code only reviews in this
  version. Home and Settings name the engines my lists use.
- **Settings shows the engines**, and a model on a new engine is tested before I can add it.
- **A review that changed a file doesn't count**, whichever engine ran it.
- **Prove it works:** every build, fix and review shows that the real thing works, or names what it couldn't prove.
- **Home and Why? tell the truth:** a failed build, GitHub out of reach and the reason of a block are said in words.
- **Less waiting:** a fix starts while the reviewers rest.

## Shipped in v0.2.1 (2027-01-01)

- **Kitsune is a real fox:** she walks around Home, climbs its text, naps, and waits at the Reviewer card when it's
  my turn. She never covers a button and stands still when I turn motion off.
- **She grows with the work:** each repository has its own Kitsune with her own colour, and she goes from one tail to
  nine as builds, reviews, fixes and merges finish.
- **GitKeeper's own title bar**, with five pictures to choose from. I can turn it off.
- **Sarvam Code builds** as well as reviews. Its fixes didn't reach the pull request (#1098) until v0.2.2.
- **Reviews don't need OpenCode.** When the tool that builds isn't there, only builds are off. Home says why, and a
  pull request that needs a fix waits for a build model.
- **It says what is wrong:** settings or data that can't be read, a repository that isn't there, GitHub out of reach,
  and a check that never ran.

## Shipped in v0.2.2 (2027-01-02)

- **Home shows two jobs on each card:** a build and a fix at the same time, and the review that runs beside the pull
  request that needs me or comes next. The header says how the jobs stand.
- **Kitsune is drawn anew** after my picture, and she is the app's icon.
- **Sarvam Code fixes:** its commit reaches the pull request.
- **Prove it works:** an approval has to name its proof, each kind of change asks for the proof that fits it, and CI
  takes pictures of a changed screen and measures the margins of its popups.

## Upcoming: the order of the releases (agreed 2026-12-23)

#762 lists every open issue in the order it is built. In short: fixes in v0.2.3 and v0.2.4,
then sealed agents in v0.2.5 (#1223), then Telegram in v0.3.0.
In planning: adding agents through Settings in v0.3.5, and
[several repositories at a time](three-repositories-frd.md) in v0.4.0. Design of the screens:
[`design/final/`](design/final/README.md).

## Upcoming: Telegram remote control (planned 2026-12-10)

GitKeeper won't run on its own any more: no agent merges, and each step waits for me. To
follow and steer it away from my desk, GitKeeper will message my phone through a Telegram bot
and take a short, fixed list of commands. Design: [ADR 0003](adr/0003-telegram-remote-control.md).
Tasks: TG1–TG11 in [`TRACKER.md`](TRACKER.md).

- **Updates on my phone:** CI results, reviews, a PR ready to merge (with its link), a blocked
  PR and why, and builder results.
- **Commands:** `/status`, `/next` (show the next ready task), `/go` (confirm the step on
  offer), `/cancel`, `/pause`, `/resume`, `/help`. Nothing else is accepted.
- **One step at a time:** after a PR is raised GitKeeper stops and waits for `/next`. Review
  and fix runs also wait for `/go`.
- **Safe by default:** only my own chat, paired once from Settings, is answered. Chat text
  never reaches a model. Merging stays on GitHub. The bot token lives in Windows Credential
  Manager, never in `config.toml`. Telegram is off unless I turn it on.

## Bring your own provider (Phase A shipped 2026-12-10 in v0.1.5, Phase B in v0.2.0)

GitKeeper works with the model accounts people already have, not only the OpenCode Go plan.
Any provider OpenCode is signed in to (Anthropic, OpenAI, Google, OpenRouter, GitHub Copilot,
a local model) can run reviews, fixes and builds. When none of a ladder's models is available,
GitKeeper says so and waits. Home shows the tokens and estimated cost of GitKeeper's own runs
for any provider, and the Go plan limits appear only for Go users. GitKeeper stores no provider
keys. Phase B lets each model run on its own coding tool: Sarvam Code runs reviews, builds
and fixes beside OpenCode, and GitKeeper checks only the tools my lists use. Claude Code, Codex CLI and Gemini CLI come later. Design:
[ADR 0004](adr/0004-bring-your-own-provider.md). Tasks: BYO1–BYO18 in [`TRACKER.md`](TRACKER.md).

## Future: GitKeeper GitHub App (not scheduled, noted 2026-12-10)

Today workers push and open PRs as a separate worker account (`sumukha-bot`) with a classic
token saved in Credential Manager ([`worker-token.md`](worker-token.md), #428), and only the
owner can merge. That is enough while I am the only user. Once other people run GitKeeper,
asking each of them to make a second GitHub account and token by hand doesn't scale, so
GitKeeper will get its own GitHub App.

- **Install per repo:** each user installs the App on the repositories they pick, and can
  remove a repository (or the whole App) at any time to revoke access.
- **Workers act as `gitkeeper[bot]`:** each run gets a short-lived installation token limited to
  that repository and to the permissions workers need (contents, pull requests). No second
  account per user, no long-lived token on disk.
- **Unforgeable review gate:** the `gitkeeper/review` status ([review-status.md](review-status.md),
  #435) can be required from the App only. Today any account with write access, the worker
  account included, could post a fake approval; a status pinned to the App can't be posted by
  anyone else.
- **Workers can't touch protected files:** today only the worker prompt and the token's missing
  `workflow` scope keep a worker away from guard files (`tools/`, `guardrails.toml`), workflows
  and `CODEOWNERS`. From v0.2.5 (#1226), GitKeeper will check a worker's commits before they are
  pushed and refuse any that change those files. Running workers in a sandbox is
  planned for v0.2.5 (#1223).
- **Open question:** how installation tokens are minted. Either a small hosted service holds the
  App's private key and hands out tokens, or each PC holds the private key itself (simpler, but
  every install then carries a key that can act on every installation).

Until then the worker account and token stay the supported setup.

## Open questions

1. The exact text OpenCode prints when a model's quota or rate limit is hit. Autopilot reads
   it from a configurable list until a real sample is recorded.
