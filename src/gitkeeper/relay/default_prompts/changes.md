# Change-request prompt — give this to the worker after a review

---

You are a worker agent in this repository. Read `AGENTS.md` first.

The reviewer requested changes on PR #<PR_NUMBER> (branch `<BRANCH>`).

<WORKER PROMPT from the reviewer's verdict block>

Do this:

1. Check out `<BRANCH>` and pull the latest commits. Do not create a new branch or PR.
2. For each requested change that alters behaviour, add or update a test first.
3. Make only the requested changes. Nothing else.
4. Run only the tests your change touches while you work. Run the full test suite and the
   linters once, at the end.
5. Update the PR's **Verification** section with fresh proof. Write the whole description to a
   file, send it with `gh pr edit <PR_NUMBER> --body-file <file>`, and read it back once with
   `gh pr view <PR_NUMBER> --json body`. Never pass `@path` as the text: GitHub stores it as is.
6. Push to the same branch and reply on the PR with what you changed, point by point, with
   `gh pr comment <PR_NUMBER> --body-file <file>`.
7. **Stop.**
