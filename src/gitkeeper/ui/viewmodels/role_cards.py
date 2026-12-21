"""Pure builders for the Home role cards."""

import re
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime

from gitkeeper.relay.config import AutopilotConfig
from gitkeeper.relay.ladder import short_name

_TIMEOUT = AutopilotConfig().fix_timeout_s // 60
_WORDS = re.compile(r"[-_]|(?<=[a-z0-9])(?=[A-Z])")
_FIELD_NAMES = (
    "state model modelNote seal repository number headline line timer edge primary secondary"
)
_FIELDS = _FIELD_NAMES.split()


def seal(repository: str) -> str:
    name = repository.rsplit("/", 1)[-1]
    words = [word for word in _WORDS.split(name) if word]
    letters = "".join(word[0] for word in words[:2]) if len(words) > 1 else name[:2]
    return letters.upper()


def _card(**values) -> dict:
    card = {f: "" for f in _FIELDS} | dict(state="empty", edge="none", number=0)
    if repository := values.get("repository"):
        values["seal"] = seal(repository)
    return card | values


def _text(translate, key, **values) -> str:
    text = translate(key)
    for name, value in values.items():
        text = text.replace("{" + name + "}", str(value))
    return text


def _running(translate, now, build) -> dict:
    elapsed = max(0, int((now - build.started_at).total_seconds()))
    ago = max(0, int((now - build.at).total_seconds()))
    key = "builder.secondsAgo" if ago < 60 else "builder.minutesAgo"
    ago_text = _text(translate, key, n=ago if ago < 60 else ago // 60)
    stuck, repo, num = build.stale(now), build.repository, build.number
    note = ""
    if build.took_over_from:
        note = _text(translate, "builder.tookOver", model=short_name(build.took_over_from))
    values = dict(model=short_name(build.model), modelNote=note, seal=seal(repo))
    values |= dict(repository=repo, number=num, timer=f"{elapsed // 60}:{elapsed % 60:02d}")
    if stuck:
        values |= dict(
            state="stuck", edge="problem", headline=_text(translate, "builder.stuck", n=num)
        )
        values |= dict(line=_text(translate, "builder.stuckLine", timeout=_TIMEOUT))
    else:
        values |= dict(state="building", edge="working", line=f"{build.text} · {ago_text}")
        values |= dict(headline=_text(translate, "builder.building", n=num, title=build.title))
    return _card(**values)


def _task(translate, next_task, first) -> dict:
    repo, num = next_task.repository, next_task.number
    values = dict(repository=repo, number=num, seal=seal(repo))
    blocked = bool(next_task.blocked_by)
    if blocked:
        blocker = min(next_task.blocked_by)
        values |= dict(
            state="waiting", headline=_text(translate, "nextTask.waitingOn", n=f"#{blocker}")
        )
        key, args = "builder.waitingLine", dict(repo=repo, n=num, blocker=blocker)
    else:
        values |= dict(state="ready", model=first, primary=translate("nextTask.start"))
        values |= dict(secondary=translate("reviews.action.workerPrompt"))
        key = "builder.ready"
        args = dict(n=num, title=next_task.title)
        values |= dict(headline=_text(translate, "builder.ready", **args))
        key = "builder.readyLine"
        args = dict(branch=next_task.branch)
    return _card(**values, line=_text(translate, key, **args))


def builder_card(
    *,
    translate: Callable[[str], str],
    now: datetime,
    live=None,
    build_models: Sequence[str] = (),
    resting: Mapping[str, datetime] | None = None,
    next_task=None,
    failure=None,
) -> dict:
    """The Builder card's state, first match wins, in the current language."""
    resting = resting or {}
    build = live if live is not None and live.kind == "build" else None
    first = short_name(build_models[0]) if build_models else ""
    if build is not None:
        return _running(translate, now, build)
    if failure is not None:
        repo, num, message = failure
        lines = message.splitlines()
        values = dict(state="stopped", repository=repo, number=num, edge="problem")
        values |= dict(headline=_text(translate, "builder.stopped", n=num))
        return _card(**values, line=lines[0] if lines else "")
    if build_models and all(model in resting for model in build_models):
        until = min(resting[model] for model in build_models)
        values = dict(state="resting", line=translate("builder.restingLine"))
        return _card(
            **values,
            headline=_text(translate, "builder.resting", time=until.astimezone().strftime("%H:%M")),
        )
    if next_task is not None:
        return _task(translate, next_task, first)
    return _card(
        model=first, headline=translate("builder.empty"), line=translate("builder.emptyLine")
    )
