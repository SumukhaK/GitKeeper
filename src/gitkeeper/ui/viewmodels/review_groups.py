"""What Reviews says about each pull request: its group, step and status line."""

from datetime import datetime

from gitkeeper.relay.state import MAX_REVIEW_ROUNDS, Phase
from gitkeeper.ui.viewmodels.review_points import ago_text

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


def _plural(text, key, count) -> str:
    return text(key if count == 1 else f"{key}s").format(n=count)


def _running(item, live, context, text, now) -> str:
    kind = "fixingCi" if live["fixesCi"] else "fixing" if live["kind"] == "fix" else "reviewing"
    rounds = item["review_rounds"] + (kind == "reviewing")
    points = context.get("points", 1)
    return text(f"reviews.status.{kind}").format(
        model=live["model"],
        n=rounds,
        points=_plural(text, "reviews.status.point", points),
        ago=ago_text(text, now, datetime.fromisoformat(live["at"])),
    )


def _ready(item, context, text) -> str:
    parts = [text("reviews.status.ciPassed")] if context.get("has_checks") else []
    n = item["review_rounds"] + 1
    if model := context.get("approver"):
        parts.append(text("reviews.status.approvedBy").format(model=model, n=n))
    else:
        parts.append(text("reviewer.approved").format(n=n))
    return " · ".join(parts)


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
    item["statusLine"] = _status_line(item, live, context, text, now)
