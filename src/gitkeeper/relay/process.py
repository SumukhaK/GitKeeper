"""Subprocess launches that stay invisible in the windowed app."""

from __future__ import annotations

import subprocess
from typing import Any

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run(argv: list[str] | str, **kwargs: Any) -> subprocess.CompletedProcess[str]:
    kwargs.setdefault("creationflags", NO_WINDOW)
    return subprocess.run(argv, **kwargs)
