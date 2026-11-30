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
from gitkeeper.queue.github import GitHubRestClient, _ref_commit_sha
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


def load_templates(github: Any, repositories: Sequence[str]) -> dict[str, str]:
    if len(repositories) != 1:
        raise ConfigError("R15 supports one repository per local profile.")
    templates = bundled_templates()
    if set(templates) != set(_PROMPTS) or any(not templates[name].strip() for name in _PROMPTS):
        raise ConfigError("Every bundled prompt must be non-empty.")
    repository = repositories[0]
    try:
        metadata, _ = github._get(f"{github._api_url}/repos/{repository}")
        branch = metadata.get("default_branch") if isinstance(metadata, Mapping) else None
        if not isinstance(branch, str) or not branch.strip():
            raise ValueError("missing default branch")
        ref, _ = github._get(
            f"{github._api_url}/repos/{repository}/git/ref/heads/{quote(branch, safe='/')}"
        )
        sha = _ref_commit_sha(ref)
    except (QueueError, ValueError, TypeError, KeyError):
        return templates
    for name in _PROMPTS:
        with suppress(QueueError, ValueError, TypeError, KeyError):
            payload, _ = github._get(
                f"{github._api_url}/repos/{repository}/contents/prompts/{name}.md?ref={sha}",
                not_found_is_missing=True,
            )
            if (
                not isinstance(payload, Mapping)
                or (payload.get("type"), payload.get("encoding")) != ("file", "base64")
                or not isinstance(payload.get("content"), str)
            ):
                raise ValueError("invalid prompt file or encoding")
            raw = base64.b64decode("".join(payload["content"].split()), validate=True)
            text = raw.decode("utf-8")
            if len(raw) <= _MAX_PROMPT_BYTES and text.strip():
                templates[name] = text
    return templates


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
) -> Composition:
    if len(config.repositories) != 1:
        raise ConfigError("R15 supports one repository per local profile.")
    clock = clock or SimpleNamespace(monotonic=time.monotonic, wait=threading.Event.wait)
    github = github or GitHubRestClient("https://api.github.com", gh_token_provider())
    templates = load_templates(github, config.repositories)
    owns_store = store is None
    store = store or RelayStore(store_path())
    # RelayStore has no public path accessor; reuse its connection only for this path.
    database = Path(store._db.execute("PRAGMA database_list").fetchone()[2])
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
        composition = compose(load_config())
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
