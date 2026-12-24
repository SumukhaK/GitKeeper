"""Decide what is worth a Windows notification; the tray icon shows it."""

from collections.abc import Callable, Iterator

from PySide6.QtCore import QObject, Signal

from gitkeeper.relay.ladder import short_name
from gitkeeper.relay.state import Phase
from gitkeeper.ui.viewmodels.home_snapshot import HomeSnapshot
from gitkeeper.ui.viewmodels.reviews import blocked_context, blocked_line


class Notifier(QObject):
    """Compares each read of the store with what the owner has been told."""

    wanted = Signal(str)

    def __init__(self, text: Callable[[str], str]) -> None:
        super().__init__()
        self._text = text
        self._told: set[tuple] | None = None
        self._failure: tuple[str, int, str] | None = None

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
        if data.notify_windows and not first:
            for text in news:
                self.wanted.emit(text)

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
