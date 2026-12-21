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
    return {f: "" for f in _FIELDS} | {"state": "empty", "edge": "none", "number": 0, **values}


def _text(translate, key, **values) -> str:
    text = translate(key)
    for name, value in values.items():
        text = text.replace("{" + name + "}", str(value))
    return text


def _running_card(translate, now, build) -> dict:
    elapsed = max(0, int((now - build.started_at).total_seconds()))
    ago = max(0, int((now - build.at).total_seconds()))
    ago_key = "builder.secondsAgo" if ago < 60 else "builder.minutesAgo"
    ago_text = _text(translate, ago_key, n=ago if ago < 60 else ago // 60)
    note = ""
    if build.took_over_from:
        note = _text(translate, "builder.tookOver", model=short_name(build.took_over_from))
    common = {
        "model": short_name(build.model),
        "modelNote": note,
        "seal": seal(build.repository),
        "repository": build.repository,
        "number": build.number,
        "timer": f"{elapsed // 60}:{elapsed % 60:02d}",
    }
    if build.stale(now):
        return _card(
            **common,
            state="stuck",
            headline=_text(translate, "builder.stuck", n=build.number),
            line=_text(translate, "builder.stuckLine", timeout=_TIMEOUT),
            edge="problem",
        )
    return _card(
        **common,
        state="building",
        headline=_text(translate, "builder.building", n=build.number, title=build.title),
        line=f"{build.text} · {ago_text}",
        edge="working",
    )


def _task_card(translate, next_task, first) -> dict:
    if next_task.blocked_by:
        blocker = min(next_task.blocked_by)
        return _card(
            state="waiting",
            repository=next_task.repository,
            number=next_task.number,
            headline=_text(translate, "nextTask.waitingOn", n=f"#{blocker}"),
            line=_text(
                translate,
                "builder.waitingLine",
                repo=next_task.repository,
                n=next_task.number,
                blocker=blocker,
            ),
        )
    return _card(
        state="ready",
        model=first,
        seal=seal(next_task.repository),
        repository=next_task.repository,
        number=next_task.number,
        headline=_text(translate, "builder.ready", n=next_task.number, title=next_task.title),
        line=_text(translate, "builder.readyLine", branch=next_task.branch),
        primary=translate("nextTask.start"),
        secondary=translate("reviews.action.workerPrompt"),
    )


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
        return _running_card(translate, now, build)
    if failure is not None:
        repository, number, message = failure
        lines = message.splitlines()
        return _card(
            state="stopped",
            seal=seal(repository),
            repository=repository,
            number=number,
            headline=_text(translate, "builder.stopped", n=number),
            line=lines[0] if lines else "",
            edge="problem",
        )
    if build_models and all(model in resting for model in build_models):
        until = min(resting[model] for model in build_models)
        return _card(
            state="resting",
            headline=_text(translate, "builder.resting", time=until.astimezone().strftime("%H:%M")),
            line=translate("builder.restingLine"),
        )
    if next_task is not None:
        return _task_card(translate, next_task, first)
    return _card(
        model=first, headline=translate("builder.empty"), line=translate("builder.emptyLine")
    )
