"""Compose and run the local GitKeeper review relay."""

from __future__ import annotations

import base64
import re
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
_SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_MAX_PROMPT_BYTES = 1_000_000


def bundled_templates() -> dict[str, str]:
    folder = Path(__file__).parent / "relay" / "default_prompts"
    return {name: (folder / f"{name}.md").read_text(encoding="utf-8") for name in _PROMPTS}


def _prompt_sha(github: Any, repository: str) -> str:
    metadata, _ = github._get(f"{github._api_url}/repos/{repository}")
    if not isinstance(metadata, Mapping):
        raise ValueError("invalid repository metadata")
    branch = metadata.get("default_branch")
    if not isinstance(branch, str) or not branch.strip():
        raise ValueError("missing default branch")
    ref, _ = github._get(
        f"{github._api_url}/repos/{repository}/git/ref/heads/{quote(branch, safe='/')}"
    )
    if not isinstance(ref, Mapping) or not isinstance(ref.get("object"), Mapping):
        raise ValueError("invalid default-branch ref")
    commit = ref["object"]
    sha = commit.get("sha")
    if commit.get("type") != "commit" or not isinstance(sha, str) or not _SHA.fullmatch(sha):
        raise ValueError("invalid default-branch commit")
    return sha


def _remote_prompt(github: Any, repository: str, sha: str, name: str) -> str:
    payload, _ = github._get(
        f"{github._api_url}/repos/{repository}/contents/prompts/{name}.md?ref={sha}",
        not_found_is_missing=True,
    )
    if not isinstance(payload, Mapping) or payload.get("type") != "file":
        raise ValueError("missing prompt file")
    if payload.get("encoding") != "base64" or not isinstance(payload.get("content"), str):
        raise ValueError("invalid prompt encoding")
    raw = base64.b64decode("".join(payload["content"].split()), validate=True)
    if len(raw) > _MAX_PROMPT_BYTES:
        raise ValueError("prompt is too large")
    text = raw.decode("utf-8")
    if not text.strip():
        raise ValueError("empty prompt")
    return text


def load_templates(
    github: Any,
    repositories: Sequence[str],
    *,
    fallback: Mapping[str, str] | None = None,
) -> dict[str, str]:
    if len(repositories) != 1:
        raise ConfigError("R15 supports one repository per local profile.")
    defaults = bundled_templates() if fallback is None else dict(fallback)
    if any(
        not isinstance(defaults.get(name), str) or not defaults[name].strip() for name in _PROMPTS
    ):
        raise ConfigError("Every bundled prompt must be non-empty.")
    try:
        sha = _prompt_sha(github, repositories[0])
    except (QueueError, ValueError, TypeError, KeyError):
        return defaults
    templates = dict(defaults)
    for name in _PROMPTS:
        with suppress(QueueError, ValueError, TypeError, KeyError):
            templates[name] = _remote_prompt(github, repositories[0], sha, name)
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
    _closed: bool = field(default=False, repr=False)

    def start(self) -> None:
        if self._closed or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="gitkeeper-relay", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        # Each poller connection is created and closed by the thread that uses it.
        worker_store = RelayStore(self._database)
        poller = RelayPoller(
            self.github,
            worker_store,
            self._config,
            self._clock,
            lambda result: QMetaObject.invokeMethod(
                self.reviews, "refresh", Qt.ConnectionType.QueuedConnection
            ),
        )
        try:
            self.poller = poller
            poller.run_until(self._stop)
        finally:
            worker_store.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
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
    templates: Mapping[str, str] | None = None,
) -> Composition:
    if len(config.repositories) != 1:
        raise ConfigError("R15 supports one repository per local profile.")
    clock = clock or SimpleNamespace(
        monotonic=time.monotonic, wait=lambda stop, seconds: stop.wait(seconds)
    )
    github = github or GitHubRestClient("https://api.github.com", gh_token_provider())
    templates = (
        load_templates(github, config.repositories) if templates is None else dict(templates)
    )
    owns_store = store is None
    store = store or RelayStore(store_path())
    # RelayStore has no public path accessor; reuse its connection only for this path.
    database = Path(store._db.execute("PRAGMA database_list").fetchone()[2])
    reviews = ReviewsViewModel(github, store, templates, config.required_checks)

    def changed(result: Any) -> None:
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
