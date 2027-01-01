"""The reviewer gets the pictures of the changed screens, or the PR is blocked (#1016)."""

import io
import json
import subprocess
import zipfile
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest

from gitkeeper.queue.errors import GitHubResponseError, GitHubUnavailable
from gitkeeper.queue.github import GitHubRestClient
from gitkeeper.relay import autopilot_review, screens
from gitkeeper.relay.model_catalog import seeing_models
from gitkeeper.relay.state import Phase
from tests.relay.test_autopilot_review import (
    APPROVE,
    HEAD,
    LIMIT,
    OPUS,
    REPO,
    SONNET,
    FakeRunner,
    env,  # noqa: F401
    ok,
    run,
)

PNG = b"\x89PNG\r\n\x1a\n"
MERGE = {f"merge/{kind}.png": PNG + kind.encode() for kind in ("before", "after", "design")}
PATHS = tuple(f"screens/merge/{kind}.png" for kind in ("before", "after", "design"))
API = f"https://api.github.com/repos/{REPO}/actions"
STORAGE = "https://storage.example/zip?sig=abc"


def zipped(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return data.getvalue()


def test_the_pictures_land_in_the_packet_folder_in_a_fixed_order(tmp_path):
    files = {"screens.json": "[]", **dict(reversed(MERGE.items()))}
    assert screens.unpack(zipped(files), tmp_path) == PATHS
    assert [(tmp_path / path).read_bytes() for path in PATHS] == list(MERGE.values())
    assert "1. `screens/merge/before.png`\n2. `screens/merge/after.png`" in screens.section(PATHS)


@pytest.mark.parametrize(
    "files",
    [
        {},
        {**MERGE, "../merge/after.png": PNG},
        {**MERGE, "a\\b/after.png": PNG},
        {**MERGE, "merge/more/after.png": PNG},
        {**MERGE, "merge/run.exe": PNG},
        {**MERGE, "merge/after.png": b"MZ"},
        {"merge/after.png": PNG},
        {f"s{n}/{kind}.png": PNG for n in range(21) for kind in ("after", "design")},
        {**MERGE, "big/after.png": PNG + bytes(screens.MAX_BYTES), "big/design.png": PNG},
    ],
)
def test_a_zip_that_is_not_just_pictures_is_refused_whole(tmp_path, files):
    with pytest.raises(ValueError):
        screens.unpack(zipped(files), tmp_path)
    assert list(tmp_path.iterdir()) == []


class Web:
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, request, timeout):
        self.calls.append((request.full_url, request.get_header("Authorization")))
        answer = self.answers[request.full_url]
        if isinstance(answer, str):
            raise HTTPError(request.full_url, 302, "Found", {"Location": answer}, None)
        return io.BytesIO(answer if isinstance(answer, bytes) else json.dumps(answer).encode())


def github(answers):
    web = Web(answers)
    return GitHubRestClient("https://api.github.com", lambda: "secret", web, 20.0, web), web


def test_only_a_run_of_the_reviewed_commit_gives_pictures():
    runs = [
        {"id": 1, "head_sha": "c" * 40},
        {"id": 2, "head_sha": HEAD},
        {"id": 3, "head_sha": HEAD},
    ]
    made = {"artifacts": [{"id": 7, "name": "other"}, {"id": 5, "name": "gitkeeper-screens"}]}
    client, web = github(
        {
            f"{API}/runs?head_sha={HEAD}&per_page=100": {"workflow_runs": runs},
            f"{API}/runs/2/artifacts?name=gitkeeper-screens": made,
            f"{API}/runs/3/artifacts?name=gitkeeper-screens": {"artifacts": []},
        }
    )
    assert client.find_artifact(REPO, HEAD, screens.ARTIFACT) == 5
    assert not any("/runs/1/" in url for url, _ in web.calls)


def test_the_token_stays_on_github():
    client, web = github({f"{API}/artifacts/5/zip": STORAGE, STORAGE: b"zip"})
    assert client.download_artifact(REPO, 5, 3) == b"zip"
    assert web.calls == [(f"{API}/artifacts/5/zip", "Bearer secret"), (STORAGE, None)]
    with pytest.raises(GitHubResponseError):
        client.download_artifact(REPO, 5, 2)


def test_opencode_says_which_models_see():
    def model(name, image):
        details = {"id": name, "capabilities": {"input": {"text": True, "image": image}}}
        return f"{name}\n{json.dumps(details, indent=2)}\n"

    printed = model("go/a", True) + model("go/b", False) + "go/c\n{}\n" + model("go/d/e", True)
    done = subprocess.CompletedProcess([], 0, printed, "")
    assert seeing_models(run=lambda *args, **kwargs: done) == {"go/a", "go/d/e"}


@pytest.fixture
def pictured(env, monkeypatch):  # noqa: F811
    """A PR with pictures, and only the second model of the list can see."""
    env.github.find_artifact = lambda repository, sha, name: 5 if sha == HEAD else None
    env.github.download_artifact = lambda repository, artifact, max_bytes: zipped(MERGE)
    monkeypatch.setattr(autopilot_review, "_seeing", {})
    monkeypatch.setattr(autopilot_review, "seeing_models", lambda: frozenset({SONNET}))
    return env


class Looking(FakeRunner):
    """Keeps the packet; its folder holds pictures, which FakeRunner can't read."""

    def __call__(self, argv, **kwargs):
        self.calls.append(argv)
        self.folder = Path(argv[argv.index("--dir") + 1])
        self.packet = (self.folder / "packet.md").read_text(encoding="utf-8")
        return self.results.pop(0)


def test_a_model_that_cannot_see_is_passed_over_without_a_rest(pictured):
    runner = Looking(ok(APPROVE))
    assert run(pictured, runner) == "approved by claude-sonnet-5-5"
    (argv,) = runner.calls
    attached = [argv[i + 1] for i, word in enumerate(argv) if word == "-f"]
    assert attached == [str(runner.folder / name) for name in ("packet.md", *PATHS)]
    assert "## Screens" in runner.packet and "Compare `after` with `design`" in runner.packet
    assert "never approve a screen change that you have not seen" in " ".join(argv)
    assert OPUS not in pictured.store.resting_models(autopilot_review.datetime.min)


def test_waiting_for_the_model_that_sees_fetches_nothing_again(pictured):
    assert "resting" in run(pictured, Looking(LIMIT))
    pictured.github.find_artifact = None  # Would fail if it were called.
    assert run(pictured, Looking()).startswith("waiting: all review models resting")


def test_without_a_model_that_sees_the_pr_is_blocked(pictured, monkeypatch):
    monkeypatch.setattr(autopilot_review, "seeing_models", frozenset)
    assert run(pictured, Looking()) == "blocked: screens_unseen"
    assert pictured.store.get(REPO, 18).phase is Phase.blocked
    assert [p.code for p in pictured.store.problems()] == ["review.screens"]


@pytest.mark.parametrize("answer", [b"no zip", GitHubUnavailable(), GitHubResponseError()])
def test_pictures_that_cannot_be_used_block(pictured, answer):
    pictured.github.download_artifact = Mock(side_effect=[answer])
    assert run(pictured, Looking()) == "blocked: screens_missing"
    assert pictured.github.comments == []


def test_a_model_that_changes_a_picture_is_caught(pictured):
    class Painting(Looking):
        def __call__(self, argv, **kwargs):
            result = super().__call__(argv, **kwargs)
            (self.folder / PATHS[1]).write_bytes(PNG)
            return result

    assert run(pictured, Painting(ok(APPROVE))) == f"review tampered: {PATHS[1]}"
