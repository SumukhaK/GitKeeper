"""Reviews page state: pull request cards, their actions and the autopilot status."""

import sqlite3
import threading
from datetime import datetime, timezone
from functools import wraps

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay import ladder, live_steps, state
from gitkeeper.relay.actions import RelayActions
from gitkeeper.relay.explain import explain
from gitkeeper.relay.prompts import asked_points
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.verdict import VerdictError
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels import review_groups
from gitkeeper.ui.viewmodels.review_points import points_text, seal, timer_text

_ACTIONS = {
    state.Phase.ci_failed: ["ci_fix_prompt"],
    state.Phase.review_needed: ["review_packet"],
    state.Phase.awaiting_verdict: ["review_packet", "submit_verdict", "re_review"],
    state.Phase.ready_to_merge: ["merge"],
    state.Phase.blocked: ["reset"],
}


_STATUS_KEYS = {
    "autopilot off": "autopilot.off",
    "autopilot paused": "autopilot.paused",
    "autopilot stopped": "autopilot.stopped",
    "autopilot starting": "autopilot.starting",
    "idle: nothing to do": "autopilot.idle",
    "Stopped. Nothing is running.": "home.nothingRuns",
}

_REVIEW_PHASES = (state.Phase.review_needed, state.Phase.awaiting_verdict)
_FIX_PHASES = (state.Phase.changes_requested, state.Phase.ci_failed)
_YOU_PHASES = (*_REVIEW_PHASES, *_FIX_PHASES)


def blocked_context(reason: str) -> dict[str, str]:
    """A saved block reason, such as "size_cap: 612/400", as its text key and its details."""
    code, _, details = reason.partition(":")
    return {"blockedKey": f"blocked.{code}" if code else "", "blockedAsks": details.strip()}


def blocked_line(context, text) -> str:
    """Why a PR is blocked, in words; empty when no reason was saved."""
    key, details = context.get("blockedKey", ""), context.get("blockedAsks", "")
    if not key:
        return ""
    if (line := text(key)) == key:  # A code without words of its own.
        return text(explain("unknown").title_key)
    size, _, limit = details.partition("/")
    for name, value in dict(asks=details, checks=details, size=size, limit=limit).items():
        line = line.replace("{" + name + "}", value)
    return line


def owner(item, live, context, runs, text, now):
    """Who takes the next step on one PR; the first match wins."""
    phase = state.Phase(item["phase"])
    if live and live["repository"] == item["repository"] and live["number"] == item["pr_number"]:
        key = "reviews.owner.runningFix" if live["kind"] == "fix" else "reviews.owner.runningReview"
        timer = timer_text(now, datetime.fromisoformat(live["startedAt"]))
        return "running", text(key).replace("{model}", live["model"]).replace("{time}", timer)
    if phase is state.Phase.ready_to_merge:
        return "you", ""
    if phase is state.Phase.blocked:
        return "you", blocked_line(context, text)
    if not runs and phase in _YOU_PHASES:
        return "you", text("reviews.owner.stopped")
    if context.get("restingKey"):
        return "you", text(context["restingKey"]).replace("{time}", context["restingTime"])
    if phase is state.Phase.ci_pending:
        return "gitkeeper", text("reviews.owner.waitingCi")
    if phase in _REVIEW_PHASES:
        line = text("reviews.owner.nextReview").replace("{n}", str(item["review_rounds"] + 1))
        return "gitkeeper", line.replace("{max}", str(state.MAX_REVIEW_ROUNDS))
    if phase is state.Phase.changes_requested:
        points = points_text(text, context.get("points", []))
        return "gitkeeper", text("reviews.owner.nextFix").replace("{points}", points)
    if phase is state.Phase.ci_failed:
        line = text("reviews.owner.nextCiFix").replace("{n}", str(item["ci_attempts"]))
        return "gitkeeper", line.replace("{max}", str(state.MAX_CI_ATTEMPTS))
    return "gitkeeper", ""


def _reason(item, context, text) -> str:
    """Why one PR is blocked, or what last went wrong with it; empty when nothing did."""
    line, count = item["ownerLine"], context.get("problemCount", 0)
    if item["phase"] != state.Phase.blocked.value:
        line = text(context["problemKey"]) if count else ""
    elif line:
        line = text("reviews.blocked").replace("{line}", line)
    seen = text("details.seen").replace("{n}", str(count)) if count > 1 else ""
    return " · ".join(filter(None, (line, seen)))


def _owner_context(items, store, now, ladders, required_checks, templates):
    """The store-backed facts the owner rule needs, gathered off the UI thread."""
    review, fix = ladders(store) if ladders is not None else ((), ())
    resting = store.resting_models(now)
    pairs = (("review", review), ("fix", fix))
    unavailable = {k: ladder.all_unavailable(m, store) for k, m in pairs}
    context = {}
    for item in items:
        phase = state.Phase(item["phase"])
        if phase in _REVIEW_PHASES:
            models, kind = review, "review"
        elif phase in _FIX_PHASES:
            models, kind = fix, "fix"
        else:
            models, kind = (), ""
        times = [resting[model] for model in models if model in resting]
        resting_key, resting_time = "", ""
        if times and unavailable.get(kind):
            resting_key = f"reviews.owner.resting{'Fix' if kind == 'fix' else 'Review'}"
            resting_time = f"{min(times).astimezone():%H:%M}"
        if kind == "fix" and ladder.builds_off(fix, store):
            resting_key = "reviews.owner.noBuildModel"
        repository, number = item["repository"], item["pr_number"]
        problem = next(iter(store.problems(repository=repository, number=number, limit=1)), None)
        item["problem"] = problem.id if problem else 0
        context[f"{repository}#{number}"] = {
            "problemKey": explain(problem.code).title_key if problem else "",
            "problemCount": problem.count if problem else 0,
            "restingKey": resting_key,
            "restingTime": resting_time,
            **blocked_context(item["blocked_reason"]),
            "points": asked_points(item["worker_prompt"], templates.get(repository, {}))
            if phase is state.Phase.changes_requested
            else [],
            "required": len(required_checks.get(repository, ())),
            "approver": item["last_model"]
            if item["last_model"] in map(ladder.short_name, review)
            else "",
        }
    return context


def _error_text(error: Exception) -> str:
    """Show reasons the owner can act on; hide internal failures behind one line."""
    if isinstance(error, (QueueError, VerdictError)):
        return str(error)
    return "The request could not be completed."


def _safe(method):
    @wraps(method)
    def call(self, *args):
        self._error = ""
        result = None
        try:
            result = method(self, *args)
        except (QueueError, VerdictError, ValueError, KeyError, sqlite3.Error) as error:
            self._error = _error_text(error)
        self.changed.emit()
        return result if result is not None else method.__annotations__["return"]()

    return call


class ReviewsViewModel(QObject):
    changed = Signal()
    refreshed = Signal()
    prOpened = Signal()
    busyChanged = Signal()
    autopilot_status_posted = Signal(str)
    # Emitted right after the status line that names the problem.
    problem_posted = Signal(int)
    actionCompleted = Signal(str, str, int, str)
    _items_loaded = Signal(object)
    _facts_loaded = Signal(object)

    def __init__(
        self,
        github,
        store,
        templates,
        required_checks,
        *,
        autopilot_enabled=False,
        review_status=(),
        refresh_async=False,
        actions_async=False,
        translator=None,
        ladders=None,
        verdict_recorded=lambda store: None,
    ) -> None:
        super().__init__()
        self._review_status = frozenset(review_status)
        self._actions = RelayActions(
            github, store, templates, required_checks, review_status=self._review_status
        )
        self._github = self._actions.github
        self._store = self._actions.store
        self._templates = templates
        self._required_checks = required_checks
        self._items = []
        self._error = self._error_pr = ""
        self._autopilot_enabled = autopilot_enabled
        self._autopilot_status = "autopilot starting" if autopilot_enabled else "autopilot off"
        self._resting = ""
        self._paused = False
        self._focus_pr = self._stored_focus = self._opened_pr = ""
        self._focus_notice = ""
        self._translator = translator
        self._refresh_async = refresh_async
        self._refresh_loading = self._refresh_again = False
        self._refresh_thread = None
        self._actions_async = actions_async
        self._action_thread = None
        self._busy = {}
        self._merged = set()
        self._facts, self._finished_facts, self._finished = {}, {}, []
        self._facts_thread = self._facts_next = None
        self._ladders = ladders
        self._verdict_recorded = verdict_recorded  # Gets the store the verdict is in.
        self._owner_context = {}
        self._live_reviewer = {}
        self._text = translator.text if translator is not None else Translator().text
        self._live_timer = QTimer(self)
        self._live_timer.setInterval(1000)
        self._live_timer.timeout.connect(self._poll_live_reviewer)
        self._facts_timer = QTimer(self, interval=60_000, singleShot=True)
        self._facts_timer.timeout.connect(self._reload_facts)
        self._items_loaded.connect(self._apply_items)
        self._facts_loaded.connect(self._apply_facts)
        if translator is not None:
            translator.changed.connect(self._apply_owners)
        self.autopilot_status_posted.connect(self._show_autopilot_status)

    items = Property("QVariantList", lambda self: self._items, notify=changed)
    finished = Property("QVariantList", lambda self: self._finished, notify=changed)
    review_waiting = Property(
        bool,
        lambda self: any("review_packet" in i["allowed_actions"] for i in self._items),
        notify=changed,
    )
    # Pull requests with an action in flight: "owner/repo#number" -> action. Its own signal,
    # because changed rebuilds the cards and would clear a half-typed verdict.
    busyActions = Property("QVariantMap", lambda self: dict(self._busy), notify=busyChanged)
    error_message = Property(str, lambda self: self._error, notify=changed)
    autopilotEnabled = Property(bool, lambda self: self._autopilot_enabled, notify=changed)

    @Property(str, notify=changed)
    def autopilotStatus(self) -> str:
        key = _STATUS_KEYS.get(self._autopilot_status)
        if key is None or self._translator is None:
            return self._autopilot_status
        return self._translator.text(key)

    autopilotPaused = Property(bool, lambda self: self._paused, notify=changed)
    restingModels = Property(str, lambda self: self._resting, notify=changed)
    focusPr = Property(str, lambda self: self._focus_pr, notify=changed)
    focusNotice = Property(str, lambda self: self._focus_notice, notify=changed)
    liveReviewer = Property("QVariantMap", lambda self: dict(self._live_reviewer), notify=changed)
    youCount = Property(
        int, lambda self: sum(i["owner"] == "you" for i in self._items), notify=changed
    )

    def _runs_reviews(self) -> bool:
        return self.autopilotEnabled and not self.autopilotPaused

    def _apply_owners(self) -> None:
        now = datetime.now(timezone.utc)
        runs = self._runs_reviews()
        for item in self._items:
            key = f"{item['repository']}#{item['pr_number']}"
            context = self._owner_context.get(key, {}) | self._facts.get(key, {})
            item["owner"], item["ownerLine"] = owner(
                item, self._live_reviewer, context, runs, self._text, now
            )
            item["reason"] = _reason(item, context, self._text)
            waits = item["owner"] == "you" and state.Phase(item["phase"]) in _YOU_PHASES
            item["stopped"] = waits and not runs
            review_groups.show(item, self._live_reviewer, context, self._text, now)
        self._sort()
        self._finished = review_groups.finished_rows(self._finished_facts, self._text)
        self.changed.emit()

    def _poll_live_reviewer(self) -> None:
        step = live_steps.current("reviewer")
        if step is None:
            self._live_timer.stop()
            self._live_reviewer = {}
        else:
            self._live_reviewer = {
                "repository": step.repository,
                "number": step.number,
                "kind": step.kind.removesuffix("_ci"),  # A CI fix is a fix here too.
                "model": ladder.short_name(step.model),
                "startedAt": step.started_at.isoformat(),
                "at": step.at.isoformat(),
                "fixesCi": step.kind == "fix_ci",
            }
            if not self._live_timer.isActive():
                self._live_timer.start()
        self._apply_owners()

    @Slot(str)
    def _show_autopilot_status(self, status: str) -> None:
        self._autopilot_status = status
        self._poll_live_reviewer()

    @_safe
    @Slot(bool, result=bool)
    def setAutopilotOn(self, enabled: bool) -> bool:
        self._autopilot_enabled = enabled
        self._paused = enabled and ladder.is_paused(self._store)
        return True

    @_safe
    @Slot(result=bool)
    def refresh(self) -> bool:
        if self._refresh_loading:
            self._refresh_again = True  # The read that runs may have missed what changed.
            return False
        if not self._refresh_async:
            return self._apply_items(self._build_items(self._store))
        self._refresh_loading = True
        self._refresh_thread = threading.Thread(
            target=self._refresh_worker,
            name="gitkeeper-reviews-refresh",
            daemon=True,
        )
        self._refresh_thread.start()
        return True

    def _refresh_worker(self) -> None:
        store = None
        try:
            store = RelayStore(self._store.path)
            data = self._build_items(store)
        except (sqlite3.Error, QueueError, OSError) as error:
            data = {"error": str(error)}
        finally:
            if store is not None:
                store.close()
        self._items_loaded.emit(data)

    def _build_items(self, store) -> dict:
        items = [
            {
                "repository": record.repository,
                "pr_number": record.number,
                "title": record.title
                or self._github.get_pr_details(record.repository, record.number).title,
                "phase": record.phase.value,
                "blocked_reason": record.blocked_reason or "",
                "review_rounds": record.review_rounds,
                "ci_attempts": record.ci_attempts,
                "allowed_actions": list(_ACTIONS.get(record.phase, ())),
                "head_sha": record.head_sha,
                "reviewed_sha": record.reviewed_sha,
                "worker_prompt": (
                    store.get_prompt(record.repository, record.number) or ""
                    if record.phase in (state.Phase.changes_requested, state.Phase.ci_failed)
                    else ""
                ),
                "last_model": ladder.short_name(store.last_model(record.repository, record.number)),
                "owner": "",
                "ownerLine": "",
                "problem": 0,
                "reason": "",
                "group": "",
                "seal": seal(record.repository),
                "id": f"{record.repository}#{record.number}",
            }
            for record in store.list_active()
        ]
        focus = store.focus_pr()
        focus_pr = "" if focus is None else f"{focus[0]}#{focus[1]}"
        focus_notice = ""
        if focus is not None and not any(
            f"{i['repository']}#{i['pr_number']}" == focus_pr for i in items
        ):
            store.clear_focus_pr()
            focus_notice = f"Focused PR {focus_pr} is no longer open; focus cleared."
            focus_pr = ""
        now = datetime.now(timezone.utc)
        midnight = review_groups.local_midnight(now)
        paused, resting_text = self._paused, self._resting
        if self._autopilot_enabled:
            paused = ladder.is_paused(store)
            resting = store.resting_models(now)
            resting_text = ", ".join(
                f"{model.split('/', 1)[-1]} until {until.astimezone():%H:%M}"
                for model, until in sorted(resting.items())
            )
        return {
            "items": items,
            "focus_pr": focus_pr,
            "focus_notice": focus_notice,
            "paused": paused,
            "resting": resting_text,
            "midnight": midnight,
            "finished": store.finished_since(midnight),
            "owner_context": _owner_context(
                items, store, now, self._ladders, self._required_checks, self._templates
            ),
        }

    def _apply_items(self, data: dict) -> bool:
        self._refresh_loading = False
        self._refresh_thread = None
        if self._refresh_again:
            self._refresh_again = False
            self.refresh()
        if "error" in data:
            self._error, self._error_pr = data["error"], ""
            self.changed.emit()
            return False
        self._items = data["items"]
        self._stored_focus = data["focus_pr"]
        self._apply_focus()
        self._focus_notice = data["focus_notice"]
        self._paused = data["paused"]
        self._resting = data["resting"]
        self._owner_context = data["owner_context"]
        finished, known = data["finished"], self._finished_facts
        self._finished_facts = {key: pr for key, pr in known.items() if key in finished}
        self._facts = {key: facts for key, facts in self._facts.items() if self._is_shown(facts)}
        self._poll_live_reviewer()
        self.refreshed.emit()
        rows = [dict(item) for item in self._items]
        self._load_facts(rows, finished, data["midnight"], self._finished_facts)
        listed = {f"{item['repository']}#{item['pr_number']}" for item in self._items}
        for key in self._merged - listed:
            self._busy.pop(key, None)
            self._merged.discard(key)
            self.busyChanged.emit()
        return True

    def _load_facts(self, *work) -> None:
        """Ask GitHub what the store doesn't know. The rows are on screen already."""
        if not self._refresh_async:
            self._facts_worker(*work)
        elif self._facts_thread is not None:
            self._facts_next = work
        else:
            self._facts_thread = threading.Thread(
                target=self._facts_worker, args=work, name="gitkeeper-reviews-facts", daemon=True
            )
            self._facts_thread.start()

    def _counting(self) -> list[dict]:
        """The pull requests whose checks are being counted."""
        ci = state.Phase.ci_pending.value
        return [
            dict(item)
            for item in self._items
            if item["phase"] == ci and self._required_checks.get(item["repository"])
        ]

    def _reload_facts(self) -> None:
        """The count of checks and midnight change without a new phase, so nothing says so."""
        if self._facts_thread is None:  # Else the timer starts again after the running read.
            known, now = self._finished_facts, datetime.now(timezone.utc)
            midnight = review_groups.local_midnight(now)
            self._load_facts(self._counting(), list(known), midnight, known)

    def _facts_worker(self, items, finished, midnight, known) -> None:
        try:
            for item in items:
                required = self._required_checks.get(item["repository"], ())
                facts = review_groups.pr_facts(item, self._github, required)
                pr = dict(key=f"{item['repository']}#{item['pr_number']}", head=item["head_sha"])
                self._facts_loaded.emit(pr | facts)
            facts = review_groups.finished_facts(finished, self._github, midnight, known)
            self._facts_loaded.emit({"finished": facts})
        finally:
            self._facts_loaded.emit({})

    def _apply_facts(self, facts: dict) -> None:
        if not facts:
            self._facts_thread, work, self._facts_next = None, self._facts_next, None
            if work is not None:
                self._load_facts(*work)
            elif self._counting() or self._finished_facts:
                self._facts_timer.start()
            return
        if "finished" in facts:
            self._finished_facts = facts["finished"]
        elif self._is_shown(facts):  # What GitHub couldn't say this time stays as it was.
            self._facts[facts["key"]] = self._facts.get(facts["key"], {}) | facts
        self._apply_owners()

    def _is_shown(self, facts) -> bool:
        return any(
            f"{item['repository']}#{item['pr_number']}" == facts["key"]
            and item["head_sha"] == facts["head"]
            for item in self._items
        )

    @Slot(str, int)
    def focusOn(self, repository: str, number: int) -> None:
        """Show one pull request first. Only here: the stored focus also steers the autopilot."""
        self._opened_pr = f"{repository}#{number}"
        self._apply_focus()
        self.changed.emit()
        self.prOpened.emit()

    @Slot(str, int)
    def rowOpened(self, repository: str, number: int) -> None:
        """An error about another pull request has nothing to say here."""
        if self._error_pr and self._error_pr != f"{repository}#{number}":
            self._error = self._error_pr = ""
            self.changed.emit()

    @Slot(str, int)
    def mergeOpened(self, repository: str, number: int) -> None:
        key = f"{repository}#{number}"
        item = next((dict(i) for i in self._items if i["id"] == key), None)
        if item is not None:
            for name in ("merge_checks", "github_unavailable"):
                self._facts.get(key, {}).pop(name, None)
            self._apply_owners()
            midnight = review_groups.local_midnight(datetime.now(timezone.utc))
            work = ([item], list(self._finished_facts), midnight, self._finished_facts)
            if self._facts_thread is not None and self._facts_next is not None:
                older = self._facts_next
                items = [i for i in older[0] if i["id"] != key]
                work = ([*items, item], *older[1:])
            self._load_facts(*work)

    def _apply_focus(self) -> None:
        """The pull request opened from Home is on top until it closes, then the stored one."""
        listed = {f"{item['repository']}#{item['pr_number']}" for item in self._items}
        if self._opened_pr not in listed:
            self._opened_pr = ""
        self._focus_pr = self._opened_pr or self._stored_focus
        self._sort()

    def _sort(self) -> None:
        """What needs the owner comes first; in each group, the pull request in focus."""
        self._items.sort(key=lambda i: (i["group"] != "needsYou", i["id"] != self._focus_pr))

    def _call_action(self, actions, method, args):
        try:
            result = getattr(actions, method)(*args)
            if method == "submit_verdict":
                self._verdict_recorded(actions.store)
            return result, ""
        except (QueueError, VerdictError, ValueError, KeyError, sqlite3.Error) as error:
            return None, _error_text(error)

    def _busy_worker(self, key, *args):
        try:
            self._action_worker(*args)
        finally:
            if key not in self._merged:
                self._busy.pop(key, None)
                self.busyChanged.emit()

    def _action_worker(self, action, repository, pr_number, method, args):
        store = None
        try:
            store = RelayStore(self._store.path)
            actions = RelayActions(
                self._github,
                store,
                self._templates,
                self._required_checks,
                review_status=self._review_status,
            )
            result, error = self._call_action(actions, method, args)
        except (sqlite3.Error, OSError) as failure:
            result, error = None, str(failure)
        finally:
            if store is not None:
                store.close()
        self._finish_action(action, repository, pr_number, result, error)

    def _run_action(self, action, repository, pr_number, method, args, default):
        if not self._actions_async:
            result, error = self._call_action(self._actions, method, args)
            self._finish_action(action, repository, pr_number, result, error)
            return default if error else result
        key = f"{repository}#{pr_number}"
        if key in self._busy:
            return default
        self._busy[key] = action
        self.busyChanged.emit()
        self._action_thread = threading.Thread(
            target=self._busy_worker,
            args=(key, action, repository, pr_number, method, args),
            name=f"gitkeeper-review-{action}",
            daemon=True,
        )
        self._action_thread.start()
        return default

    def _finish_action(self, action, repository, pr_number, result, error):
        self._action_thread = None
        self._error = error
        self._error_pr = f"{repository}#{pr_number}" if error else ""
        if action == "merge" and not error:
            # The card stays disabled until a refresh takes it off the list.
            self._merged.add(f"{repository}#{pr_number}")
            if isinstance(result, str) and result:
                self.autopilot_status_posted.emit(result)
        self.changed.emit()
        text = result if isinstance(result, str) else "1" if result else ""
        self.actionCompleted.emit(action, repository, pr_number, text)

    @Slot(str, int, result=str)
    def review_packet(self, repository: str, pr_number: int) -> str:
        return self._run_action(
            "review_packet", repository, pr_number, "review_packet", (repository, pr_number), ""
        )

    @Slot(str, int, str, result=str)
    def submit_verdict(self, repository: str, pr_number: int, text: str) -> str:
        # The verdict is for the head shown when the packet was copied; a newer head is refused.
        shown = next(
            (
                item["head_sha"]
                for item in self._items
                if item["repository"] == repository and item["pr_number"] == pr_number
            ),
            None,
        )
        return self._run_action(
            "submit_verdict",
            repository,
            pr_number,
            "submit_verdict",
            (repository, pr_number, text, shown),
            "",
        )

    @Slot(str, int, result=str)
    def ci_fix_prompt(self, repository: str, pr_number: int) -> str:
        return self._run_action(
            "ci_fix_prompt", repository, pr_number, "ci_fix_prompt", (repository, pr_number), ""
        )

    @Slot(str, int, result=bool)
    def merge(self, repository: str, pr_number: int) -> bool:
        result = self._run_action(
            "merge", repository, pr_number, "merge", (repository, pr_number), False
        )
        return bool(result)

    @Slot(str, int, result=bool)
    def reset(self, repository: str, pr_number: int) -> bool:
        return self._run_action(
            "reset", repository, pr_number, "reset", (repository, pr_number), False
        )

    @Slot(str, int, result=bool)
    def re_review(self, repository: str, pr_number: int) -> bool:
        return self._run_action(
            "re_review", repository, pr_number, "re_review", (repository, pr_number), False
        )
