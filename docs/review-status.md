# Let GitHub enforce GitKeeper's review (`gitkeeper/review`)

Without this, GitHub does not know whether GitKeeper approved the commit you are about to merge.
A PR can be merged before GitKeeper reviews it, or after a push GitKeeper never saw (#435).

With it, GitKeeper posts a **commit status** named `gitkeeper/review` on the exact commit it
reviews, and a ruleset makes that status required on `develop`. GitHub then blocks the merge
button until GitKeeper has approved the PR's current head commit.

## What GitHub shows

| When | Status | Text | Link |
| --- | --- | --- | --- |
| The review packet is built (you copy it, or autopilot starts) | pending | GitKeeper is reviewing | the PR's Files tab |
| The verdict is APPROVE | success | Approved: first line of the review | the verdict comment |
| The verdict is CHANGES_REQUESTED | failure | Changes requested: first worker instruction | the verdict comment |
| A started review ends without a verdict | error | Review did not finish: reason | the PR's Files tab |

A new push is a new commit with no `gitkeeper/review` status, so the PR is blocked again until
GitKeeper reviews that commit. GitHub limits the text to 140 characters; GitKeeper shortens it.

Statuses are posted with your own `gh` login, like GitKeeper's other GitHub calls, never with
the worker token ([`worker-token.md`](worker-token.md)).

**Limit:** GitHub accepts a commit status from any account with write access, and a ruleset can
only pin a check to a GitHub App, not to a user. So the worker account (or a worker that runs
`gh api .../statuses/...` with its token) could post a `success` by hand. The check stops merges
that GitKeeper never reviewed by accident; it is not proof against a worker that sets out to
forge it. The merge itself stays yours (`owner-merges-only`), and a forged status would show the
worker account as its creator on the commit's checks list. Closing this fully needs a GitHub App
that posts a check run.

## 1. Opt the repository in

In `config.toml`, above the first `[table]`:

```toml
repositories = ["SumukhaK/GitKeeper", "SumukhaK/Setu-mobile"]
review_status = ["SumukhaK/GitKeeper"]
```

Only listed repositories get statuses. Every entry must also be in `repositories`; removing a
repository in Settings removes it from `review_status` too. Restart GitKeeper after editing.

Opt in **before** you make the check required, and only for repositories where GitKeeper runs.
A required check that nothing posts blocks every PR in that repository.

## 2. Require the check on `develop`

Wait until GitKeeper has posted `gitkeeper/review` at least once (open a PR and let it review),
then on the PC where you are signed in with `gh`:

```powershell
gh api repos/OWNER/REPO/rulesets            # find the protect-develop ruleset id
gh api repos/OWNER/REPO/rulesets/ID > ruleset.json
# In ruleset.json, under the "required_status_checks" rule, add to "required_status_checks":
#   { "context": "gitkeeper/review" }
# and remove the read-only keys (id, source, source_type, created_at, updated_at,
# node_id, _links, current_user_can_bypass).
gh api -X PUT repos/OWNER/REPO/rulesets/ID --input ruleset.json
```

Or in the browser: **Settings → Rules → Rulesets → protect-develop → Require status checks to
pass → Add checks → `gitkeeper/review`**.

Leave `main` alone: the release PR from `develop` to `main` is not reviewed by GitKeeper.

**repo-guard:** if repo-guard manages this repository's rulesets, add `gitkeeper/review` to the
checks it applies to `develop`, or its next apply run removes the check again.

## Turning it off

Remove the check from the ruleset first, then remove the repository from `review_status`.
