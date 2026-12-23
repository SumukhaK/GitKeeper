"""How many points a fix has to answer, in one place for Home and Reviews."""

import re

_ASK = re.compile(r"^Ask \d+", re.MULTILINE)


def review_points(worker_prompt: str) -> int:
    """The last review, and each earlier ask it left open."""
    return 1 + len(_ASK.findall(worker_prompt.partition("Earlier asks that are still open:")[2]))


def points_text(translate, points: int) -> str:
    return translate("reviewer.point" if points == 1 else "reviewer.points").format(n=points)
