"""Pure builders for the Home role cards."""

from collections import Counter
from dataclasses import replace

from gitkeeper.relay.autopilot import work_order
from gitkeeper.relay.config import AutopilotConfig
from gitkeeper.relay.engines import engine_for
from gitkeeper.relay.ladder import name_in
from gitkeeper.relay.state import MAX_CI_ATTEMPTS, MAX_REVIEW_ROUNDS, Phase
from gitkeeper.ui.viewmodels.review_points import ago_text, points_text, seal, timer_text
from gitkeeper.ui.viewmodels.reviews import blocked_context, owner

PICK_MODELS = "builder.pickModels"
_TIMEOUT = AutopilotConfig().fix_timeout_s // 60
_NAMES = "state model modelNote seal repository number headline line timer edge primary secondary"
_FIELDS = _NAMES.split()
_FIX_PHASES = (Phase.changes_requested, Phase.ci_failed)
_FIX_KINDS = ("fix", "fix_ci")
_STOPPED_STATES = ("paused", "stopped", "auth_needed", "error")


def _card(**values) -> dict:
    card = {f: "" for f in _FIELDS} | dict(state="empty", edge="none", number=0)
    if repository := values.get("repository"):
        values["seal"] = seal(repository)
    return card | values


def _text(translate, key, **values) -> str:
    return translate(key).format(**values)


def _first(models) -> str:
    return name_in(models[0], models) if models else ""


def _live_line(translate, now, live) -> str:
    if live.running and not (engine := engine_for(live.model)[0]).reports_steps:
        return _text(translate, "step.none", engine=engine.label)
    return f"{live.text} · {ago_text(translate, now, live.at)}"


def _live_values(translate, now, live, models) -> dict:
    """The parts that every running model's card has."""
    return dict(
        model=name_in(live.model, models),
        repository=live.repository,
        number=live.number,
        timer=timer_text(now, live.started_at),
        edge="working",
        line=_live_line(translate, now, live),
    )


def on_its_way(translate, now, live) -> dict:
    """The build that runs now, as Reviews shows it until its pull request opens."""
    if live is None:
        return {}
    values = _live_values(translate, now, live, ())
    minutes = max(0, int((now - live.started_at).total_seconds())) // 60
    key = "reviews.owner.minute" if minutes == 1 else "reviews.owner.minutes"
    spoken = dict(repo=live.repository, n=live.number, title=live.title, model=values["model"])
    spoken["time"] = _text(translate, key, n=minutes)
    return dict(
        seal=seal(live.repository),
        repository=live.repository,
        number=live.number,
        title=live.title,
        timer=values["timer"],
        line=_text(translate, "onItsWay.line", model=values["model"]),
        accessible=_text(translate, "onItsWay.accessible", **spoken),
    )


def _working(translate, now, live, models, **values) -> dict:
    """A build model's run; once it gives no sign of life, that is all the row says."""
    note = ""
    if live.took_over_from:
        earlier = name_in(live.took_over_from, models)
        note = _text(translate, "builder.tookOver", model=earlier)
    if live.stale(now):
        values = dict(state="stuck", edge="problem")
        values["headline"] = _text(translate, "builder.stuck", n=live.number)
        values["line"] = _text(translate, "builder.stuckLine", timeout=_TIMEOUT)
    return _card(**_live_values(translate, now, live, models) | dict(modelNote=note) | values)


def _running(translate, now, build, models) -> dict:
    headline = _text(translate, "builder.building", n=build.number, title=build.title)
    return _working(translate, now, build, models, state="building", headline=headline)


def _buttons(translate, next_task, wait_key) -> dict:
    """What the owner can do with the next task; a build starts only when nothing is in the way."""
    if next_task is None or next_task.blocked_by:
        return {}
    start = next_task.prompt_available and not wait_key
    return dict(primary=translate("nextTask.start") if start else "")


def _task_names(tasks) -> str:
    return ", ".join(f"{repository.rsplit('/', 1)[-1]} #{number}" for repository, number in tasks)


def _then_line(translate, next_task) -> str:
    """What the picker passed over, else what follows; empty when there is neither."""
    if skipped := next_task.skipped_blocked:
        key = "builder.skippedOne" if len(skipped) == 1 else "builder.skipped"
        return _text(translate, key, n=len(skipped), tasks=_task_names(skipped))
    if next_task.following:
        return _text(translate, "builder.then", tasks=_task_names(next_task.following))
    return ""


def _task(translate, next_task, first, wait_key) -> dict:
    repo, num = next_task.repository, next_task.number
    values = dict(repository=repo, number=num, seal=seal(repo))
    if next_task.blocked_by:
        headline = _text(translate, "builder.waiting", n=min(next_task.blocked_by))
        values |= dict(state="waiting", headline=headline)
        key, args = "builder.waitingLine", {}
    else:
        values |= dict(state="ready", model=first, **_buttons(translate, next_task, wait_key))
        args = dict(n=num, title=next_task.title)
        values |= dict(headline=_text(translate, "builder.ready", **args))
        key, args = wait_key or "builder.readyLine", dict(branch=next_task.branch)
        if not next_task.prompt_available:
            key = "nextTask.noPrompt"
        elif not wait_key and (after := _then_line(translate, next_task)):
            return _card(**values, line=after, thenLine=after)
    return _card(**values, line=_text(translate, key, **args))


def builds_off_line(translate, off) -> str:
    engine, reason = off
    return _text(translate, f"builder.off.{reason}", engine=engine)


def builder_card(translate, now, live, *, next_task=None, builds_off=None, **known) -> dict:
    """The Builder card, with what is known about the queue in every state.

    `builds_off` is the engine that builds need, and why it can't run.
    """
    if builds_off and (live is None or live.kind != "build"):
        line = builds_off_line(translate, builds_off)
        card = _card(state="off", headline=translate("builder.off"), line=line)
    else:
        card = _builder_state(translate, now, live, next_task=next_task, **known)
    count = next_task.queue_count if next_task else 0
    if count and card["state"] in ("building", "stuck"):
        count -= 1  # the task being built isn't waiting
    label = _text(translate, "builder.queue", n=count) if count else translate("queuePage.title")
    card["queue"] = "" if card["state"] == "empty" else label  # the way to the Queue page
    return dict(thenLine="") | card | dict(queueCount=count)


def _builder_state(
    translate,
    now,
    live,
    build_models=(),
    resting=None,
    next_task=None,
    failure=None,
    wait_key="",
    error="",
    problem=0,
    offline=False,
):
    """The Builder card's state, first match wins, in the current language.

    `wait_key` names why no build can start now, and `error` why the next task isn't known.
    `problem` is the id of the failed build's stored problem; `offline` says that GitHub
    can't be reached.
    """
    resting = resting or {}
    build = live if live is not None and live.kind == "build" else None
    first = _first(build_models)
    if build is not None:
        return _running(translate, now, build, build_models)
    if failure is not None:
        repo, num, message = failure
        values = dict(state="stopped", repository=repo, number=num, edge="problem")
        values |= dict(headline=_text(translate, "builder.stopped", n=num))
        values |= _buttons(translate, next_task, wait_key)
        if problem:
            values |= dict(secondary=translate("details.show"), problem=problem)
        if wait_key == PICK_MODELS:
            return _card(**values, line=translate(wait_key))
        return _card(**values, line=message.splitlines()[0] if message else "")
    if wait_key != PICK_MODELS and build_models and all(model in resting for model in build_models):
        until = min(resting[model] for model in build_models)
        time = until.astimezone().strftime("%H:%M")
        values = dict(state="resting", line=translate("builder.restingLine"))
        return _card(**values, headline=_text(translate, "builder.resting", time=time))
    if next_task is not None:
        return _task(translate, next_task, first, wait_key)
    if wait_key == PICK_MODELS:
        line = translate("builder.noModelLine")
        return _card(headline=translate("builder.noModel"), line=line)
    if offline:
        return _card(state="waiting", model=first, headline=translate("headline.offline"))
    if error:
        return _card(state="unknown", model=first, headline=error, edge="problem")
    return _card(
        model=first, headline=translate("builder.empty"), line=translate("builder.emptyLine")
    )


def _points_from(translate, data, key) -> str:
    """How much a review asked for, and which model did when that is known."""
    points, model = data.points.get(key, []), data.asked_by.get(key)
    if not model:
        return points_text(translate, points)
    count, name = len(points) or 1, name_in(model, data.review)
    which = "builders.point" if count == 1 else "builders.points"
    return _text(translate, which, n=count, model=name)


def _attempt(translate, record) -> str:
    return _text(translate, "reviewer.attempt", n=record.ci_attempts, max=MAX_CI_ATTEMPTS)


def _fixing(translate, now, live, data) -> dict:
    key = (live.repository, live.number)
    record = next((r for r in data.active if (r.repository, r.number) == key), None)
    if live.kind == "fix_ci":
        state, count = "fixingCi", _attempt(translate, record) if record else ""
    else:
        done = max(1, record.review_rounds) if record else 1  # Reset sets the rounds to 0.
        state, count = "fixing", _text(translate, "reviewer.round", n=done, max=MAX_REVIEW_ROUNDS)
    args = dict(n=live.number, points=_points_from(translate, data, key))
    line = " · ".join(filter(None, (_live_line(translate, now, live), count)))
    headline = _text(translate, f"reviewer.{state}", **args)
    return _working(translate, now, live, data.worker, state=state, headline=headline, line=line)


def queued_row(translate, card, startable, answer) -> dict | None:
    """The queue's next task, beside a build; None when there is nothing to name.

    `startable` is what Start builder starts, and `answer` what the last lookup found: during
    a build the first is the task being built.
    """
    task = startable if card["state"] == "stopped" else answer
    if card["state"] not in ("building", "stuck", "stopped") or task is None or task.blocked_by:
        return None
    ready = ((task.repository, task.number), *task.following)
    if card["state"] != "stopped":
        ready = [key for key in ready if key != (card["repository"], card["number"])]
    if not ready:
        return None
    values = dict(state="upNext", repository=ready[0][0], number=ready[0][1])
    values["headline"] = _text(translate, "builders.queued", task=_task_names(ready[:1]))
    return as_row(_card(**values, line=translate("builders.queuedLine")), quiet=True)


def _review_before(live, data, order, fix) -> int:
    """The number of the review that runs now or starts before this fix; 0 when none does."""
    if live is not None and (live.repository, live.number) != (fix.repository, fix.number):
        return live.number
    kind, first = order[0]
    free = kind == "review" and not data.no_models and not back_at(data.review, data.resting)
    return first.number if free else 0


def _waiting_fix(translate, live, data, order, fix) -> dict:
    """A fix that GitKeeper starts by itself, and what it waits for."""
    why = ""
    if data.builds_off or data.no_build_models:
        why = translate("reviews.owner.noBuildModel")
    elif time := back_at(data.worker, data.resting):
        why = _text(translate, "reviews.owner.restingFix", time=time)
    elif before := _review_before(live, data, order, fix):
        why = _text(translate, "builders.afterReview", n=before)
    if why:
        return _pr_card(translate, fix, "waiting", "reviewer.waitsFix", why)
    if fix.phase is Phase.ci_failed:
        what = _attempt(translate, fix)
    else:
        what = _points_from(translate, data, (fix.repository, fix.number))
    line = f"{translate('builders.startsItself')} · {what}"
    return _pr_card(translate, fix, "upNext", "builders.nextFix", line, model=_first(data.worker))


def as_row(card, quiet=False) -> dict:
    """A card's map with every key that a row of a card has."""
    return dict(queue="", queueCount=0, thenLine="") | card | dict(quiet=quiet)


def _counted(row) -> str:
    """What the card's header counts a row as; one that waits or is quiet doesn't count."""
    if (state := row.get("state")) in ("stuck", "stopped", "blocked"):
        return state
    return dict(working="working", ready="needsYou", needsYou="needsYou").get(row.get("edge"), "")


def summary(translate, rows) -> str:
    """How a card stands, in words: `1 working, 1 stuck`."""
    counts = Counter(filter(None, map(_counted, rows)))
    many = {"working": "workingMany", "stuck": "stuckMany"}
    keys = ((many.get(what, what) if n > 1 else what, n) for what, n in counts.items())
    return ", ".join(_text(translate, f"count.{key}", n=n) for key, n in keys)


def fix_row(translate, now, live, data, home_state="working") -> dict:
    """The fix that runs or comes next, for the Builders card; `live` is the relay's own run."""
    if live is not None and live.kind in _FIX_KINDS:
        return as_row(_fixing(translate, now, live, data))
    order = work_order(data.active, data.focus)
    fix = next((record for _, record in order if record.phase in _FIX_PHASES), None)
    if fix is None:
        idle = dict(headline=translate("builders.noFix"), line=translate("builders.noFixLine"))
        return as_row(_card(state="idle", **idle), quiet=True)
    if home_state in _STOPPED_STATES:
        return as_row(_stopped(translate, fix, home_state))
    return as_row(_waiting_fix(translate, live, data, order, fix), quiet=True)


def _pick(data, *phases):
    """The open PR in one of the phases: the one GitKeeper works on, else the newest."""
    matches = (r for r in data.active if r.phase in phases)
    return max(
        matches, key=lambda r: ((r.repository, r.number) == data.focus, r.number), default=None
    )


def _pr_card(translate, record, state, key, line, **values) -> dict:
    """A card about a pull request that no model works on now."""
    values |= dict(repository=record.repository, number=record.number)
    return _card(state=state, headline=_text(translate, key, n=record.number), line=line, **values)


def _ready(translate, data) -> dict | None:
    if ready := _pick(data, Phase.ready_to_merge):
        model = data.approved_by.get((ready.repository, ready.number), "")
        approved = _text(translate, "reviewer.approved", n=ready.review_rounds + 1)
        values = dict(edge="ready", primary=translate("reviewer.merge"))
        values["model"] = name_in(model, data.review) if model in data.review else ""
        line = " · ".join(filter(None, (ready.title, approved)))
        return _pr_card(translate, ready, "ready", "reviewer.ready", line, **values)
    return None


def _blocked(translate, data, now, first) -> dict | None:
    if blocked := _pick(data, Phase.blocked):
        context = blocked_context(blocked.blocked_reason or "")
        line = _owner_line(translate, now, blocked, context)
        if context["blockedKey"] == "blocked.review_rounds_exhausted":
            line = _text(translate, "reviewer.outOfRounds", n=MAX_REVIEW_ROUNDS)
        values = dict(model=first, edge="problem", secondary=translate("reviews.why"))
        if problem := data.blocked_problems.get((blocked.repository, blocked.number)):
            values["problem"] = problem
        return _pr_card(translate, blocked, "blocked", "reviewer.blocked", line, **values)
    return None


def _your_turn(translate, data, now, first) -> dict | None:
    """Ready to merge, or blocked: both wait for the owner."""
    return _ready(translate, data) or _blocked(translate, data, now, first)


def _owner_line(translate, now, record, context) -> str:
    """The sentence that Reviews shows for the same pull request."""
    item = dict(repository=record.repository, pr_number=record.number, phase=record.phase.value)
    item |= dict(review_rounds=record.review_rounds, ci_attempts=record.ci_attempts)
    return owner(item, {}, context, True, translate, now)[1]


def _stopped(translate, waiting, home_state) -> dict:
    key = "reviewer.waitsFix" if waiting.phase in _FIX_PHASES else "reviewer.waitsReview"
    line, start = translate("reviewer.stoppedLine"), translate("home.start")
    card = _pr_card(translate, waiting, "stoppedByYou", key, line, primary=start)
    if home_state == "paused":
        card["headline"] = _text(translate, "reviewer.stopped", what=card["headline"])
    return card


def back_at(models, resting) -> str:
    """When the first model returns; empty while one of them can run."""
    if not models or any(model not in resting for model in models):
        return ""
    return min(resting[model] for model in models).astimezone().strftime("%H:%M")


def _up_next(translate, data, now, waiting) -> dict:
    fix = waiting.phase in _FIX_PHASES
    models = data.worker if fix else data.review
    context = dict(points=data.points.get((waiting.repository, waiting.number), []))
    if time := back_at(models, data.resting):
        context |= dict(restingKey="reviews.owner.restingFix", restingTime=time)
    if fix and data.builds_off:
        context |= dict(restingKey="reviews.owner.noBuildModel", restingTime="")
    line = _owner_line(translate, now, waiting, context)
    if fix and data.builds_off:
        return _pr_card(translate, waiting, "upNext", "reviewer.waitsFix", line)
    key = "reviewer.nextFix" if fix else "reviewer.nextReview"
    return _pr_card(translate, waiting, "upNext", key, line, model=_first(models))


def _round(translate, n) -> str:
    return _text(translate, "reviewer.round", n=n, max=MAX_REVIEW_ROUNDS)


def _reviewing(translate, now, live, data, record) -> dict:
    values = _live_values(translate, now, live, data.review) | dict(state="reviewing")
    values["headline"] = _text(translate, "reviewer.reviewing", n=live.number, title=live.title)
    values["line"] += " · " + _round(translate, record.review_rounds + 1 if record else 1)
    if live.stale(now):
        values |= dict(state="stuck", edge="problem", line=translate("reviewer.stuckLine"))
        values["headline"] = _text(translate, "builder.stuck", n=live.number)
    return _card(**values)


def _review_to_come(translate, now, fixing, data, home_state) -> dict | None:
    """The review that comes next, or when a model for it is back."""
    order = work_order(data.active, data.focus)
    waiting = next((record for kind, record in order if kind == "review"), None)
    if waiting and home_state in _STOPPED_STATES:
        return as_row(_stopped(translate, waiting, home_state))
    if time := back_at(data.review, data.resting):
        headline = _text(translate, "builder.resting", time=time)
        line = translate("reviewer.restingLine")
        return as_row(_card(state="resting", headline=headline, line=line))
    if waiting and fixing:
        line = _text(translate, "reviewers.afterFix", n=fixing.number)
        card = _pr_card(translate, waiting, "waiting", "reviewer.waitsReview", line)
        return as_row(card, quiet=True)
    return as_row(_up_next(translate, data, now, waiting)) if waiting else None


def _held(translate, data, fixing, record) -> list:
    """The pull requests that a fix or CI holds; `fixing` is the running fix of `record`."""
    rows, first = [], _first(data.review)
    order = work_order(data.active, data.focus)
    if not fixing:
        record = next((record for kind, record in order if kind == "fix"), None)
    if fix := fixing or record:
        rounds = record.review_rounds if record else 0
        line = _text(translate, "reviewers.then", round=_round(translate, rounds + 1))
        rows.append(_pr_card(translate, fix, "waiting", "reviewers.waitsFix", line, model=first))
    if pending := _pick(data, Phase.ci_pending):
        args = (pending, "waitingCi", "reviewer.waitingCi", translate("reviewer.ciLine"))
        rows.append(_pr_card(translate, *args, model=first))
    return [as_row(row, quiet=True) for row in rows]


def _the_rest(translate, data, rows) -> dict:
    """The row after everything that has one of its own."""
    named = {(row["repository"], row["number"]) for row in rows}
    left = sum((r.repository, r.number) not in named for r in data.active)
    if not left:
        headline, line = translate("reviewers.noOther"), translate("reviewer.idleLine")
    else:
        key = "reviewers.moreOne" if left == 1 else "reviewers.more"
        headline, line = _text(translate, key, n=left), translate("reviewers.moreLine")
    return as_row(_card(state="idle", headline=headline, line=line), quiet=True)


def reviewer_rows(translate, now, live, data, home_state="working") -> list[dict]:
    """The two pull requests that matter most to a reviewer, the owner's turn first.

    `live` is the relay's own run. The pull request it is about has one row, whatever its phase.
    """
    first = _first(data.review)
    if live is None and not data.active:
        idle = dict(headline=translate("reviewer.idle"), line=translate("reviewer.idleLine"))
        return [as_row(_card(state="idle", model=first, **idle)), as_row(_card(), quiet=True)]
    key = (live.repository, live.number) if live else None
    record = next((r for r in data.active if (r.repository, r.number) == key), None)
    others = replace(data, active=tuple(r for r in data.active if r is not record))
    fixing = live if live and live.kind in _FIX_KINDS else None
    ready, blocked = _ready(translate, others), _blocked(translate, others, now, first)
    review = _reviewing(translate, now, live, data, record) if live and not fixing else None
    order = (ready, review, blocked) if ready else (blocked, review)
    rows = [as_row(row) for row in order if row]
    if to_come := _review_to_come(translate, now, fixing, others, home_state):
        rows.append(to_come)
    rows = [*rows, *_held(translate, others, fixing, record)][:2]
    while len(rows) < 2:
        rows.append(_the_rest(translate, data, rows))
    return rows


def _waiting(translate, now, data, home_state) -> dict:
    """The Reviewer card while no model works; the first match wins."""
    first = _first(data.review)
    if card := _your_turn(translate, data, now, first):
        return card
    waiting = next((record for _, record in work_order(data.active, data.focus)), None)
    if waiting and home_state in _STOPPED_STATES:
        return _stopped(translate, waiting, home_state)
    if time := back_at(data.review, data.resting):
        headline = _text(translate, "builder.resting", time=time)
        return _card(state="resting", headline=headline, line=translate("reviewer.restingLine"))
    if waiting:
        return _up_next(translate, data, now, waiting)
    if pending := _pick(data, Phase.ci_pending):
        line = translate("reviewer.ciLine")
        return _pr_card(translate, pending, "waitingCi", "reviewer.waitingCi", line, model=first)
    idle = dict(headline=translate("reviewer.idle"), line=translate("reviewer.idleLine"))
    return _card(state="idle", model=first, **idle)


def reviewer_card(translate, now, live, data, home_state="working"):
    """The Reviewer card's state from the running step and Home's snapshot of the store."""
    if live is None:
        return _waiting(translate, now, data, home_state)
    key = (live.repository, live.number)
    record = next((r for r in data.active if (r.repository, r.number) == key), None)
    models = data.review if live.kind == "review" else data.worker
    state, count, limit = "fixing", "reviewer.round", MAX_REVIEW_ROUNDS
    done = max(1, record.review_rounds) if record else 1  # Reset sets the rounds to 0.
    args = dict(n=live.number, title=live.title)
    if live.kind == "review":
        state, done = "reviewing", record.review_rounds + 1 if record else 1
    elif live.kind == "fix_ci":
        state, count, limit = "fixingCi", "reviewer.attempt", MAX_CI_ATTEMPTS
        done = record.ci_attempts if record else 1
    else:
        args["points"] = points_text(translate, data.points.get(key, []))
    values = _live_values(translate, now, live, models) | dict(state=state)
    values["headline"] = _text(translate, f"reviewer.{state}", **args)
    values["line"] += " · " + _text(translate, count, n=done, max=limit)
    if state != "reviewing":
        values["modelNote"] = translate("reviewer.buildModel")
    if live.stale(now):
        values |= dict(edge="problem", line=translate("reviewer.stuckLine"))
    return _card(**values)
