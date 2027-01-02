"""Tests for the per-PR git worktree workspace used by autopilot fix runs."""

import os
import shutil
import subprocess

import pytest

from gitkeeper.relay.credentials import CredentialStoreUnavailable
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
    build, *_ = workspace.prepare_new("octo/demo", "feature/new", "main")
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
    build, base_sha, _ = workspace.prepare_new("octo/demo", "feature/new", "main")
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


def builder_workspace(tmp_path):
    """A workspace on a real remote with a build folder for feature/new, and its base SHA."""
    remote, _ = seed_bare_remote(tmp_path)
    workspace = Workspace(tmp_path / "root", run=run_against_remote(remote))
    build, base_sha, resumed = workspace.prepare_new("octo/demo", "feature/new", "main")
    assert not resumed
    return workspace, build, base_sha


def git_out(folder, *argv):
    identity = ("-c", "user.name=T", "-c", "user.email=t@example.com")
    done = _git(["git", "-C", str(folder), *identity, *argv])
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def commit_file(folder, name):
    (folder / name).write_text(name, encoding="utf-8")
    git_out(folder, "add", name)
    git_out(folder, "commit", "-q", "-m", name)


def move_main_forward(tmp_path):
    commit_file(tmp_path / "seed", "newer.txt")
    git_out(tmp_path / "seed", "push", "-q", str(tmp_path / "remote.git"), "main")


def saved_branches(folder):
    return git_out(folder, "branch", "--list", "saved/*", "--format=%(refname:short)").splitlines()


@pytest.mark.parametrize("committed", [False, True], ids=["changed-files", "a-commit"])
def test_prepare_new_keeps_the_unfinished_work_of_the_same_branch(tmp_path, committed):
    workspace, build, base_sha = builder_workspace(tmp_path)
    if committed:
        commit_file(build, "half.txt")
    else:
        (build / "half.txt").write_text("half", encoding="utf-8")
    head = workspace.head(build)
    move_main_forward(tmp_path)

    again = workspace.prepare_new("octo/demo", "feature/new", "main")

    assert again == (build, base_sha, True)
    assert (build / "half.txt").exists() and workspace.head(build) == head
    assert saved_branches(build) == []


def test_prepare_new_starts_a_clean_folder_from_the_latest_base(tmp_path):
    workspace, build, base_sha = builder_workspace(tmp_path)
    move_main_forward(tmp_path)

    _, new_base, resumed = workspace.prepare_new("octo/demo", "feature/new", "main")

    assert not resumed and new_base != base_sha
    assert (build / "newer.txt").exists() and saved_branches(build) == []


def test_prepare_new_does_not_resume_a_build_that_was_pushed(tmp_path):
    workspace, build, _ = builder_workspace(tmp_path)
    commit_file(build, "done.txt")
    workspace.push(build, "feature/new")

    assert workspace.prepare_new("octo/demo", "feature/new", "main")[2] is False
    assert not (build / "done.txt").exists() and saved_branches(build) == []


@pytest.mark.parametrize(
    ("branch", "resume"),
    [("feature/other", True), ("feature/new", False)],
    ids=["another-issue", "not-again"],
)
def test_prepare_new_saves_unfinished_work_before_wiping_it(tmp_path, branch, resume):
    workspace, build, base_sha = builder_workspace(tmp_path)
    commit_file(build, "first.txt")
    (build / "half.txt").write_text("half", encoding="utf-8")
    lines = []

    result = workspace.prepare_new(
        "octo/demo", branch, "main", resume=resume, progress=lines.append
    )

    assert result == (build, base_sha, False)
    assert not (build / "half.txt").exists() and workspace.head(build) == base_sha
    (saved,) = saved_branches(build)
    assert saved.startswith("saved/feature/new-")
    assert lines == [f"unfinished work saved on local branch {saved}"]
    files = git_out(build, "ls-tree", "--name-only", saved).splitlines()
    assert {"first.txt", "half.txt"} <= set(files)
    assert "saved/" not in git_out(build, "ls-remote", "origin")


@pytest.mark.parametrize("step", ["commit", "branch"])
def test_prepare_new_leaves_the_folder_alone_when_saving_fails(tmp_path, step):
    workspace, build, _ = builder_workspace(tmp_path)
    (build / "half.txt").write_text("half", encoding="utf-8")
    real = workspace._run
    workspace._run = lambda argv: (
        subprocess.CompletedProcess(argv, 1, "", "disk full") if step in argv else real(argv)
    )

    with pytest.raises(WorkspaceError, match="disk full"):
        workspace.prepare_new("octo/demo", "feature/other", "main")

    assert (build / "half.txt").read_text(encoding="utf-8") == "half"
    assert git_out(build, "symbolic-ref", "--short", "HEAD") == "feature/new"


def test_a_folder_that_cannot_be_removed_is_saved_only_once(tmp_path):
    workspace, build, _ = builder_workspace(tmp_path)
    (build / "half.txt").write_text("half", encoding="utf-8")
    real = workspace._run
    workspace._run = lambda argv: ok(1) if "remove" in argv else real(argv)

    for _ in range(2):
        with pytest.raises(WorkspaceError):
            workspace.prepare_new("octo/demo", "feature/other", "main")

    assert len(saved_branches(build)) == 1


def pushing_workspace(tmp_path, monkeypatch, environment):
    """A build with one commit to push, the environments git got, and the progress lines."""
    monkeypatch.setattr("gitkeeper.relay.workspace._WORKER_PROTOCOLS", "https:file")
    remote, _ = seed_bare_remote(tmp_path)
    local, seen, lines = run_against_remote(remote), [], []

    def run(argv, env=None):
        seen.append((argv[3] if argv[1] == "-C" else argv[1], env))
        return local(argv) if env is None else _git(argv, env)

    workspace = Workspace(
        tmp_path / "root", run=run, environment=environment, progress=lines.append
    )
    build, *_ = workspace.prepare_new("octo/demo", "feature/new", "main")
    commit_file(build, "work.txt")
    return workspace, build, remote, seen, lines


def test_only_the_push_gets_the_worker_environment(tmp_path, monkeypatch):
    worker = {**os.environ, "GH_TOKEN": "made-up"}
    workspace, build, remote, seen, lines = pushing_workspace(tmp_path, monkeypatch, lambda: worker)

    workspace.push(build, "feature/new")
    assert workspace.on_branch(build, "feature/new", workspace.head(build))

    assert git_out(remote, "rev-parse", "feature/new") == workspace.head(build)
    assert [name for name, env in seen if env and env.get("GH_TOKEN") == "made-up"] == ["push"]
    assert {"clone", "fetch"} <= {name for name, env in seen if env is None}
    assert lines == []


def test_without_a_worker_token_every_push_says_whose_login_it_uses(tmp_path, monkeypatch):
    workspace, build, remote, seen, lines = pushing_workspace(tmp_path, monkeypatch, lambda: None)
    assert lines == []

    workspace.push(build, "feature/new")

    assert git_out(remote, "rev-parse", "feature/new") == workspace.head(build)
    assert lines == ["no worker token saved; GitKeeper pushes with your own GitHub login"]


def test_a_worker_token_that_cannot_be_read_stops_the_push(tmp_path, monkeypatch):
    def locked():
        raise CredentialStoreUnavailable("Windows Credential Manager error 1312.")

    workspace, build, remote, seen, lines = pushing_workspace(tmp_path, monkeypatch, locked)

    with pytest.raises(WorkspaceError, match="Credential Manager error 1312"):
        workspace.push(build, "feature/new")

    assert "push" not in [name for name, _ in seen]
    assert git_out(remote, "branch", "--list", "feature/new") == ""
    assert lines == []


def test_hooks_in_the_clone_never_run(tmp_path, monkeypatch):
    workspace, build, remote, *_ = pushing_workspace(
        tmp_path, monkeypatch, lambda: dict(os.environ)
    )
    hooks, mark = workspace.root / "octo__demo" / ".git" / "hooks", tmp_path / "hook-ran"
    hooks.mkdir(exist_ok=True)
    for name in ("pre-push", "post-checkout", "reference-transaction"):
        (hooks / name).write_text(f"#!/bin/sh\ntouch '{mark.as_posix()}'\n", encoding="utf-8")
        (hooks / name).chmod(0o755)

    workspace.push(build, "feature/new")
    workspace.prepare_new("octo/demo", "feature/next", "main")

    assert git_out(remote, "rev-parse", "feature/new")
    assert not mark.exists()


def test_a_refused_workflow_change_is_named_and_the_commit_stays(tmp_path, monkeypatch):
    workspace, build, remote, *_ = pushing_workspace(tmp_path, monkeypatch, lambda: None)
    hook = remote / "hooks" / "pre-receive"
    hook.write_text(
        "#!/bin/sh\necho 'refusing to allow a Personal Access Token to create or update "
        "workflow x without workflow scope' >&2\nexit 1\n",
        encoding="utf-8",
    )
    hook.chmod(0o755)
    head = workspace.head(build)

    with pytest.raises(WorkspaceError, match="it changes a workflow") as refused:
        workspace.push(build, "feature/new")

    assert str(tmp_path) not in str(refused.value)
    assert workspace.head(build) == head and git_out(build, "branch", "--show-current")


@pytest.mark.parametrize("setting", ["insteadOf", "pushInsteadOf", "pushurl"])
def test_a_worker_push_never_uses_the_owners_ssh_key(tmp_path, monkeypatch, setting):
    workspace, build, *_ = pushing_workspace(tmp_path, monkeypatch, lambda: dict(os.environ))
    monkeypatch.setattr("gitkeeper.relay.workspace._WORKER_PROTOCOLS", "https")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)  # This PC may rewrite the address too.
    monkeypatch.setenv("GIT_CONFIG_COUNT", "0")
    called = tmp_path / "ssh-called"
    ssh = f"sh -c \"touch '{called.as_posix()}'; exit 1\""
    monkeypatch.setenv("GIT_SSH_COMMAND", ssh)
    git_out(build, "remote", "set-url", "origin", "https://github.com/octo/demo.git")
    if setting == "pushurl":
        git_out(build, "config", "remote.origin.pushurl", "git@github.com:octo/demo.git")
    else:
        git_out(build, "config", f"url.git@github.com:.{setting}", "https://github.com/")

    with pytest.raises(WorkspaceError, match="Not pushed: a git setting"):
        workspace.push(build, "feature/new")
    assert not called.exists()

    workspace._environment = lambda: None  # The owner's own push goes on using SSH.
    with pytest.raises(WorkspaceError):
        workspace.push(build, "feature/new")
    assert called.exists()


def test_hooks_in_gits_settings_are_switched_off_for_every_command(tmp_path, monkeypatch):
    workspace, build, *_ = pushing_workspace(tmp_path, monkeypatch, lambda: dict(os.environ))
    mark = tmp_path / "config-hook-ran"
    for name, event in (("a=b", "pre-push"), ("two.dots", "post-checkout")):
        git_out(build, "config", f"hook.{name}.event", event)
        git_out(build, "config", f"hook.{name}.command", f"touch '{mark.as_posix()}'")
        # What git reads, also when this git is too old to run such a hook.
        assert git_out(build, "config", "--type=bool", f"hook.{name}.enabled") == "false"

    workspace.push(build, "feature/new")
    workspace.prepare_new("octo/demo", "feature/next", "main")
    assert not mark.exists()
