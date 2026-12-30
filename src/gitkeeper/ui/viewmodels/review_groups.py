"""What Reviews says about each pull request: its group, step, status line and asked points."""

from datetime import datetime, time

from gitkeeper.queue.checks import CheckConclusion
from gitkeeper.queue.errors import QueueError
from gitkeeper.relay.ladder import short_name
from gitkeeper.relay.prompts import points
from gitkeeper.relay.state import MAX_REVIEW_ROUNDS, Phase
from gitkeeper.relay.verdict import parse_earlier_review, reviewer_name
from gitkeeper.ui.viewmodels.review_points import ago_text, timer_text

_STEPS = {
    Phase.ci_pending: "ci",
    Phase.ci_failed: "fix",
    Phase.changes_requested: "fix",
    Phase.ready_to_merge: "merge",
}
_BLOCKED_STEPS = {
    "ci_attempts_exhausted": "ci",
    "ci_infrastructure": "ci",
    "sha256_checkout": "ci",
    "checks_missing": "ci",
    "worker_no_progress": "fix",
    "size_cap": "fix",
}


def _asked(comments) -> tuple[list[str], str]:
    """The points of the last GitKeeper review that asked for changes, and its model."""
    for comment in reversed(comments):
        review = parse_earlier_review(comment)
        if review is not None and review.head_sha and review.worker_prompt:
            return points(review.worker_prompt), short_name(reviewer_name(comment))
    return [], ""


def _checks_done(item, github, required) -> tuple[int, int]:
    """How many required checks have ended, and how many there are."""
    checks = github.get_check_state(
        item["repository"], item["pr_number"], item["head_sha"], required
    )
    waiting = {
        r.check_id for r in checks.results if r.conclusion is CheckConclusion.action_required
    }
    return len({result.check_id for result in checks.results} - waiting), len(required)


def _merge_checks(item, github, required) -> dict:
    checks = github.get_check_state(
        item["repository"], item["pr_number"], item["head_sha"], required
    )
    results = {result.check_id: result.conclusion for result in checks.results}
    passed = {name for name in required if results.get(name) is CheckConclusion.success}
    return {
        "passed": len(passed),
        "total": len(required),
        "missing": [name for name in required if name not in results],
        "failed": [name for name in required if name in results and name not in passed],
    }


def _quoted(names) -> str:
    return ", ".join(f'"{name}"' for name in names)


def pr_facts(item, github, required) -> dict:
    """What GitHub knows about one pull request; what it can't say now is left out."""
    phase, where = item["phase"], (item["repository"], item["pr_number"])
    facts = {}
    if phase == Phase.ready_to_merge.value:
        facts["asks"] = []  # Approved: what was asked before is done.
        facts["github_unavailable"] = False
        try:
            facts["details"] = github.get_pr_details(*where)
        except QueueError:
            facts["github_unavailable"] = True
        if required:
            try:
                facts["merge_checks"] = _merge_checks(item, github, required)
            except QueueError:
                facts["github_unavailable"] = True
        return facts
    try:
        if phase == Phase.ci_pending.value and required:
            facts["checks"] = _checks_done(item, github, required)
        if item["review_rounds"]:
            facts["asks"], facts["asker"] = _asked(github.get_pr_comments(*where))
    except QueueError:
        pass
    return facts


def _plural(text, key, count) -> str:
    return text(key if count == 1 else f"{key}s").format(n=count)


def _running(item, live, context, text, now) -> str:
    kind = "fixingCi" if live["fixesCi"] else "fixing" if live["kind"] == "fix" else "reviewing"
    rounds = item["review_rounds"] + (kind == "reviewing")
    count = len(item["asks"]) or 1
    return text(f"reviews.status.{kind}").format(
        model=live["model"],
        n=rounds,
        points=_plural(text, "reviews.status.point", count),
        ago=ago_text(text, now, datetime.fromisoformat(live["at"])),
    )


def _ready(item, context, text) -> str:
    parts = [text("reviews.status.ciPassed")] if context.get("required") else []
    n = item["review_rounds"] + 1
    if model := context.get("approver"):
        parts.append(text("reviews.status.approvedBy").format(model=model, n=n))
    else:
        parts.append(text("reviewer.approved").format(n=n))
    if (pr := context.get("details")) and pr.changed_files:
        files = _plural(text, "reviews.status.file", pr.changed_files)
        parts.append(f"{files}, +{pr.additions} −{pr.deletions}")
    return " · ".join(parts)


def _merge_facts(item, context, text) -> dict:
    """What the merge dialog says about a pull request that is ready."""
    details = context.get("details")
    required = context.get("required", 0)
    checks = context.get("merge_checks")
    if context.get("github_unavailable") or (required and checks is None):
        checks_text, tone, ready = text("merge.checksUnavailable"), "warning", False
    elif not required:
        checks_text, tone, ready = text("settings.checksNone"), "", True
    else:
        passed, total = checks["passed"], checks["total"]
        if passed == total:
            key = "merge.checksOne" if total == 1 else "merge.checks"
            checks_text = text(key).replace("{passed}", str(passed)).replace("{total}", str(total))
        else:
            checks_text = (
                text("merge.checksPartial")
                .replace("{passed}", str(passed))
                .replace("{total}", str(total))
            )
        parts = [checks_text]
        if checks["missing"]:
            parts.append(
                text("merge.checksMissing").replace("{checks}", _quoted(checks["missing"]))
            )
        if checks["failed"]:
            parts.append(text("merge.checksFailed").replace("{checks}", _quoted(checks["failed"])))
        checks_text = " · ".join(parts)
        ready = passed == total
        tone = "" if ready else "warning"
    return {
        "base": details.base_ref if details else "",  # Empty until GitHub can say it.
        "approvedBy": context.get("approver", ""),
        "round": item["review_rounds"] + 1,
        "checks": required,
        "checksText": checks_text,
        "checksTone": tone,
        "ready": ready,
    }


def _status_line(item, live, context, text, now) -> str:
    phase, line = Phase(item["phase"]), item["ownerLine"]
    if item["owner"] == "running":
        return _running(item, live, context, text, now)
    if phase is Phase.ready_to_merge:
        return _ready(item, context, text)
    if phase is Phase.blocked and item["blocked_reason"] == "review_rounds_exhausted":
        return text("reviews.status.outOfRounds").format(n=MAX_REVIEW_ROUNDS)
    if phase is Phase.blocked:
        return text("reviews.blocked").replace("{line}", line) if line else ""
    if phase is Phase.ci_pending and "checks" in context:
        done, total = context["checks"]
        return text("reviews.status.checks").format(done=done, total=total)
    return line


def _step(item, live) -> str:
    if item["owner"] == "running":
        return live["kind"]
    reason = item["blocked_reason"].partition(":")[0]
    return _BLOCKED_STEPS.get(reason) or _STEPS.get(Phase(item["phase"]), "review")


def show(item, live, context, text, now) -> None:
    """Put the group and the texts on one open pull request, once its owner is known."""
    item["group"] = "needsYou" if item["owner"] == "you" else "inProgress"
    item["step"] = _step(item, live)
    started = datetime.fromisoformat(live["startedAt"]) if item["owner"] == "running" else None
    item["timer"] = timer_text(now, started) if started else ""
    item["asks"] = context.get("points") or context.get("asks", [])
    key = "reviews.status.askedBy" if context.get("asker") else "reviews.status.asked"
    heading = text(key).format(n=item["review_rounds"], model=context.get("asker"))
    item["asksHeading"] = heading if item["asks"] else ""
    item["statusLine"] = _status_line(item, live, context, text, now)
    if item["phase"] == Phase.ready_to_merge.value:
        item["merge"] = _merge_facts(item, context, text)


def _closed_at(pr) -> datetime:
    return datetime.fromisoformat(pr.closed_at.replace("Z", "+00:00")).astimezone()


def local_midnight(now) -> datetime:
    return datetime.combine(now.astimezone().date(), time()).astimezone()


def finished_facts(keys, github, midnight, known) -> dict:
    """What was merged or closed since midnight, from GitHub once per pull request."""
    facts = {}
    for key in keys:
        try:
            pr = known.get(key) or github.get_pr_details(*key)
            closed = _closed_at(pr)
        except (QueueError, ValueError):
            continue  # Until GitHub can say when.
        if closed >= midnight:
            facts[key] = pr
    return facts


def finished_rows(facts, text) -> list[dict]:
    """The finished pull requests, the last one first."""
    rows = []
    for (repository, number), pr in sorted(facts.items(), key=lambda f: _closed_at(f[1])):
        key = "reviews.status.merged" if pr.is_merged else "reviews.status.closed"
        line = text(key).format(time=f"{_closed_at(pr):%H:%M}")
        row = dict(repository=repository, pr_number=number, title=pr.title, statusLine=line)
        rows.insert(0, row | dict(group="finished", step="merge"))
    return rows
