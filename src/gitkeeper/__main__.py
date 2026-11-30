"""Compose and run the local GitKeeper review relay."""

from __future__ import annotations

import base64
import sys
import threading
import time
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote

from PySide6.QtCore import QMetaObject, Qt

from gitkeeper.queue.errors import QueueError
from gitkeeper.queue.github import GitHubRestClient
from gitkeeper.relay.config import Config, ConfigError, load_config, store_path
from gitkeeper.relay.poller import RelayPoller
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.token import gh_token_provider
from gitkeeper.ui import app as ui_app
from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel

_PROMPTS = ("review", "changes", "task")
_MAX_PROMPT_BYTES = 1_000_000


def bundled_templates() -> dict[str, str]:
    folder = Path(__file__).parent / "relay" / "default_prompts"
    return {name: (folder / f"{name}.md").read_text(encoding="utf-8") for name in _PROMPTS}


def load_templates(github: Any, repositories: Sequence[str]) -> dict[str, dict[str, str]]:
    if not repositories:
        raise ConfigError("At least one repository is required.")
    bundled = bundled_templates()
    if set(bundled) != set(_PROMPTS) or any(not bundled[name].strip() for name in _PROMPTS):
        raise ConfigError("Every bundled prompt must be non-empty.")
    result: dict[str, dict[str, str]] = {}
    for repository in repositories:
        templates = dict(bundled)
        try:
            remote = github.get_prompt_templates(repository)
        except (QueueError, ValueError, TypeError, KeyError):
            remote = {}
        if isinstance(remote, Mapping):
            for name in _PROMPTS:
                text = remote.get(name)
                if isinstance(text, str) and text.strip():
                    templates[name] = text
        result[repository] = templates
    return result


@dataclass
class Composition:
    github: Any
    store: RelayStore
    poller: RelayPoller
    reviews: ReviewsViewModel
    _config: Config = field(repr=False)
    _database: Path = field(repr=False)
    _clock: Any = field(default=None, repr=False)
    _stop: threading.Event = field(default_factory=threading.Event, repr=False)
    _thread: threading.Thread | None = field(default=None, repr=False)

    def refresh(self, *_: object) -> None:
        QMetaObject.invokeMethod(self.reviews, "refresh", Qt.ConnectionType.QueuedConnection)

    def start(self) -> None:
        if self._stop.is_set() or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="gitkeeper-relay", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        # Each poller connection is created and closed by the thread that uses it.
        worker_store = RelayStore(self._database)
        try:
            self.poller = RelayPoller(
                self.github, worker_store, self._config, self._clock, self.refresh
            )
            self.poller.run_until(self._stop)
        finally:
            worker_store.close()

    def close(self) -> None:
        if self._stop.is_set():
            return
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
        self.store.close()


def compose(
    config: Config,
    *,
    github: Any = None,
    store: RelayStore | None = None,
    clock: Any = None,
    database: Path | None = None,
) -> Composition:
    clock = clock or SimpleNamespace(monotonic=time.monotonic, wait=threading.Event.wait)
    github = github or GitHubRestClient("https://api.github.com", gh_token_provider())
    templates = load_templates(github, config.repositories)
    owns_store = store is None
    if store is None:
        store = RelayStore(database or store_path())
    if database is None:
        database = getattr(store, "path", None) or store_path()
    database = Path(database)
    reviews = ReviewsViewModel(github, store, templates, config.required_checks)

    def changed(_: Any) -> None:
        QMetaObject.invokeMethod(reviews, "refresh", Qt.ConnectionType.QueuedConnection)

    poller = RelayPoller(github, store, config, clock, changed)
    try:
        poller.poll_once()
        reviews.refresh()
    except Exception:
        if owns_store:
            store.close()
        raise
    return Composition(github, store, poller, reviews, config, database, clock)


def main(argv: Sequence[str] | None = None) -> int:
    try:
        composition = compose(load_config(), database=store_path())
    except (ConfigError, QueueError, OSError, ValueError) as error:
        print(f"GitKeeper could not start: {error}", file=sys.stderr)
        return 2
    try:
        composition.start()
        return ui_app.main(None, argv=argv, reviews_view_model=composition.reviews)
    finally:
        composition.close()


if __name__ == "__main__":
    raise SystemExit(main())
