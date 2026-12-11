"""Subprocess launches: no console window, and text read as UTF-8."""

from __future__ import annotations

import subprocess
from typing import Any

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# git, gh and opencode write UTF-8; without this Windows decodes with its own code page,
# and one curly quote in a model's reply loses the whole reply.
UTF8 = {"encoding": "utf-8", "errors": "replace"}


def run(argv: list[str] | str, **kwargs: Any) -> subprocess.CompletedProcess[str]:
    kwargs.setdefault("creationflags", NO_WINDOW)
    if kwargs.get("text"):
        kwargs = {**UTF8, **kwargs}
    return subprocess.run(argv, **kwargs)
