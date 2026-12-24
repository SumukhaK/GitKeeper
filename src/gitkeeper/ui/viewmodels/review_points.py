"""Short texts that Home and Reviews both show."""

import re
from datetime import datetime

_WORDS = re.compile(r"[-_]|(?<=[a-z0-9])(?=[A-Z])")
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


def timer_text(now: datetime, started: datetime) -> str:
    seconds = max(0, int((now - started).total_seconds()))
    return f"{seconds // 60}:{seconds % 60:02d}"


def seal(repository: str) -> str:
    name = repository.rsplit("/", 1)[-1]
    words = [word for word in _WORDS.split(name) if word]
    return ("".join(word[0] for word in words[:2]) if len(words) > 1 else name[:2]).upper()
