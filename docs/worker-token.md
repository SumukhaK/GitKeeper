# A worker token that cannot merge

Workers (OpenCode runs started by **Start builder** or autopilot fixes) run shell commands on
their own. Without this setup they inherit your `gh` and git login, and your login can merge.
Then only a line in the prompt stops a worker from merging a green PR (#428).

With this setup, workers act as a **separate GitHub account** that can push branches and open
or update PRs, and a ruleset lets only you update `develop` and `main`. GitKeeper's own reads
and your merges keep using your `gh` login.

## What GitKeeper does

Before each worker run GitKeeper reads the Windows Credential Manager entry
`GitKeeper/worker-github-token`. If it exists, the worker process (and only that process) gets:

- `GH_TOKEN` set to that token, so every `gh` command it runs acts as the worker account;
- git told to ask `gh` for GitHub credentials (`GIT_CONFIG_*` for that process only), so
  `git push` uses the worker token too, not your Git Credential Manager login.

GitKeeper's own pushes of a worker's commits (a finished build, or commits that a fix left in
its folder) use the same environment. So the worker account needs access to every repository
that GitKeeper builds in, and GitHub refuses a push that changes a workflow. The build or fix
then ends with that reason, and the commits stay in the folder. Cloning and fetching keep your
login. Git hooks never run during
GitKeeper's own git commands, also those in git's settings. If your git settings send pushes to
GitHub over SSH (`insteadOf`), a push with the worker account stops and says so, because SSH
would use your own key.

If the entry is missing, workers run as before, with your login, and the activity log says
`no worker token saved; workers use your own GitHub login`, and for GitKeeper's own push
`no worker token saved; GitKeeper pushes with your own GitHub login`. If Credential Manager
reports an error, the run or the push fails instead of falling back to your login. The token is
never written to the log, the store or `config.toml`.

## Setup (once, about 10 minutes)

1. **Create the worker account.** Sign out of GitHub (or use a private window) and create a new
   account, for example `yourname-worker`. GitHub allows one free machine account per person.
2. **Invite it to every watched repository.** As yourself, in each repository in GitKeeper's
   Settings list: **Settings → Collaborators → Add people**, add the worker account. Sign in as
   the worker account and accept each invitation. Leave out repositories GitKeeper doesn't
   watch; the worker can't reach those.
3. **Create its token.** As the worker account: **Settings → Developer settings → Personal access
   tokens → Tokens (classic) → Generate new token (classic)**.
   - Scope: `public_repo` only (public repositories), or `repo` if a watched repository is
     private. **Do not tick `workflow`**: without it the token cannot push changes to
     `.github/workflows`.
   - A classic token is needed for now: GitHub does not yet let fine-grained tokens write to a
     repository where the account is only a collaborator.
   - Pick an expiry (90 days is reasonable) and copy the token.
4. **Save it in Credential Manager.** In PowerShell or cmd on the GitKeeper PC:

   ```
   cmdkey /generic:GitKeeper/worker-github-token /user:yourname-worker /pass
   ```

   `cmdkey` asks for the password: paste the token. Typing it after `/pass:` would leave it in
   your shell history. Check with `cmdkey /list:GitKeeper/worker-github-token`.
5. **Let only you update develop and main.** As yourself, in each watched repository, add a
   ruleset with the **Restrict updates** rule and only the repository admin role (you) as
   bypass:

   ```
   gh api -X POST repos/OWNER/REPO/rulesets --input - <<'JSON'
   {
     "name": "owner-merges-only",
     "target": "branch",
     "enforcement": "active",
     "conditions": {"ref_name": {"include": ["refs/heads/develop", "refs/heads/main"], "exclude": []}},
     "rules": [{"type": "update", "parameters": {"update_allows_fetch_and_merge": false}}],
     "bypass_actors": [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}]
   }
   JSON
   ```

   Keep this in its own ruleset: your bypass applies to this rule only, so the required checks in
   `protect-develop` / `protect-main` still apply to you.

   While it is active, GitHub shows every open PR as **blocked**, because merging needs your
   bypass. GitKeeper's Merge button works as usual; on github.com tick **Merge without waiting
   for requirements (bypass rules)**; with the CLI use `gh pr merge --admin`. Turn it on only
   once the worker token is saved, since until then every account that can merge is you.

To rotate the token, create a new one and run step 4 again. To stop, delete the entry with
`cmdkey /delete:GitKeeper/worker-github-token`.

## What this does not stop

A worker runs as your Windows user. A model that deliberately works around GitKeeper could still
read your own stored `gh` login. This setup closes the accidental path (a worker that runs
`gh pr merge` because a prompt or a habit says so); full isolation needs a separate Windows user
or a sandbox for workers.
