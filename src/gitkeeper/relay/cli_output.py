"""Reads what a coding-tool CLI printed: its JSON lines, and the words of a used-up limit."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from typing import Any

_STATUS_BEFORE = r"(?<![\w.:/#-])(?<!line )"
_STATUS_AFTER = r"(?![\w./-])"


def json_lines(text: str) -> Iterable[dict[str, Any]]:
    for line in text.split("\n"):  # splitlines() also cuts at U+2028, which JSON may hold.
        try:
            value = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(value, dict):
            yield value


def matches_limit(pattern: str, text: str, status_codes: set[int]) -> bool:
    """A status pattern matches a structured code or a standalone number; words match whole."""
    if pattern.isdigit():
        if int(pattern) in status_codes:
            return True
        regex = _STATUS_BEFORE + re.escape(pattern) + _STATUS_AFTER
    else:
        regex = r"(?<!\w)" + re.escape(pattern) + r"(?!\w)"
    return re.search(regex, text, re.IGNORECASE) is not None
