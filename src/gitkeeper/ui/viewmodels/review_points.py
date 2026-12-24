"""Texts that Home and Reviews both show: how many points a fix answers, and how long ago."""

import re
from datetime import datetime

_ASK = re.compile(r"^Ask \d+", re.MULTILINE)


def review_points(worker_prompt: str) -> int:
    """The last review, and each earlier ask it left open."""
    return 1 + len(_ASK.findall(worker_prompt.partition("Earlier asks that are still open:")[2]))


def points_text(translate, points: int) -> str:
    return translate("reviewer.point" if points == 1 else "reviewer.points").format(n=points)


def ago_text(translate, now: datetime, at: datetime) -> str:
    ago = max(0, int((now - at).total_seconds()))
    key = "builder.secondsAgo" if ago < 60 else "builder.minutesAgo"
    return translate(key).format(n=ago if ago < 60 else ago // 60)
