"""One real review with the real OpenCode CLI. Reads GitHub, writes nothing there.

python real_review.py <pr> <model> <output folder>     (run inside a GitKeeper checkout)
"""
import dataclasses, re, sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path("src").resolve()))
from gitkeeper.queue.github import GitHubRestClient
from gitkeeper.relay.actions import RelayActions
from gitkeeper.relay.autopilot_review import review_once
from gitkeeper.relay.config import AutopilotConfig, Config
from gitkeeper.relay.opencode import OpenCodeEngine
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.token import gh_token_provider

REPO = "SumukhaK/GitKeeper"
number, model, out = int(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
posted, calls, attached = [], [], []


class ReadOnly(GitHubRestClient):
    def _write(self, *a, **k):
        raise SystemExit("this script must not write to GitHub")

    def get_pr_details(self, repository, n):
        found = super().get_pr_details(repository, n)  # as it stood before its merge
        if n == 1185:  # The demo's own text says what is wrong with it; the reviewer must see it.
            found = dataclasses.replace(found, title="Add a check that draws every screen", linked_issue=None,
                body="Adds the Screens check with its script and tests. No screen looks different.\n\n"
                     "## Verification\n```\n$ python -m pytest -q\n3571 passed, 10 skipped\n```\n")
        return dataclasses.replace(found, is_open=True, is_merged=False)

    def get_commit_diff(self, repository, base, head):
        """PR 1185 without its one QML line, so that only the pictures show what is wrong."""
        parts = re.split(r"(?m)^(?=diff --git )", super().get_commit_diff(repository, base, head))
        return "".join(p for p in parts if number != 1185 or ".qml b/" not in p.partition("\n")[0])

    def get_pr_comments(self, repository, n):
        return ()

    def post_pr_comment(self, repository, n, body):
        posted.append(body)
        return "https://example.org/not-posted"


class Recorded(OpenCodeEngine):
    def run(self, request, on_step=None):
        result = super().run(request, on_step)
        calls.append((request.message, result))
        attached.extend(request.files)
        return result


github = ReadOnly("https://api.github.com", gh_token_provider())
head = github.get_pr_details(REPO, number).head_sha
store = RelayStore(out / "relay.sqlite3")
store.put(PrRecord(REPO, number, head, Phase.review_needed, 0, 0, None, None))
prompt = {name: Path(f"prompts/{name}.md").read_text(encoding="utf-8") for name in ("review", "changes")}
config = Config(owner="SumukhaK", repositories=(REPO,), required_checks={REPO: ("Python checks",)},
                autopilot=AutopilotConfig(enabled=True, review_models=(model,)))
now = datetime.now(timezone.utc)
status = review_once(RelayActions(github, store, {REPO: prompt}, config.required_checks), store, REPO, number,
                     config=config, engine=(globals().get("FAKE") or Recorded)(), now=now, folder_root=out / "review")
lines = [f"PR {number} at {head}", f"model {model}", f"status: {status}",
         "attached: " + " ".join(Path(*Path(f).parts[-3:]).as_posix() for f in attached)]
for i, (message, result) in enumerate(calls, 1):
    lines += ["", f"===== reply {i} (error: {result.error_kind} {result.raw_error[:200]}) =====", result.text]
lines += ["", "===== what GitKeeper would have posted =====", *posted]
(out / "result.txt").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines[:3]))
