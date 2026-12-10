"""The PR rules check must judge a PR with the base branch's guard, never the PR's own."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "pr-guard.yml"


def text():
    return WORKFLOW.read_text(encoding="utf-8")


def run_blocks(source):
    return re.findall(r"^\s*run: \|\n((?:\s{10,}.*\n?)+)|^\s*run: (.+)$", source, re.MULTILINE)


def test_the_guard_runs_from_the_base_branch():
    source = text()
    assert re.search(r"^on:\n  pull_request_target:", source, re.MULTILINE)
    assert re.search(r"^\s+pull_request:", source, re.MULTILINE) is None


def test_the_job_keeps_the_name_the_rulesets_require():
    assert re.search(r"^\s+name: PR rules$", text(), re.MULTILINE)


def test_the_token_is_read_only_and_not_kept_on_disk():
    source = text()
    assert re.search(r"^permissions:\n  contents: read\n", source, re.MULTILINE)
    assert "write" not in source
    assert "persist-credentials: false" in source
    assert "secrets." not in source


def test_the_checkout_is_the_base_branch_not_the_pr_head():
    source = text()
    assert "ref:" not in source
    assert "head.sha" not in source
    assert "head.ref }}" not in source.split("env:")[0]


def test_pr_controlled_values_never_reach_a_shell_line():
    for block, line in run_blocks(text()):
        assert "${{" not in (block or line)


def test_no_pr_code_is_installed_or_executed():
    for block, line in run_blocks(text()):
        script = block or line
        assert "pip install" not in script
        assert "pr-head/tools" not in script
        assert "python pr-head" not in script


def test_codeowners_covers_every_guardrail_file():
    owners = (ROOT / ".github" / "CODEOWNERS").read_text(encoding="utf-8")
    for pattern in ("/.github/", "/tools/", "/guardrails.toml", "/AGENTS.md", "/pyproject.toml"):
        assert re.search(rf"^{re.escape(pattern)}\s+@SumukhaK$", owners, re.MULTILINE), pattern


def test_no_workflow_runs_the_guard_from_the_pr_head():
    for path in WORKFLOW.parent.glob("*.yml"):
        if path != WORKFLOW:
            source = path.read_text(encoding="utf-8")
            assert "pr_guard.py" not in source, path.name
            assert "name: PR rules" not in source, path.name
