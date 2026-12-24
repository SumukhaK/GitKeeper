"""Decide what is worth a Windows notification; the tray icon shows it."""

from collections.abc import Callable, Iterator

from PySide6.QtCore import QObject, Signal

from gitkeeper.relay.ladder import short_name
from gitkeeper.relay.state import Phase
from gitkeeper.ui.viewmodels.home_snapshot import HomeSnapshot
from gitkeeper.ui.viewmodels.reviews import blocked_context, blocked_line
from gitkeeper.ui.viewmodels.role_cards import back_at


class Notifier(QObject):
    """Compares each read of the store with what the owner has been told."""

    wanted = Signal(str)

    def __init__(self, text: Callable[[str], str]) -> None:
        super().__init__()
        self._text = text
        self._told: set[tuple] | None = None
        self._failure: tuple[str, int, str] | None = None
        self._at_limit: dict[str, str] = {}

    def look(self, data: HomeSnapshot | None) -> None:
        """Tell what is new. The first look tells nothing: it was all true before the start."""
        if data is None:
            return
        first, told = self._told is None, self._told or set()
        news = [text for key, text in self._pull_requests(data) if key not in told]
        if data.failure is not None and data.failure != self._failure:
            _, number, reason = data.failure
            news.append(self._lines("builder.stopped", number, reason.partition("\n")[0]))
        self._told = told | {key for key, _ in self._pull_requests(data)}
        self._failure = data.failure  # None once the next build starts.
        limits = self._limits(data)
        reached = [f"{self._text(k)}\n{limits[k]}" for k in limits if k not in self._at_limit]
        self._at_limit = limits
        if first:
            return
        for wanted, texts in ((data.notify_windows, news), (data.notify_limits, reached)):
            for text in texts if wanted else ():
                self.wanted.emit(text)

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
                    line = self._text("notify.approvedBy").replace("{model}", short_name(model))
                yield (*key, record.phase), self._lines("reviewer.ready", record.number, line)
            elif record.phase is Phase.blocked:
                line = blocked_line(blocked_context(record.blocked_reason or ""), self._text)
                yield (*key, record.phase), self._lines("reviewer.blocked", record.number, line)

    def _lines(self, key: str, number: int, line: str) -> str:
        return "\n".join(filter(None, (self._text(key).replace("{n}", str(number)), line)))
