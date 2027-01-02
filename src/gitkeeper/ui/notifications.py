"""Decide what is worth a Windows notification; the tray icon shows it."""

from collections.abc import Callable, Iterator

from PySide6.QtCore import Property, QObject, Signal

from gitkeeper.relay.ladder import name_in
from gitkeeper.relay.state import Phase
from gitkeeper.ui.viewmodels.home_snapshot import HomeSnapshot
from gitkeeper.ui.viewmodels.reviews import blocked_context, blocked_line
from gitkeeper.ui.viewmodels.role_cards import back_at

_HOME, _REVIEWS = 0, 1  # Their places in the window's pages.


class Notifier(QObject):
    """Compares each read of the store with what the owner has been told."""

    # The text and the pull request it is about; no repository and 0 when it is about Home.
    wanted = Signal(str, str, int)
    opened = Signal(str, int)
    seen_page_changed = Signal()

    def __init__(self, text: Callable[[str], str]) -> None:
        super().__init__()
        self._text = text
        self._told: set[tuple] | None = None
        self._failure: tuple[str, int, str] | None = None
        self._at_limit: dict[str, str] = {}
        self._seen_page = -1

    def _set_seen_page(self, page: int) -> None:
        self._seen_page = page
        self.seen_page_changed.emit()

    # The page in front of the owner; -1 while the window is hidden or behind others.
    seenPage = Property(int, lambda self: self._seen_page, _set_seen_page, notify=seen_page_changed)

    def look(self, data: HomeSnapshot | None) -> None:
        """Tell what is new. The first look tells nothing: it was all true before the start."""
        if data is None:
            return
        first, told = self._told is None, self._told or set()
        news = [(text, *key[:2]) for key, text in self._pull_requests(data) if key not in told]
        if data.failure is not None and data.failure != self._failure:
            _, number, reason = data.failure
            news.append((self._lines("builder.stopped", number, reason.partition("\n")[0]), "", 0))
        self._told = told | {key for key, _ in self._pull_requests(data)}
        self._failure = data.failure  # None once the next build starts.
        limits = self._limits(data)
        reached = [
            (f"{self._text(key)}\n{line}", "", 0)
            for key, line in limits.items()
            if key not in self._at_limit
        ]
        self._at_limit = limits
        if first:
            return
        told_now = (news if data.notify_windows else []) + (reached if data.notify_limits else [])
        for text, repository, number in told_now:
            if self._seen_page != (_REVIEWS if number else _HOME):
                self.wanted.emit(text, repository, number)

    def _limits(self, data: HomeSnapshot) -> dict[str, str]:
        """When GitKeeper carries on, for each list whose models all rest."""
        lists = {"notify.reviewLimit": data.review, "notify.buildLimit": data.worker}
        until = self._text("notify.limitUntil")
        times = ((key, back_at(models, data.resting)) for key, models in lists.items())
        return {key: until.replace("{time}", time) for key, time in times if time}

    def _pull_requests(self, data: HomeSnapshot) -> Iterator[tuple[tuple, str]]:
        for record in data.active:
            key = (record.repository, record.number, record.head_sha, record.blocked_reason)
            if record.phase is Phase.ready_to_merge:
                model = data.approved_by.get((record.repository, record.number), "")
                line = self._text("notify.approved")
                if model in data.review:  # Else the last model fixed it and a person approved.
                    name = name_in(model, data.review)
                    line = self._text("notify.approvedBy").replace("{model}", name)
                yield (*key, record.phase), self._lines("reviewer.ready", record.number, line)
            elif record.phase is Phase.blocked:
                line = blocked_line(blocked_context(record.blocked_reason or ""), self._text)
                yield (*key, record.phase), self._lines("reviewer.blocked", record.number, line)

    def _lines(self, key: str, number: int, line: str) -> str:
        return "\n".join(filter(None, (self._text(key).replace("{n}", str(number)), line)))
