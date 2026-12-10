"""The PR rules check must judge a PR with the base branch's guard, never the PR's own."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
GUARDRAILS = WORKFLOWS / "guardrails.yml"


def pr_rules_job():
    source = GUARDRAILS.read_text(encoding="utf-8")
    match = re.search(r"^  pr-rules:\n(.*?)(?=^  \S|\Z)", source, re.MULTILINE | re.DOTALL)
    assert match, "guardrails.yml has no pr-rules job"
    return match.group(1)


def run_lines(job):
    blocks = re.findall(r"run: \|\n((?:\s{10,}.*\n?)+)|run: (.+)$", job, re.MULTILINE)
    return [block or line for block, line in blocks]


def test_the_job_keeps_the_name_the_rulesets_require():
    assert re.search(r"^    name: PR rules$", pr_rules_job(), re.MULTILINE)


def test_the_guard_and_its_config_come_from_the_base_branch():
    job = pr_rules_job()
    for path in ("tools/pr_guard.py", "tools/ui_thread_guard.py", "guardrails.toml"):
        assert path in job
    assert 'git show "origin/$BASE_REF:$file"' in job
    assert '--config "$GUARD/guardrails.toml"' in job


def test_the_pr_copy_of_the_guard_is_never_run():
    for script in run_lines(pr_rules_job()):
        assert "python tools/" not in script
        assert "python -I \"$GUARD/" in script or "git show" in script


def test_pr_controlled_values_never_reach_a_shell_line():
    for script in run_lines(pr_rules_job()):
        assert "${{" not in script


def test_the_checkout_keeps_no_token_on_disk():
    assert "persist-credentials: false" in pr_rules_job()


def test_no_workflow_uses_pull_request_target():
    # Blocked by default in public repositories since 2026-12-02, and it would
    # run the default branch's copy (main), not the PR's base branch.
    for path in WORKFLOWS.glob("*.yml"):
        assert "pull_request_target" not in path.read_text(encoding="utf-8"), path.name


def test_codeowners_covers_every_guardrail_file():
    owners = (ROOT / ".github" / "CODEOWNERS").read_text(encoding="utf-8")
    for pattern in ("/.github/", "/tools/", "/guardrails.toml", "/AGENTS.md", "/pyproject.toml"):
        assert re.search(rf"^{re.escape(pattern)}\s+@SumukhaK$", owners, re.MULTILINE), pattern
