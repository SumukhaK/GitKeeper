"""Tests for the per-PR git worktree workspace used by autopilot fix runs."""

import os
import shutil
import subprocess

import pytest

from gitkeeper.relay.workspace import Workspace, WorkspaceError, _git


def ok(returncode=0):
    return subprocess.CompletedProcess(["git"], returncode, "", "")


class FakeGit:
    """Records every argv list and replays canned results in order."""

    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    def __call__(self, argv):
        self.calls.append(list(argv))
        return self.results.pop(0) if self.results else ok()


def make_dirs(root, *names):
    for name in names:
        (root / name).mkdir(parents=True, exist_ok=True)


def test_root_defaults_to_the_gitkeeper_data_dir_work_directory(tmp_path, monkeypatch):
    monkeypatch.setattr("gitkeeper.relay.workspace.data_dir", lambda: tmp_path / "home")
    workspace = Workspace()
    assert workspace.root == (tmp_path / "home" / "work").resolve()


def test_prepare_clones_then_adds_a_tracking_worktree_and_resets(tmp_path):
    git = FakeGit()
    workspace = Workspace(tmp_path / "root", run=git)
    repo = workspace.root / "owner__repo"
    worktree = workspace.root / "owner__repo__pr12"
    result = workspace.prepare("owner/repo", 12, "feature/x", "abc123")
    assert result == worktree
    assert git.calls == [
        ["git", "clone", "https://github.com/owner/repo.git", str(repo)],
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", "abc123", "origin/feature/x"],
        [
            "git",
            "-C",
            str(repo),
            "worktree",
            "add",
            "-B",
            "feature/x",
            str(worktree),
            "origin/feature/x",
        ],
        ["git", "-C", str(worktree), "reset", "--hard", "abc123"],
        ["git", "-C", str(worktree), "clean", "-fdx"],
    ]


def test_prepare_fetches_when_the_clone_already_exists(tmp_path):
    git = FakeGit()
    workspace = Workspace(tmp_path / "root", run=git)
    make_dirs(workspace.root, "owner__repo")
    repo = workspace.root / "owner__repo"
    worktree = workspace.root / "owner__repo__pr12"
    workspace.prepare("owner/repo", 12, "feature/x", "abc123")
    assert git.calls == [
        ["git", "-C", str(repo), "fetch", "origin"],
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", "abc123", "origin/feature/x"],
        [
            "git",
            "-C",
            str(repo),
            "worktree",
            "add",
            "-B",
            "feature/x",
            str(worktree),
            "origin/feature/x",
        ],
        ["git", "-C", str(worktree), "reset", "--hard", "abc123"],
        ["git", "-C", str(worktree), "clean", "-fdx"],
    ]


def test_prepare_reuses_an_existing_worktree_without_adding_again(tmp_path):
    git = FakeGit()
    workspace = Workspace(tmp_path / "root", run=git)
    make_dirs(workspace.root, "owner__repo", "owner__repo__pr12")
    repo = workspace.root / "owner__repo"
    worktree = workspace.root / "owner__repo__pr12"
    workspace.prepare("owner/repo", 12, "feature/x", "abc123")
    assert git.calls == [
        ["git", "-C", str(repo), "fetch", "origin"],
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", "abc123", "origin/feature/x"],
        ["git", "-C", str(worktree), "reset", "--hard", "abc123"],
        ["git", "-C", str(worktree), "clean", "-fdx"],
    ]


def test_prepare_refuses_when_head_sha_is_not_on_the_pr_branch(tmp_path):
    git = FakeGit(ok(), ok(1))
    workspace = Workspace(tmp_path / "root", run=git)
    make_dirs(workspace.root, "owner__repo")
    with pytest.raises(WorkspaceError, match="abc123 is not on origin/feature/x"):
        workspace.prepare("owner/repo", 12, "feature/x", "abc123")
    assert len(git.calls) == 2


def test_prepare_reports_failed_git_commands(tmp_path):
    git = FakeGit(ok(128))
    workspace = Workspace(tmp_path / "root", run=git)
    with pytest.raises(WorkspaceError, match="git failed with exit 128"):
        workspace.prepare("owner/repo", 12, "feature/x", "abc123")


def listed(path):
    stdout = f"worktree {path}\0HEAD abc\0branch refs/heads/x\0\0"
    return subprocess.CompletedProcess(["git"], 0, stdout, "")


def test_remove_removes_the_worktree_and_prunes(tmp_path):
    worktree = tmp_path / "root" / "owner__repo__pr12"
    git = FakeGit(listed(worktree))
    workspace = Workspace(tmp_path / "root", run=git)
    make_dirs(workspace.root, "owner__repo", "owner__repo__pr12")
    repo = workspace.root / "owner__repo"
    workspace.remove("owner/repo", 12)
    assert git.calls == [
        ["git", "-C", str(repo), "worktree", "list", "--porcelain", "-z"],
        ["git", "-C", str(repo), "worktree", "remove", "--force", str(worktree)],
        ["git", "-C", str(repo), "worktree", "prune"],
    ]


def test_remove_uses_git_for_a_listed_worktree_and_reports_a_lock(tmp_path):
    worktree = tmp_path / "root" / "owner__repo__pr12"
    failed = subprocess.CompletedProcess(["git"], 255, "", "Invalid argument")
    git = FakeGit(listed(worktree), failed)
    workspace = Workspace(tmp_path / "root", run=git)
    make_dirs(workspace.root, "owner__repo", "owner__repo__pr12")
    repo = workspace.root / "owner__repo"

    with pytest.raises(WorkspaceError, match="Invalid argument"):
        workspace.remove("owner/repo", 12)

    assert git.calls == [
        ["git", "-C", str(repo), "worktree", "list", "--porcelain", "-z"],
        ["git", "-C", str(repo), "worktree", "remove", "--force", str(worktree)],
    ]
    assert worktree.exists()


def test_remove_skips_a_missing_worktree_but_still_prunes(tmp_path):
    git = FakeGit()
    workspace = Workspace(tmp_path / "root", run=git)
    make_dirs(workspace.root, "owner__repo")
    repo = workspace.root / "owner__repo"
    workspace.remove("owner/repo", 12)
    assert git.calls == [["git", "-C", str(repo), "worktree", "prune"]]


def test_remove_is_safe_to_call_twice(tmp_path):
    worktree = tmp_path / "root" / "owner__repo__pr12"
    git = FakeGit(listed(worktree))
    workspace = Workspace(tmp_path / "root", run=git)
    make_dirs(workspace.root, "owner__repo", "owner__repo__pr12")
    repo = workspace.root / "owner__repo"
    workspace.remove("owner/repo", 12)
    shutil.rmtree(workspace.root / "owner__repo__pr12")
    git.calls.clear()
    workspace.remove("owner/repo", 12)
    assert git.calls == [["git", "-C", str(repo), "worktree", "prune"]]


def test_remove_without_a_clone_issues_no_git_commands(tmp_path):
    git = FakeGit()
    workspace = Workspace(tmp_path / "root", run=git)
    workspace.remove("owner/repo", 12)
    assert git.calls == []


def test_root_inside_a_git_checkout_is_refused(tmp_path):
    checkout = tmp_path / "checkout"
    make_dirs(checkout, ".git")
    with pytest.raises(ValueError, match="outside a git checkout"):
        Workspace(checkout / "work")


def test_root_that_is_a_git_checkout_is_refused(tmp_path):
    checkout = tmp_path / "checkout"
    make_dirs(checkout, ".git")
    with pytest.raises(ValueError, match="outside a git checkout"):
        Workspace(checkout)


def seed_bare_remote(tmp_path):
    """Create a bare remote whose default branch is main, holding feature/x."""

    def git(*argv):
        return subprocess.run(["git", *argv], capture_output=True, text=True, shell=False)

    def commit(repo, message):
        return git(
            "-C",
            str(repo),
            "-c",
            "user.name=GitKeeper Test",
            "-c",
            "user.email=test@gitkeeper.example",
            "commit",
            "-q",
            "-m",
            message,
        )

    seed = tmp_path / "seed"
    assert git("init", "-q", "-b", "main", str(seed)).returncode == 0
    (seed / "hello.txt").write_text("hi", encoding="utf-8")
    assert git("-C", str(seed), "add", "hello.txt").returncode == 0
    assert commit(seed, "seed").returncode == 0
    assert git("-C", str(seed), "checkout", "-q", "-b", "feature/x").returncode == 0
    (seed / "fix.txt").write_text("fixed", encoding="utf-8")
    assert git("-C", str(seed), "add", "fix.txt").returncode == 0
    assert commit(seed, "fix").returncode == 0
    head_sha = git("-C", str(seed), "rev-parse", "HEAD").stdout.strip()
    assert git("-C", str(seed), "checkout", "-q", "main").returncode == 0
    remote = tmp_path / "remote.git"
    assert git("clone", "--bare", "-q", str(seed), str(remote)).returncode == 0
    return remote, head_sha


def run_against_remote(remote):
    """A `run` that rewrites the GitHub clone URL to the local bare remote."""

    def local_run(argv):
        argv = list(argv)
        if argv[:3] == ["git", "clone", "https://github.com/octo/demo.git"]:
            argv = ["git", "clone", str(remote), argv[3]]
        return _git(argv)

    return local_run


def test_prepare_and_remove_round_trip_against_a_local_bare_repo(tmp_path):
    def git(*argv):
        return subprocess.run(["git", *argv], capture_output=True, text=True, shell=False)

    remote, head_sha = seed_bare_remote(tmp_path)
    workspace = Workspace(tmp_path / "root", run=run_against_remote(remote))
    worktree = workspace.prepare("octo/demo", 7, "feature/x", head_sha)
    assert worktree == workspace.root / "octo__demo__pr7"
    assert (worktree / "hello.txt").read_text(encoding="utf-8") == "hi"
    assert git("-C", str(worktree), "rev-parse", "HEAD").stdout.strip() == head_sha
    branch = git("-C", str(worktree), "symbolic-ref", "--short", "HEAD").stdout.strip()
    assert branch == "feature/x"
    remote_ref = git("-C", str(worktree), "config", "branch.feature/x.remote").stdout.strip()
    assert remote_ref == "origin"
    merge_ref = git("-C", str(worktree), "config", "branch.feature/x.merge").stdout.strip()
    assert merge_ref == "refs/heads/feature/x"

    (worktree / "junk.txt").write_text("junk", encoding="utf-8")
    assert workspace.prepare("octo/demo", 7, "feature/x", head_sha) == worktree
    assert not (worktree / "junk.txt").exists()

    workspace.remove("octo/demo", 7)
    assert not worktree.exists()
    workspace.remove("octo/demo", 7)

    recreated = workspace.prepare("octo/demo", 7, "feature/x", head_sha)
    assert recreated == worktree
    assert (worktree / "hello.txt").read_text(encoding="utf-8") == "hi"
    branch_again = git("-C", str(worktree), "symbolic-ref", "--short", "HEAD").stdout.strip()
    assert branch_again == "feature/x"

    workspace.remove("octo/demo", 7)
    assert not worktree.exists()


def test_remove_deletes_a_dirty_worktree(tmp_path):
    remote, head_sha = seed_bare_remote(tmp_path)
    workspace = Workspace(tmp_path / "root", run=run_against_remote(remote))
    worktree = workspace.prepare("octo/demo", 7, "feature/x", head_sha)
    (worktree / "junk.txt").write_text("junk", encoding="utf-8")
    workspace.remove("octo/demo", 7)
    assert not worktree.exists()


def forgotten_pr_folder(tmp_path):
    """A real worktree folder whose administrative entry git has lost."""
    remote, head_sha = seed_bare_remote(tmp_path)
    workspace = Workspace(tmp_path / "root", run=run_against_remote(remote))
    worktree = workspace.prepare("octo/demo", 7, "feature/x", head_sha)
    clone = workspace.root / "octo__demo"
    shutil.rmtree(clone / ".git" / "worktrees" / "octo__demo__pr7")
    listing = subprocess.run(
        ["git", "-C", str(clone), "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
        shell=False,
    ).stdout
    assert worktree.is_dir() and "octo__demo__pr7" not in listing
    prefix = "\\\\?\\" if os.name == "nt" else ""
    deep = prefix + os.path.join(str(worktree), "build", *["d" * 90] * 3)
    os.makedirs(deep)
    open(os.path.join(deep, "Long.class"), "w").close()
    return workspace, worktree


def test_remove_deletes_a_folder_git_has_forgotten(tmp_path):
    workspace, worktree = forgotten_pr_folder(tmp_path)

    workspace.remove("octo/demo", 7)

    assert not worktree.exists()


def test_remove_deletes_only_the_forgotten_pr_folder(tmp_path):
    workspace, worktree = forgotten_pr_folder(tmp_path)
    clone = workspace.root / "octo__demo"
    build, _ = workspace.prepare_new("octo/demo", "feature/new", "main")
    other = workspace.root / "octo__demo__pr8"
    other.mkdir()
    for folder in (clone, build, other, worktree):
        (folder / "keep.txt").write_text("keep", encoding="utf-8")

    workspace.remove("octo/demo", 7)

    assert not worktree.exists()
    for folder in (clone, build, other):
        assert (folder / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_remove_reports_a_failed_deletion_of_a_forgotten_folder(tmp_path, monkeypatch):
    workspace, _ = forgotten_pr_folder(tmp_path)

    def denied(path):
        raise PermissionError("file in use")

    monkeypatch.setattr(shutil, "rmtree", denied)
    with pytest.raises(WorkspaceError, match="file in use"):
        workspace.remove("octo/demo", 7)


def test_pull_requests_lists_the_prs_that_have_a_worktree(tmp_path):
    root = tmp_path / "root"
    make_dirs(root, "octo__demo", "octo__demo__pr7", "octo__my__repo__pr12", "octo__demo__build")

    assert Workspace(root, run=FakeGit()).pull_requests() == [
        ("octo/demo", 7),
        ("octo/my__repo", 12),
    ]


def test_a_pushed_builder_branch_can_be_prepared_for_a_fix(tmp_path):
    remote, _ = seed_bare_remote(tmp_path)
    workspace = Workspace(tmp_path / "root", run=run_against_remote(remote))
    build, base_sha = workspace.prepare_new("octo/demo", "feature/new", "main")
    workspace.push(build, "feature/new")

    worktree = workspace.prepare("octo/demo", 7, "feature/new", base_sha)

    assert workspace.head(worktree) == base_sha


def test_prepare_cleans_build_output_whose_path_is_longer_than_windows_allows(tmp_path):
    remote, sha = seed_bare_remote(tmp_path)
    workspace = Workspace(tmp_path / "root", run=run_against_remote(remote))
    worktree = workspace.prepare("octo/demo", 7, "feature/x", sha)
    # Python needs the \\?\ prefix to make such a path on Windows; Gradle makes them unaided.
    prefix = "\\\\?\\" if os.name == "nt" else ""
    deep = prefix + os.path.join(str(worktree), "build", *["d" * 90] * 3)
    os.makedirs(deep)
    open(os.path.join(deep, "Long.class"), "w").close()

    workspace.prepare("octo/demo", 7, "feature/x", sha)

    assert not (worktree / "build").exists()


def test_a_long_git_error_is_cut_to_its_end(tmp_path):
    failed = subprocess.CompletedProcess(["git"], 1, "", "warning\n" * 500 + "fatal: the reason")
    workspace = Workspace(tmp_path / "root", run=lambda argv: failed)

    with pytest.raises(WorkspaceError) as caught:
        workspace.head(tmp_path)

    assert str(caught.value).endswith("fatal: the reason") and len(str(caught.value)) < 800
