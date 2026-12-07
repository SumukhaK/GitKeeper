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
    ):
        self.status = status
        self.fetch_code = fetch_code
        self.upstream_code = upstream_code
        self.counts = counts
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


def test_no_git_checkout_is_unavailable(tmp_path):
    status = UpdateChecker(root=tmp_path, run=Git()).check()
    assert status.state == "error"
    assert "git checkout" in status.message
