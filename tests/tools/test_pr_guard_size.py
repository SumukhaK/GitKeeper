import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("pr_guard", ROOT / "tools" / "pr_guard.py")
pr_guard = importlib.util.module_from_spec(_spec)
sys.modules["pr_guard"] = pr_guard
_spec.loader.exec_module(pr_guard)

CONFIG = pr_guard.load_config(ROOT / "guardrails.toml")


def test_removed_files_do_not_count_toward_lines_or_files():
    changes = [pr_guard.Change(f"src/old_{i}.py", 0, 500) for i in range(20)]
    changes.append(pr_guard.Change("src/kept.py", 10, 5))
    removed = frozenset(c.path for c in changes[:20])
    assert pr_guard.check_size(changes, CONFIG, removed) == []


def test_deletions_inside_kept_files_still_count():
    changes = [pr_guard.Change("src/kept.py", 10, 450)]
    problems = pr_guard.check_size(changes, CONFIG, frozenset())
    assert problems and "460 changed lines" in problems[0]


def test_develop_is_a_valid_head_branch():
    assert pr_guard.check_branch("develop", CONFIG) == []


def test_develop_integration_prs_skip_the_size_limit():
    changes = [pr_guard.Change(f"src/file_{i}.py", 300, 0) for i in range(20)]
    assert pr_guard.check_size(changes, CONFIG, branch="develop") == []


def test_develop_integration_prs_skip_the_protected_file_rule():
    assert pr_guard.check_protected(["pyproject.toml"], "develop", CONFIG) == []


def test_feature_branches_still_hit_the_protected_file_rule():
    assert pr_guard.check_protected(["pyproject.toml"], "feature/x", CONFIG)


def test_feature_branches_still_hit_the_size_limit():
    changes = [pr_guard.Change("src/big.py", 500, 0)]
    problems = pr_guard.check_size(changes, CONFIG, branch="feature/big")
    assert problems and "500 changed lines" in problems[0]
