"""The PR rules must refuse a build whose worker sent no proof (#1011)."""

import importlib.util
import sys
from pathlib import Path

import pytest

from gitkeeper.relay.builder import _pr_body
from gitkeeper.relay.tasks import NextTask

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("pr_guard", ROOT / "tools" / "pr_guard.py")
pr_guard = importlib.util.module_from_spec(_spec)
sys.modules["pr_guard"] = pr_guard
_spec.loader.exec_module(pr_guard)

PROOF = "## What changed\nAdds it.\n\n## Verification\n`pytest -q`: 3 passed"


@pytest.mark.parametrize(
    ("reply", "refused"),
    [("All good.", True), ("## Verification\n<!-- proof -->", True), (PROOF, False)],
    ids=["no-section", "only-a-comment", "proof"],
)
def test_the_pr_rules_refuse_a_build_without_proof(reply, refused):
    task = NextTask(
        "SumukhaK/GitKeeper", 308, "Start builder", "", "", "ready", (), "feature/x", "TASK", True
    )

    body = _pr_body(task, "opencode-go/deepseek-v4.1-flash", "head", reply)

    assert bool(pr_guard.check_verification(body)) is refused
