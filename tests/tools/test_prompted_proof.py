"""The proof lines that a builder is asked for are the ones that the PR rules accept (#1222)."""

import re

import pytest

from gitkeeper.relay.prompts import autopilot_push_addendum, builder_addendum
from tests.tools.test_pr_guard_proof import ENGINES, LOOK, OUTPUT, RUN, SCREEN, found

PROMPTS = [builder_addendum("feature/x", "develop"), autopilot_push_addendum("feature/x")]


@pytest.mark.parametrize("prompt", PROMPTS, ids=["build", "fix"])
@pytest.mark.parametrize(
    ("label", "path", "problem"),
    [
        ("Compared with:", SCREEN, LOOK),
        ("Compared with: nothing", SCREEN, LOOK),
        ("No screen change:", SCREEN, LOOK),
        ("Real run:", ENGINES[0], RUN),
        ("No real run:", ENGINES[0], RUN),
    ],
)
def test_the_line_a_prompt_asks_for_passes_the_pr_rules(prompt, label, path, problem):
    line = re.search(rf"`({label}[^`]*)`", prompt)
    assert line, f"The prompt doesn't ask for `{label}`."
    filled = re.sub(r"<[^>]*>", "something", line[1])

    assert any(problem in text for text in found(path, OUTPUT))
    assert found(path, f"{filled}\n{OUTPUT}") == []
