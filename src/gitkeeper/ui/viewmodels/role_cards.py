"""Pure builders for the Home role cards."""

import re

from gitkeeper.relay.config import AutopilotConfig
from gitkeeper.relay.ladder import short_name
from gitkeeper.relay.state import MAX_CI_ATTEMPTS, MAX_REVIEW_ROUNDS

_TIMEOUT = AutopilotConfig().fix_timeout_s // 60
_WORDS = re.compile(r"[-_]|(?<=[a-z0-9])(?=[A-Z])")
_NAMES = "state model modelNote seal repository number headline line timer edge primary secondary"
_FIELDS = _NAMES.split()


def seal(repository: str) -> str:
    name = repository.rsplit("/", 1)[-1]
    words = [word for word in _WORDS.split(name) if word]
    return ("".join(word[0] for word in words[:2]) if len(words) > 1 else name[:2]).upper()


def _card(**values) -> dict:
    card = {f: "" for f in _FIELDS} | dict(state="empty", edge="none", number=0)
    if repository := values.get("repository"):
        values["seal"] = seal(repository)
    return card | values


def _text(translate, key, **values) -> str:
    return translate(key).format(**values)


def _live_values(translate, now, live) -> dict:
    """The parts that every running model's card has."""
    elapsed = max(0, int((now - live.started_at).total_seconds()))
    ago = max(0, int((now - live.at).total_seconds()))
    key = "builder.secondsAgo" if ago < 60 else "builder.minutesAgo"
    ago_text = _text(translate, key, n=ago if ago < 60 else ago // 60)
    return dict(
        model=short_name(live.model),
        repository=live.repository,
        number=live.number,
        timer=f"{elapsed // 60}:{elapsed % 60:02d}",
        edge="working",
        line=f"{live.text} · {ago_text}",
    )


def _running(translate, now, build) -> dict:
    num = build.number
    note = ""
    if build.took_over_from:
        note = _text(translate, "builder.tookOver", model=short_name(build.took_over_from))
    values = _live_values(translate, now, build) | dict(modelNote=note)
    if build.stale(now):
        values |= dict(
            state="stuck", edge="problem", headline=_text(translate, "builder.stuck", n=num)
        )
        values |= dict(line=_text(translate, "builder.stuckLine", timeout=_TIMEOUT))
    else:
        headline = _text(translate, "builder.building", n=num, title=build.title)
        values |= dict(state="building", headline=headline)
    return _card(**values)


def _task(translate, next_task, first) -> dict:
    repo, num = next_task.repository, next_task.number
    values = dict(repository=repo, number=num, seal=seal(repo))
    if next_task.blocked_by:
        blocker = min(next_task.blocked_by)
        values |= dict(
            state="waiting", headline=_text(translate, "nextTask.waitingOn", n=f"#{blocker}")
        )
        key, args = "builder.waitingLine", dict(repo=repo, n=num, blocker=blocker)
    else:
        values |= dict(state="ready", model=first, primary=translate("nextTask.start"))
        values |= dict(secondary=translate("reviews.action.workerPrompt"))
        args = dict(n=num, title=next_task.title)
        values |= dict(headline=_text(translate, "builder.ready", **args))
        key = "builder.readyLine"
        args = dict(branch=next_task.branch)
    return _card(**values, line=_text(translate, key, **args))


def builder_card(translate, now, live, build_models=(), resting=None, next_task=None, failure=None):
    """The Builder card's state, first match wins, in the current language."""
    resting = resting or {}
    build = live if live is not None and live.kind == "build" else None
    first = short_name(build_models[0]) if build_models else ""
    if build is not None:
        return _running(translate, now, build)
    if failure is not None:
        repo, num, message = failure
        values = dict(state="stopped", repository=repo, number=num, edge="problem")
        values |= dict(headline=_text(translate, "builder.stopped", n=num))
        return _card(**values, line=message.splitlines()[0] if message else "")
    if build_models and all(model in resting for model in build_models):
        until = min(resting[model] for model in build_models)
        time = until.astimezone().strftime("%H:%M")
        values = dict(state="resting", line=translate("builder.restingLine"))
        return _card(**values, headline=_text(translate, "builder.resting", time=time))
    if next_task is not None:
        return _task(translate, next_task, first)
    return _card(
        model=first, headline=translate("builder.empty"), line=translate("builder.emptyLine")
    )


def reviewer_card(translate, now, live, review_models=(), record=None, points=1):
    """The Reviewer card's state while a model works; `record` is the pull request it is on."""
    if live is None:
        return _card(
            state="idle",
            model=short_name(review_models[0]) if review_models else "",
            headline=translate("reviewer.idle"),
            line=translate("reviewer.idleLine"),
        )
    state, count, limit = "fixing", "reviewer.round", MAX_REVIEW_ROUNDS
    done = record.review_rounds if record else 1
    args = dict(n=live.number, title=live.title)
    if live.kind == "review":
        state, done = "reviewing", record.review_rounds + 1 if record else 1
    elif live.kind == "fix_ci":
        state, count, limit = "fixingCi", "reviewer.attempt", MAX_CI_ATTEMPTS
        done = record.ci_attempts if record else 1
    else:
        key = "reviewer.point" if points == 1 else "reviewer.points"
        args["points"] = _text(translate, key, n=points)
    values = _live_values(translate, now, live) | dict(state=state)
    values["headline"] = _text(translate, f"reviewer.{state}", **args)
    values["line"] += " · " + _text(translate, count, n=done, max=limit)
    if state != "reviewing":
        values["modelNote"] = translate("reviewer.buildModel")
    if live.stale(now):
        values |= dict(edge="problem", line=translate("reviewer.stuckLine"))
    return _card(**values)
