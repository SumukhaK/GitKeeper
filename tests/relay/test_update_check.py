from types import SimpleNamespace

import pytest

from gitkeeper.relay.update_check import UpdateChecker


class Git:
    def __init__(
        self,
        *,
        status="",
        fetch_code=0,
        upstream_code=0,
        counts="0\t0",
        changed="",
    ):
        self.status = status
        self.fetch_code = fetch_code
        self.upstream_code = upstream_code
        self.counts = counts
        self.changed = changed
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append(argv)
        tail = argv[3:]

        def result(out="", code=0, err=""):
            return SimpleNamespace(returncode=code, stdout=out, stderr=err)

        if tail[:1] == ["status"]:
            return result(self.status)
        if tail[:1] == ["fetch"]:
            return result(code=self.fetch_code, err="fetch failed")
        if tail[:3] == ["rev-parse", "--abbrev-ref", "HEAD"]:
            return result("develop")
        if tail[:4] == ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"]:
            return result("origin/develop", self.upstream_code)
        if tail == ["rev-parse", "HEAD"]:
            return result("a" * 40)
        if tail[:1] == ["diff"]:
            return result(self.changed)
        if tail[:2] == ["rev-parse", "--short"]:
            return result("aaaa111" if tail[2] == "HEAD" else "bbbb222")
        if tail[:1] == ["rev-list"]:
            return result(self.counts)
        if tail[:1] == ["pull"]:
            return result("bbbb222")
        raise AssertionError(tail)


def checker(tmp_path, git):
    (tmp_path / ".git").mkdir(exist_ok=True)
    return UpdateChecker(root=tmp_path, run=git)


@pytest.mark.parametrize(
    "counts,state,behind",
    [("0\t0", "current", 0), ("0\t3", "behind", 3)],
)
def test_check_states(tmp_path, counts, state, behind):
    status = checker(tmp_path, Git(counts=counts)).check()
    assert status.state == state
    assert status.behind == behind
    assert "develop @ aaaa111" in status.detail


def test_dirty_checkout_blocks_check_and_update(tmp_path):
    git = Git(status=" M src/x.py\n")
    assert checker(tmp_path, git).check().state == "dirty"
    assert checker(tmp_path, git).update().state == "dirty"
    assert not any(argv[3] in ("fetch", "pull") for argv in git.calls)


@pytest.mark.parametrize(
    "git,message", [(Git(fetch_code=1), "fetch failed"), (Git(upstream_code=128), "upstream")]
)
def test_check_errors(tmp_path, git, message):
    status = checker(tmp_path, git).check()
    assert status.state == "error"
    assert message in status.message


def test_update_fast_forwards_only_a_clean_checkout(tmp_path):
    git = Git()
    result = checker(tmp_path, git).update()
    assert result.state == "updated"
    pull = [argv for argv in git.calls if argv[3] == "pull"][0]
    assert pull[4:6] == ["--ff-only", "--quiet"]
    assert result.key == "update.updated"


def test_update_says_to_reinstall_when_dependencies_changed(tmp_path):
    git = Git(changed="pyproject.toml\n")
    result = checker(tmp_path, git).update()
    assert result.state == "updated"
    assert result.key == "update.updatedReinstall"
    assert result.values == {"sha": "aaaa111"}
    assert "pip install -e" in result.message
    diff = [argv for argv in git.calls if argv[3] == "diff"][0]
    assert diff[4:] == ["--name-only", "a" * 40, "HEAD", "--", "pyproject.toml"]


def packaged(tmp_path, release, version="0.1.0", run=None):
    return UpdateChecker(root=tmp_path, run=run or Git(), version=version, release=release)


def test_packaged_check_reports_a_newer_release(tmp_path):
    release = {
        "tag_name": "v0.2.0",
        "html_url": "https://github.com/SumukhaK/GitKeeper/releases/tag/v0.2.0",
    }
    status = packaged(tmp_path, lambda: release).check()
    assert status.state == "behind"
    assert status.behind == 1
    assert "v0.2.0" in status.message
    assert status.url.endswith("v0.2.0")


def test_packaged_check_is_current(tmp_path):
    release = {
        "tag_name": "v0.1.0",
        "html_url": "https://github.com/SumukhaK/GitKeeper/releases/tag/v0.1.0",
    }
    status = packaged(tmp_path, lambda: release).check()
    assert status.state == "current"
    assert "v0.1.0" in status.message


def test_packaged_check_handles_no_release(tmp_path):
    status = packaged(tmp_path, lambda: None).check()
    assert status.state == "current"
    assert "No release" in status.message


def test_packaged_check_reports_a_release_error(tmp_path):
    def fail():
        raise OSError("offline")

    status = packaged(tmp_path, fail).check()
    assert status.state == "error"
    assert "offline" in status.message


def test_packaged_builds_do_not_use_git(tmp_path):
    git = Git()
    checker = packaged(tmp_path, lambda: None, run=git)
    assert checker.mode == "packaged"
    checker.check()
    assert git.calls == []
