import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "ui_thread_guard", ROOT / "tools" / "ui_thread_guard.py"
)
ui_thread_guard = importlib.util.module_from_spec(_spec)
sys.modules["ui_thread_guard"] = ui_thread_guard
_spec.loader.exec_module(ui_thread_guard)


def problems(source):
    return ui_thread_guard.scan_source("view_model.py", source)


def test_a_slot_that_runs_subprocess_is_reported():
    found = problems(
        """
class ViewModel:
    @Slot()
    def refresh(self):
        subprocess.run(["gh", "auth", "status"])
"""
    )
    assert [p.target for p in found] == ["subprocess.run"]
    assert found[0].method == "refresh"


def test_a_slot_that_reaches_github_through_a_helper_is_reported():
    found = problems(
        """
class ViewModel:
    @Slot()
    def refresh(self):
        self._load()

    def _load(self):
        return self._github.get_pr_details("owner/repo", 1)
"""
    )
    assert [p.method for p in found] == ["_load"]
    assert [p.target for p in found] == ["self._github"]


def test_a_worker_target_and_its_callees_are_allowed():
    found = problems(
        """
class ViewModel:
    @Slot()
    def refresh(self):
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        self._load()

    def _load(self):
        return self._github.get_pr_details("owner/repo", 1)
"""
    )
    assert found == []


def test_a_lambda_target_is_allowed():
    found = problems(
        """
class ViewModel:
    @Slot()
    def refresh(self):
        threading.Thread(target=lambda: self._check(), daemon=True).start()

    def _check(self):
        subprocess.run(["gh", "auth", "status"])
"""
    )
    assert found == []


def test_an_injected_callable_is_reported_only_when_reachable_from_a_slot():
    found = problems(
        """
class ViewModel:
    @Slot()
    def start(self):
        self._run_command("gh auth login", 120)

    def helper(self):
        self._run_command("echo", 5)
"""
    )
    assert [p.method for p in found] == ["start"]
    assert [p.target for p in found] == ["self._run_command"]
