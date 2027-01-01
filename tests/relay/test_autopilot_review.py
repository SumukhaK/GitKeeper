import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from gitkeeper.queue.checks import CheckConclusion, CheckResult, CheckState
from gitkeeper.queue.errors import GitHubUnavailable, StaleHead
from gitkeeper.relay import live_steps
from gitkeeper.relay.actions import RelayActions
from gitkeeper.relay.autopilot_review import review_once
from gitkeeper.relay.config import AutopilotConfig, Config
from gitkeeper.relay.engine import Run
from gitkeeper.relay.explain import CODES
from gitkeeper.relay.github_reads import PrDetails
from gitkeeper.relay.ladder import save_ladders
from gitkeeper.relay.model_catalog import Catalog
from gitkeeper.relay.opencode import RunResult, RunUsage
from gitkeeper.relay.prompts import PROOF_REVIEW, autopilot_review_addendum
from gitkeeper.relay.run_archive import archive_for
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import RelayStore
from tests.relay.argv_engine import ArgvEngine, OtherEngine

REPO = "SumukhaK/Setu-mobile"
HEAD = "a" * 40
BASE = "b" * 40
NOW = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
OPUS, SONNET = "opencode/claude-opus-5-5", "opencode/claude-sonnet-5-5"
PROOF = "PROOF:\n- It works | shown | pytest: 3 passed"
MISSING = "PROOF:\n- It works | missing | a real run"
APPROVE = f"Looks good.\n\n{PROOF}\n\nVERDICT: APPROVE"
CHANGES = (
    "Two fixes.\n\nVERDICT: CHANGES_REQUESTED\n"
    "WORKER PROMPT:\nStop the host when the screen is cleared."
)
EARLIER_ASK = (
    f"GitKeeper autopilot review · {OPUS} · {'d' * 40}\n\n"
    "VERDICT: CHANGES_REQUESTED\n"
    "WORKER PROMPT:\n1. Fix the parser.\n2. Add the regression test.\n3. Run the suite."
)
GOOD_ASKS = f"{PROOF}\n\nASKS:\n1. done\n\nVERDICT: APPROVE"
BAD_ASKS = f"{PROOF}\n\nASKS:\n1. done\n2. done\n3. done\n\nVERDICT: APPROVE"
FIXED = "The parser fix is in place and the regression test passes."
NO_ASKS = f"{FIXED}\n\n{PROOF}\n\nVERDICT: APPROVE"
NO_ASKS_CHANGES = "Still broken.\n\nVERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix the parser."
FOLLOW_UP_ASKS = "ASKS:\n1. done"
BARE_OPEN_ASKS = "1. open"
BARE_THREE_OPEN_ASKS = "1. open\n2. open\n3. open"


class FakeGitHub:
    def __init__(self):
        self.comments = []
        self.diffs = []

    def get_pr_details(self, repository, number):
        return PrDetails(
            number,
            "AT-06 hosting screen",
            "Body",
            "https://x/18",
            HEAD,
            "feature/at-06",
            repository,
            "SumukhaK",
            False,
            True,
            False,
            None,
            BASE,
        )

    def get_check_state(self, repository, number, head_sha, required):
        results = tuple(CheckResult(c, "1", head_sha, CheckConclusion.success) for c in required)
        return CheckState(head_sha, tuple(required), results)

    def get_commit_diff(self, repository, base_sha, head_sha):
        self.diffs.append((base_sha, head_sha))
        return "diff --git a/x b/x\n+x\n"

    def read_file_at(self, repository, path, sha):
        return "x\n"

    def get_pr_comments(self, repository, number):
        return ()

    def find_artifact(self, repository, head_sha, name):
        return None

    def post_pr_comment(self, repository, number, body):
        self.comments.append(body)
        return "url"


class FakeRunner:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    def __call__(self, argv, *, timeout_s, limit_patterns, **kwargs):
        self.calls.append(argv)
        folder = Path(argv[argv.index("--dir") + 1])
        self.files = {item.name: item.read_text(encoding="utf-8") for item in folder.iterdir()}
        return self.results.pop(0)


def ok(text):
    return RunResult(text, "none", "")


LIMIT = RunResult("", "limit", "429 rate limit")


@pytest.fixture
def env(tmp_path):
    store = RelayStore(tmp_path / "data" / "relay.sqlite3")
    store.put(PrRecord(REPO, 18, HEAD, Phase.review_needed, 0, 0, None, None))
    github = FakeGitHub()
    actions = RelayActions(
        github,
        store,
        {
            REPO: {
                "review": "Review it.",
                "changes": "Fix: <WORKER PROMPT from the reviewer's verdict block>",
            }
        },
        {REPO: ("Android CI",)},
    )
    return SimpleNamespace(store=store, github=github, actions=actions, root=tmp_path / "review")


CONFIG = Config(
    owner="SumukhaK",
    repositories=(REPO,),
    required_checks={REPO: ("Android CI",)},
    autopilot=AutopilotConfig(enabled=True, review_models=(OPUS, SONNET)),
)


def run(env, runner, config=CONFIG, now=NOW):
    return review_once(
        env.actions,
        env.store,
        REPO,
        18,
        config=config,
        engine=ArgvEngine(runner),
        now=now,
        folder_root=env.root,
    )


def test_addendum_makes_the_reviewer_the_owner():
    text = autopilot_review_addendum()
    assert "For the owner" in text
    assert "decide" in text.lower()
    assert "Re-review scope" in text


def test_approve_path_posts_headed_review_and_records_verdict(env):
    runner = FakeRunner(ok(APPROVE))
    status = run(env, runner)
    assert status == "approved by claude-opus-5-5"
    assert env.store.get(REPO, 18).phase is Phase.ready_to_merge
    assert env.github.comments == [f"GitKeeper autopilot review · {OPUS} · {HEAD}\n\n{APPROVE}"]


def test_changes_path_stores_worker_prompt(env):
    status = run(env, FakeRunner(ok(CHANGES)))
    assert status == "changes requested by claude-opus-5-5"
    assert env.store.get(REPO, 18).phase is Phase.changes_requested
    assert "Stop the host" in env.store.get_prompt(REPO, 18)


def test_run_uses_read_only_agent_with_packet_and_addendum(env):
    runner = FakeRunner(ok(APPROVE))
    run(env, runner)
    argv = runner.calls[0]
    assert argv[argv.index("-m") + 1] == OPUS
    assert argv[argv.index("--agent") + 1] == "gitkeeper-review"
    assert "--auto" not in argv
    folder = argv[argv.index("--dir") + 1]
    packet = argv[argv.index("-f") + 1]
    assert packet.endswith("packet.md") and packet.startswith(folder)
    assert "Review it." in runner.files["packet.md"]
    assert autopilot_review_addendum() in argv
    assert sum(part.count(PROOF_REVIEW) for part in argv) == 1
    assert argv.index(autopilot_review_addendum()) < argv.index("-f")


def test_a_review_runs_on_any_engine_and_shows_its_steps(env, monkeypatch):
    requests, steps = [], []
    monkeypatch.setattr(live_steps, "step", lambda slot, text: steps.append((slot, text)))

    class StepEngine:
        name, label, extra_limit_patterns = "other", "Other", ()

        def prepare(self, request):
            pass

        def run(self, request, on_step=None):
            requests.append(request)
            on_step("Reading")
            assert "Review it." in (request.directory / "packet.md").read_text(encoding="utf-8")
            return ok(APPROVE)

    status = review_once(
        env.actions,
        env.store,
        REPO,
        18,
        config=CONFIG,
        engine=StepEngine(),
        now=NOW,
        folder_root=env.root,
    )

    assert status == "approved by claude-opus-5-5"
    folder = requests[0].directory
    assert requests == [
        Run(
            model=OPUS,
            message=autopilot_review_addendum(),
            directory=folder,
            files=(str(folder / "packet.md"),),
            read_only=True,
            timeout_s=CONFIG.autopilot.review_timeout_s,
            limit_patterns=CONFIG.autopilot.limit_patterns,
        )
    ]
    assert steps == [("reviewer", "Reading")]


def test_the_archive_keeps_the_command_of_a_review(env):
    run(env, FakeRunner(ok(APPROVE)))

    ((run_id, _reply),) = saved_runs(env.store)
    argv = json.loads(archive_for(env.store).read(run_id, "meta.json"))["argv"]
    assert argv[:2] == ["opencode", "run"] and argv[argv.index("-f") - 1] == "<prompt>"


def test_opencode_json_denies_everything_but_read_glob_grep(env):
    runner = FakeRunner(ok(APPROVE))
    run(env, runner)
    config = json.loads(runner.files["opencode.json"])
    permission = config["agent"]["gitkeeper-review"]["permission"]
    assert list(permission) == [
        "*",
        "edit",
        "bash",
        "task",
        "webfetch",
        "websearch",
        "skill",
        "external_directory",
        "read",
        "glob",
        "grep",
    ]
    for denied in list(permission)[:-3]:
        assert permission[denied] == "deny"
    for allowed in ("read", "glob", "grep"):
        assert permission[allowed] == "allow"


def test_opus_limit_rests_it_and_sonnet_reviews_in_the_same_call(env):
    runner = FakeRunner(LIMIT, ok(APPROVE))
    status = run(env, runner)
    assert [c[c.index("-m") + 1] for c in runner.calls] == [OPUS, SONNET]
    assert status == "approved by claude-sonnet-5-5"
    assert env.store.resting_models(NOW) == {OPUS: NOW + timedelta(minutes=60)}
    assert SONNET in env.github.comments[0]


def test_a_review_run_records_the_model_that_ran(env):
    status = run(env, FakeRunner(ok(APPROVE)))
    assert status == "approved by claude-opus-5-5"
    assert env.store.last_model(REPO, 18) == OPUS


def test_a_limited_model_does_not_become_the_last_model(env):
    status = run(env, FakeRunner(LIMIT, ok(CHANGES)))
    assert status == "changes requested by claude-sonnet-5-5"
    assert env.store.last_model(REPO, 18) == SONNET


def test_a_failed_review_run_still_records_the_model_that_ran(env):
    runner = FakeRunner(RunResult("", "other", "timeout"))
    status = run(env, runner)
    assert status == "review failed on claude-opus-5-5: timeout"
    assert env.store.last_model(REPO, 18) == OPUS
    assert env.store.get(REPO, 18).phase is Phase.review_needed


def test_all_models_resting_waits_without_calling(env):
    until = NOW + timedelta(minutes=30)
    env.store.rest_model(OPUS, until)
    env.store.rest_model(SONNET, until)
    runner = FakeRunner()
    status = run(env, runner)
    assert runner.calls == []
    assert status == f"waiting: all review models resting until {until.astimezone():%H:%M}"
    assert env.store.get(REPO, 18).phase is Phase.review_needed


def test_both_models_limited_waits_and_names_the_limit(env):
    status = run(env, FakeRunner(LIMIT, LIMIT))
    assert status.startswith("waiting: all review models resting until")
    assert "claude-sonnet-5-5: 429 rate limit" in status
    assert env.github.comments == []
    assert env.store.get(REPO, 18).phase is Phase.review_needed


def test_unreadable_verdict_retries_same_model_then_next_model_then_blocks(env):
    runner = FakeRunner(*(ok("No verdict here.") for _ in range(4)))
    status = run(env, runner)
    assert [c[c.index("-m") + 1] for c in runner.calls] == [OPUS, OPUS, SONNET, SONNET]
    record = env.store.get(REPO, 18)
    assert record.phase is Phase.blocked
    assert record.blocked_reason == "review_unreadable"
    assert status == "blocked: review_unreadable"
    assert env.github.comments == []


def test_a_mismatched_asks_reply_is_retried_then_the_next_model_approves(env):
    env.github.get_pr_comments = lambda repository, number: (EARLIER_ASK,)
    runner = FakeRunner(ok(BAD_ASKS), ok(BAD_ASKS), ok(GOOD_ASKS))

    status = run(env, runner)

    assert [c[c.index("-m") + 1] for c in runner.calls] == [OPUS, OPUS, SONNET]
    assert status == "approved by claude-sonnet-5-5"
    assert env.store.get(REPO, 18).phase is Phase.ready_to_merge
    assert env.github.comments == [f"GitKeeper autopilot review · {SONNET} · {HEAD}\n\n{GOOD_ASKS}"]


def test_mismatched_asks_replies_are_never_posted_and_block_review_unreadable(env):
    env.github.get_pr_comments = lambda repository, number: (EARLIER_ASK,)
    runner = FakeRunner(*(ok(BAD_ASKS) for _ in range(4)))

    status = run(env, runner)

    assert [c[c.index("-m") + 1] for c in runner.calls] == [OPUS, OPUS, SONNET, SONNET]
    record = env.store.get(REPO, 18)
    assert (record.phase, record.blocked_reason) == (Phase.blocked, "review_unreadable")
    assert status == "blocked: review_unreadable"
    assert env.github.comments == []


def test_a_reply_without_asks_gets_one_targeted_follow_up(env):
    env.github.get_pr_comments = lambda repository, number: (EARLIER_ASK,)
    runner = FakeRunner(ok(NO_ASKS), ok(FOLLOW_UP_ASKS))

    status = run(env, runner)

    assert [c[c.index("-m") + 1] for c in runner.calls] == [OPUS, OPUS]
    follow_up = runner.calls[1][runner.calls[1].index("-f") - 1]
    assert "left out the ASKS list" in follow_up
    assert "Ask 1" in follow_up
    assert "ASKS:\n1. <done, open or waived>" in follow_up
    assert "done" in follow_up and "open" in follow_up and "waived" in follow_up
    assert "earlier reviews' Ask labels in the packet" in follow_up
    assert "not the findings in your new review" in follow_up
    assert "Review it." not in follow_up
    assert NO_ASKS in follow_up
    assert status == "approved by claude-opus-5-5"
    assert env.store.get(REPO, 18).phase is Phase.ready_to_merge
    assert env.github.comments == [
        f"GitKeeper autopilot review · {OPUS} · {HEAD}\n\n"
        f"{FIXED}\n\n{PROOF}\n\nASKS:\n1. done\n\nVERDICT: APPROVE"
    ]


def test_text_around_the_follow_up_asks_list_is_dropped(env):
    env.github.get_pr_comments = lambda repository, number: (EARLIER_ASK,)
    runner = FakeRunner(ok(NO_ASKS), ok(f"Here is the list:\n\n{FOLLOW_UP_ASKS}\n\nThanks."))

    status = run(env, runner)

    assert status == "approved by claude-opus-5-5"
    assert "Here is the list" not in env.github.comments[0]
    assert "Thanks." not in env.github.comments[0]


def test_a_follow_up_never_leaks_into_the_worker_prompt(env):
    env.github.get_pr_comments = lambda repository, number: (EARLIER_ASK,)
    changes = "Still broken.\n\nVERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix the parser."
    runner = FakeRunner(ok(changes), ok("Here is the list:\n\nASKS:\n1. open"))

    status = run(env, runner)

    assert status == "changes requested by claude-opus-5-5"
    prompt = env.store.get_prompt(REPO, 18)
    assert "Here is the list" not in prompt
    assert "Fix the parser." in prompt


def test_a_reply_still_without_asks_after_the_follow_up_blocks_with_what_was_missing(env):
    env.github.get_pr_comments = lambda repository, number: (EARLIER_ASK,)
    runner = FakeRunner(ok(NO_ASKS), ok("Still no list."))

    status = run(env, runner)

    record = env.store.get(REPO, 18)
    assert (record.phase, record.blocked_reason) == (Phase.blocked, "asks_missing: Ask 1")
    assert status == "blocked: asks_missing: Ask 1"
    assert env.github.comments == []


def test_a_follow_up_with_a_bare_list_is_recorded(env):
    env.github.get_pr_comments = lambda repository, number: (EARLIER_ASK,)
    runner = FakeRunner(ok(NO_ASKS_CHANGES), ok(BARE_OPEN_ASKS))

    status = run(env, runner)

    assert status == "changes requested by claude-opus-5-5"
    assert env.store.get(REPO, 18).phase is Phase.changes_requested
    assert env.github.comments == [
        f"GitKeeper autopilot review · {OPUS} · {HEAD}\n\n"
        "Still broken.\n\nASKS:\n1. open\n\nVERDICT: CHANGES_REQUESTED\n"
        "WORKER PROMPT:\nFix the parser."
    ]


def test_the_real_follow_up_reply_with_too_many_asks_blocks_as_invalid(env):
    env.github.get_pr_comments = lambda repository, number: (EARLIER_ASK,)
    runner = FakeRunner(ok(NO_ASKS_CHANGES), ok(BARE_THREE_OPEN_ASKS))

    status = run(env, runner)

    record = env.store.get(REPO, 18)
    assert (record.phase, record.blocked_reason) == (
        Phase.blocked,
        "asks_invalid: expected Ask 1, got Ask 1, Ask 2, Ask 3",
    )
    assert status == "blocked: asks_invalid: expected Ask 1, got Ask 1, Ask 2, Ask 3"
    assert env.github.comments == []


def test_the_follow_up_lists_one_line_per_expected_ask(env):
    earlier_asks = (
        EARLIER_ASK,
        f"GitKeeper autopilot review · {OPUS} · {HEAD}\n\n"
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix the other thing.",
    )
    env.github.get_pr_comments = lambda repository, number: earlier_asks
    runner = FakeRunner(ok(NO_ASKS), ok("ASKS:\n1. done\n2. done"))

    run(env, runner)

    follow_up = runner.calls[1][runner.calls[1].index("-f") - 1]
    assert "ASKS:\n1. <done, open or waived>\n2. <done, open or waived>\n" in follow_up
    assert "3. " not in follow_up


def test_a_normal_review_still_needs_the_asks_heading(env):
    env.github.get_pr_comments = lambda repository, number: (EARLIER_ASK,)
    review = "Findings:\n1. open\n\nVERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix it."
    runner = FakeRunner(ok(review), ok("ASKS:\n1. open"))

    status = run(env, runner)

    assert len(runner.calls) == 2
    assert "left out the ASKS list" in runner.calls[1][runner.calls[1].index("-f") - 1]
    assert status == "changes requested by claude-opus-5-5"


@pytest.mark.parametrize(
    ("follow_up", "reason"),
    [
        ("ASKS:\n1. done\n2. done", "asks_invalid: expected Ask 1, got Ask 1, Ask 2"),
        ("ASKS:\n2. done", "asks_missing: Ask 1"),
        ("ASKS:\n1. maybe", "asks_invalid: ASKS status is unknown."),
        ("ASKS:\n1. open", "asks_invalid: an earlier ask is still open"),
    ],
)
def test_a_follow_up_without_exactly_the_expected_asks_blocks_without_reviewing_again(
    env, follow_up, reason
):
    env.github.get_pr_comments = lambda repository, number: (EARLIER_ASK,)
    runner = FakeRunner(ok(NO_ASKS), ok(follow_up))

    status = run(env, runner)

    record = env.store.get(REPO, 18)
    assert (record.phase, record.blocked_reason) == (Phase.blocked, reason)
    assert status == f"blocked: {reason}"
    assert env.github.comments == []
    assert len(runner.calls) == 2


def test_an_approval_without_proof_gets_one_follow_up_for_only_the_list(env):
    runner = FakeRunner(ok("Looks good.\n\nVERDICT: APPROVE"), ok(f"Sure:\n\n{PROOF}\n\nBye."))

    assert run(env, runner) == "approved by claude-opus-5-5"

    assert [c[c.index("-m") + 1] for c in runner.calls] == [OPUS, OPUS]
    follow_up = runner.calls[1][runner.calls[1].index("-f") - 1]
    assert "left out the PROOF list." in follow_up and "ASKS" not in follow_up
    assert "- <criterion> | missing | <what is needed>" in follow_up
    assert env.github.comments == [f"GitKeeper autopilot review · {OPUS} · {HEAD}\n\n{APPROVE}"]


@pytest.mark.parametrize(
    "follow_up",
    ["It is fine.", "PROOF:\n- It works", MISSING, f"{PROOF}\n\n- It is fast | missing | a run"],
)
def test_an_approval_still_without_proof_blocks(env, follow_up):
    runner = FakeRunner(ok("PROOF:\n- fine\n\nVERDICT: APPROVE"), ok(follow_up))

    assert run(env, runner) == "blocked: proof_missing"

    record = env.store.get(REPO, 18)
    assert (record.phase, record.blocked_reason) == (Phase.blocked, "proof_missing")
    assert env.github.comments == []
    assert [p.code for p in env.store.problems()] == ["review.unreadable"]


def test_one_follow_up_asks_for_both_missing_lists(env):
    env.github.get_pr_comments = lambda repository, number: (EARLIER_ASK,)
    runner = FakeRunner(ok(f"{FIXED}\n\nVERDICT: APPROVE"), ok(f"{PROOF}\n\nASKS:\n1. done"))

    assert run(env, runner) == "approved by claude-opus-5-5"

    follow_up = runner.calls[1][runner.calls[1].index("-f") - 1]
    assert "left out the PROOF list and the ASKS list." in follow_up
    assert env.github.comments[0].endswith(f"{FIXED}\n\n{GOOD_ASKS}")


def test_an_approval_that_says_proof_is_missing_is_never_recorded_or_asked_again(env):
    env.github.get_pr_comments = lambda repository, number: (EARLIER_ASK,)
    runner = FakeRunner(*[ok(f"{MISSING}\n\nVERDICT: APPROVE")] * 4)

    assert run(env, runner) == "blocked: review_unreadable"
    assert env.github.comments == []
    assert not any("left out the" in " ".join(argv) for argv in runner.calls)


def test_unreadable_then_readable_records_second_reply(env):
    status = run(env, FakeRunner(ok("No verdict."), ok(APPROVE)))
    assert status == "approved by claude-opus-5-5"


def test_other_error_does_not_switch_model(env):
    runner = FakeRunner(RunResult("", "other", "timeout"))
    status = run(env, runner)
    assert len(runner.calls) == 1
    assert status == "review failed on claude-opus-5-5: timeout"
    assert env.store.resting_models(NOW) == {}


def test_waiting_reports_the_review_models_resume_time_not_other_models(env):
    env.store.rest_model("opencode-go/glm-5.3", NOW + timedelta(minutes=5))
    env.store.rest_model(OPUS, NOW + timedelta(minutes=30))
    env.store.rest_model(SONNET, NOW + timedelta(minutes=45))
    status = run(env, FakeRunner())
    until = NOW + timedelta(minutes=30)
    assert status == f"waiting: all review models resting until {until.astimezone():%H:%M}"


def test_a_saved_review_ladder_is_used_on_the_next_run(env):
    kimi = "opencode-go/kimi-k3.1-pro"
    save_ladders(env.store, (kimi,), (OPUS,), Catalog(models=(kimi, OPUS)))
    runner = FakeRunner(ok(APPROVE))
    status = run(env, runner)
    assert status == "approved by kimi-k3.1-pro"
    argv = runner.calls[0]
    assert argv[argv.index("-m") + 1] == kimi


def test_a_review_that_keeps_failing_on_one_head_is_blocked(env):
    failure = RunResult("", "other", "timeout")
    for _ in range(2):
        assert run(env, FakeRunner(failure)).startswith("review failed on")
        assert env.store.get(REPO, 18).phase is Phase.review_needed

    assert run(env, FakeRunner(failure)) == "blocked: review_failing (timeout)"
    record = env.store.get(REPO, 18)
    assert (record.phase, record.blocked_reason) == (Phase.blocked, "review_failing")


@pytest.mark.parametrize("error", [GitHubUnavailable(), FileNotFoundError("opencode")])
def test_an_error_during_the_review_returns_the_pr_to_the_queue(env, error):
    def broken(*args, **kwargs):
        raise error

    with pytest.raises(type(error)):
        run(env, broken)

    assert env.store.get(REPO, 18).phase is Phase.review_needed


def test_the_packet_folder_is_removed_after_the_review(env):
    run(env, FakeRunner(ok(APPROVE)))

    assert list(env.root.iterdir()) == []


def usage_rows(store):
    db = sqlite3.connect(store.path)
    try:
        return db.execute(
            "SELECT at, number, kind, model, input, cost, outcome FROM run_usage ORDER BY rowid"
        ).fetchall()
    finally:
        db.close()


def test_every_review_call_records_its_usage_including_limits_and_failures(env):
    paid = RunUsage(input=40, output=4, reasoning=0, cache_read=0, cache_write=0, cost=0.02)
    runner = FakeRunner(
        RunResult("", "limit", "429 rate limit", paid),
        RunResult("", "other", "timeout"),
    )

    run(env, runner)

    assert usage_rows(env.store) == [
        (NOW.isoformat(), 18, "review", OPUS, 40, 0.02, "limit"),
        (NOW.isoformat(), 18, "review", SONNET, 0, None, "other"),
    ]


def saved_runs(store) -> list[tuple[str, str]]:
    """(run_id of the usage row, the reply in the folder that id names)."""
    with closing(sqlite3.connect(store.path)) as db:
        ids = [row[0] for row in db.execute("SELECT run_id FROM run_usage ORDER BY rowid")]
    return [(i, archive_for(store).read(i, "reply.md")) for i in ids if i]


def test_every_attempt_is_saved_also_an_unreadable_one_and_linked_to_its_usage(env):
    status = run(env, FakeRunner(ok("no verdict"), LIMIT, ok(APPROVE)))

    assert status == "approved by claude-sonnet-5-5"
    runs = saved_runs(env.store)
    assert [reply for _, reply in runs] == ["no verdict", "", APPROVE]
    assert len({run_id for run_id, _ in runs}) == 3
    folder = env.store.path.parent / "runs" / runs[0][0]
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert (meta["kind"], meta["repository"], meta["number"]) == ("review", REPO, 18)
    assert (meta["model"], meta["outcome"]) == (OPUS, "ok")


def test_nothing_is_saved_when_the_owner_turned_keeping_runs_off(env):
    env.store.set_setting("diagnostics.keep_runs", "false")
    run(env, FakeRunner(ok(APPROVE)))
    assert saved_runs(env.store) == []
    assert not (env.store.path.parent / "runs").exists()


def test_a_review_limit_rests_until_the_reset_from_when_the_limit_hit(env):
    end = NOW + timedelta(minutes=8)
    current = [NOW]

    def runner(argv, *, timeout_s, limit_patterns, **kwargs):
        current[0] = end
        return RunResult("", "limit", "monthly, resets in 3d")

    status = review_once(
        env.actions,
        env.store,
        REPO,
        18,
        config=CONFIG,
        engine=ArgvEngine(runner),
        now=NOW,
        folder_root=env.root,
        clock=lambda: current[0],
    )

    assert status.startswith("waiting: all review models resting until")
    assert "claude-sonnet-5-5: monthly, resets in 3d" in status
    assert env.store.resting_models(end) == {
        OPUS: end + timedelta(days=3),
        SONNET: end + timedelta(days=3),
    }
    assert usage_rows(env.store) == [
        (end.isoformat(), 18, "review", OPUS, 0, None, "limit"),
        (end.isoformat(), 18, "review", SONNET, 0, None, "limit"),
    ]


def test_an_unreadable_retry_records_both_review_calls(env):
    runner = FakeRunner(ok("no verdict here"), ok(APPROVE))

    run(env, runner)

    assert [row[2:4] for row in usage_rows(env.store)] == [("review", OPUS), ("review", OPUS)]


def test_packet_diff_is_pinned_to_the_reviewed_head(env):
    run(env, FakeRunner(ok(APPROVE)))
    assert env.github.diffs == [(BASE, HEAD)]


def test_a_push_during_the_review_refuses_the_verdict(env):
    pushed = "c" * 40

    def push_then_approve(argv, *, timeout_s, limit_patterns, **kwargs):
        env.github.get_pr_details = lambda repository, number: PrDetails(
            number, "t", "", "u", pushed, "f", repository, "SumukhaK", False, True, False, None
        )
        env.store.put(PrRecord(REPO, 18, pushed, Phase.awaiting_verdict, 0, 0, None, None))
        return ok(APPROVE)

    with pytest.raises(StaleHead):
        run(env, push_then_approve)
    assert env.github.comments == []
    record = env.store.get(REPO, 18)
    assert (record.head_sha, record.phase, record.reviewed_sha) == (
        pushed,
        Phase.awaiting_verdict,
        None,
    )


def event_kinds(store):
    db = sqlite3.connect(store.path)
    try:
        rows = db.execute("SELECT kind FROM events WHERE kind != 'review_start'")
        return [kind for (kind,) in rows]
    finally:
        db.close()


def test_stop_during_a_review_costs_nothing_and_the_same_review_runs_again(env):
    before = env.store.get(REPO, 18)

    for _ in range(3):
        assert run(env, FakeRunner(RunResult("", "interrupted", ""))) == "review stopped"

    assert env.store.get(REPO, 18) == before
    assert event_kinds(env.store) == [] and env.github.comments == []

    assert run(env, FakeRunner(ok(APPROVE))).startswith("approved")


def problems(store):
    """(code, severity, number) of each open problem, oldest first, and that it names the run."""
    runs = [run_id for run_id, _ in saved_runs(store)]
    open_ones = [problem for problem in store.problems() if problem.resolved_at is None]
    assert all(problem.run_id in ("", runs[-1]) for problem in open_ones)
    return sorted((p.code, p.severity, p.number, bool(p.run_id)) for p in open_ones)


def test_a_failed_review_call_is_a_problem_and_the_third_one_names_the_block(env):
    failure = RunResult("A reply", "other", "a long log\nexit code 1\n")
    run(env, FakeRunner(failure))
    assert problems(env.store) == [("review.model_failed", "warning", 18, True)]

    run(env, FakeRunner(failure))
    run(env, FakeRunner(failure))

    assert problems(env.store) == [
        ("review.failing", "stopped", 18, True),
        ("review.model_failed", "warning", 18, True),
    ]
    detail = next(p.detail for p in env.store.problems() if p.code == "review.failing")
    assert detail == "claude-opus-5-5 failed: exit code 1"


def test_a_problem_names_only_the_models_of_its_own_review(env):
    run(env, FakeRunner(LIMIT, RunResult("", "other", "exit code 1")))
    run(env, FakeRunner(RunResult("", "other", "exit code 1")), now=NOW + timedelta(minutes=5))

    assert env.store.models_of(env.store.problems()[0]) == [SONNET]


def test_a_review_that_timed_out_is_named_as_such(env):
    run(env, FakeRunner(RunResult("", "other", "timeout")))
    assert problems(env.store) == [("model.timeout", "warning", 18, True)]


def test_an_unreadable_review_is_a_problem_that_a_later_good_review_resolves(env):
    run(env, FakeRunner(*[ok("no verdict")] * 4))
    assert problems(env.store) == [("review.unreadable", "stopped", 18, True)]

    env.actions.reset(REPO, 18)
    record = env.store.get(REPO, 18)
    env.store.put(replace(record, phase=Phase.review_needed, blocked_reason=None))
    assert run(env, FakeRunner(ok(APPROVE))).startswith("approved")

    assert problems(env.store) == []


def test_a_good_review_closes_every_problem_of_its_pr_only(env):
    for code in CODES:
        for number in (18, 999):
            env.store.record_problem(
                "review", "stopped", code, "", "", repository=REPO, number=number, at=NOW
            )
    assert run(env, FakeRunner(ok(APPROVE))).startswith("approved")
    assert {p.number for p in env.store.problems()} == {999}


def test_all_review_models_reaching_a_limit_is_a_problem(env):
    run(env, FakeRunner(LIMIT, LIMIT))
    assert problems(env.store) == [("review.models_resting", "warning", 18, True)]


def test_a_mixed_list_reviews_on_each_entrys_engine_and_rests_them_apart(env, monkeypatch):
    sarvam_model = "sarvam-code:sarvam-105b"
    sarvam = OtherEngine(LIMIT, ok(APPROVE)).register(monkeypatch)
    mixed = replace(CONFIG.autopilot, review_models=(sarvam_model, OPUS))
    config = replace(CONFIG, autopilot=mixed)
    opencode = FakeRunner(LIMIT)

    status = run(env, opencode, config)

    assert "resting until" in status
    argv = opencode.calls[0]
    assert argv[argv.index("-m") + 1] == OPUS
    assert set(env.store.resting_models(NOW)) == {sarvam_model, OPUS}
    assert sarvam.requests[0].model == "sarvam-105b"
    assert sarvam.requests[0].limit_patterns[-1] == "credits are used up"

    later = NOW + timedelta(hours=2)
    assert run(env, opencode, config, later) == "approved by sarvam-105b (Sarvam Code)"
    assert env.github.comments[0].startswith(f"GitKeeper autopilot review · {sarvam_model} · ")
    assert [row[3] for row in usage_rows(env.store)] == [sarvam_model, OPUS, sarvam_model]


class FolderEngine:
    """A fake engine that only touches the packet folder, then replies with a verdict."""

    name, label, extra_limit_patterns = "folder", "Folder", ()

    def __init__(self, *changes):
        self.changes = changes

    def prepare(self, request):
        pass

    def run(self, request, on_step=None):
        for change in self.changes:
            change(request.directory)
        return ok(APPROVE)


class ExplodingEngine:
    """A fake engine that writes into the packet folder, then dies."""

    name, label, extra_limit_patterns = "exploding", "Exploding", ()

    def prepare(self, request):
        pass

    def run(self, request, on_step=None):
        write_probe(request.directory)
        raise RuntimeError("engine exploded")


def write_probe(folder):
    (folder / "probe.txt").write_text("surprise", encoding="utf-8")


def change_packet(folder):
    with (folder / "packet.md").open("a", encoding="utf-8") as packet:
        packet.write("\nChanged by the reviewer.\n")


def read_packet(folder):
    return (folder / "packet.md").read_text(encoding="utf-8")


def review_with(env, engine):
    return review_once(
        env.actions,
        env.store,
        REPO,
        18,
        config=CONFIG,
        engine=engine,
        now=NOW,
        folder_root=env.root,
    )


def tamper_details(store):
    with closing(sqlite3.connect(store.path)) as db:
        rows = db.execute("SELECT detail FROM events WHERE kind = 'review_tampered' ORDER BY rowid")
        return [detail for (detail,) in rows]


def test_a_review_that_writes_a_file_is_thrown_away_and_records_review_tampered(env):
    def writes_probe_then_approves(argv, *, timeout_s, limit_patterns, **kwargs):
        folder = Path(argv[argv.index("--dir") + 1])
        assert (folder / "opencode.json").is_file()
        write_probe(folder)
        return ok(APPROVE)

    status = run(env, writes_probe_then_approves)

    assert status == "review tampered: probe.txt"
    assert env.github.comments == []
    assert env.store.get(REPO, 18).phase is Phase.review_needed
    assert event_kinds(env.store) == ["review_tampered", "review_failed"]
    assert tamper_details(env.store) == ["probe.txt"]
    assert env.store.count_events(REPO, 18, "review_failed", HEAD) == 1


def test_a_review_that_changes_the_packet_is_thrown_away_and_records_review_tampered(env):
    status = review_with(env, FolderEngine(write_probe, change_packet))

    assert status == "review tampered: packet.md, probe.txt"
    assert env.github.comments == []
    assert event_kinds(env.store) == ["review_tampered", "review_failed"]
    assert tamper_details(env.store) == ["packet.md, probe.txt"]


def test_a_review_that_writes_a_file_then_raises_still_records_review_tampered(env):
    with pytest.raises(RuntimeError, match="engine exploded"):
        review_with(env, ExplodingEngine())

    assert env.github.comments == []
    assert tamper_details(env.store) == ["probe.txt"]
    assert event_kinds(env.store) == ["review_tampered", "review_failed"]
    assert env.store.count_events(REPO, 18, "review_failed", HEAD) == 1
    assert env.store.get(REPO, 18).phase is Phase.review_needed


def test_a_review_that_only_reads_the_packet_is_still_submitted(env):
    status = review_with(env, FolderEngine(read_packet))

    assert status == "approved by claude-opus-5-5"
    assert env.github.comments == [f"GitKeeper autopilot review · {OPUS} · {HEAD}\n\n{APPROVE}"]
    assert event_kinds(env.store) == []


def test_tampered_reviews_count_towards_the_failure_cap(env):
    for _ in range(2):
        assert review_with(env, FolderEngine(write_probe)) == "review tampered: probe.txt"

    assert review_with(env, FolderEngine(write_probe)) == "blocked: review_failing (probe.txt)"
    record = env.store.get(REPO, 18)
    assert (record.phase, record.blocked_reason) == (Phase.blocked, "review_failing")
