import subprocess
import sys

from gitkeeper.relay import process

FLAG = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _completed(argv):
    return subprocess.CompletedProcess(argv, 0, "", "")


def test_run_hides_console_windows(monkeypatch):
    seen = {}

    def fake_run(argv, **kwargs):
        seen["argv"], seen["kwargs"] = argv, kwargs
        return _completed(argv)

    monkeypatch.setattr(process.subprocess, "run", fake_run)
    process.run(["git", "status"], capture_output=True)

    assert seen["argv"] == ["git", "status"]
    assert seen["kwargs"]["creationflags"] == FLAG


def test_callers_keep_their_own_creation_flags(monkeypatch):
    seen = {}

    def fake_run(argv, **kwargs):
        seen.update(kwargs)
        return _completed(argv)

    monkeypatch.setattr(process.subprocess, "run", fake_run)
    process.run(["git", "status"], creationflags=0)

    assert seen["creationflags"] == 0


def test_workspace_git_uses_the_hidden_runner(tmp_path, monkeypatch):
    from gitkeeper.relay import workspace

    seen = []

    def fake_run(argv, **kwargs):
        seen.append(kwargs)
        return _completed(argv)

    monkeypatch.setattr(workspace.process, "run", fake_run)
    workspace.Workspace(tmp_path / "root")._git(["git", "status"])

    assert seen and seen[0]["capture_output"] is True


def test_update_check_git_uses_the_hidden_runner(tmp_path, monkeypatch):
    from gitkeeper.relay import update_check

    (tmp_path / ".git").mkdir()
    seen = []

    def fake_run(argv, **kwargs):
        seen.append(kwargs)
        return _completed(argv)

    monkeypatch.setattr(update_check.process, "run", fake_run)
    update_check.UpdateChecker(root=tmp_path)._git("status")

    assert seen and seen[0]["capture_output"] is True


def test_text_output_is_read_as_utf8_whatever_the_windows_code_page():
    code = "import sys; sys.stdout.buffer.write('\\u201cdone\\u201d'.encode('utf-8'))"

    completed = process.run([sys.executable, "-c", code], capture_output=True, text=True)

    assert completed.stdout == "\u201cdone\u201d"
