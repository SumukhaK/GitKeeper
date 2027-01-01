"""CI and the release install the exact versions in uv.lock, and nothing else (#1094)."""

import re
import sys
from pathlib import Path

import pytest

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
INSTALLS = re.compile(r"\bpip3?\s+(?:install|download|wheel)\b|\bpipx\b|\buvx\b|\buv\s+\w+")
UV_ITSELF = re.compile(r"python -m pip install uv==\d+\.\d+\.\d+")
FROM_THE_LOCK = re.compile(r"uv sync --locked( --extra [a-z]+)+")


def unlocked_installs(workflow: str) -> list[str]:
    """Every command that can install a Python package without following uv.lock."""
    commands = (re.sub(r"^\s*(- )?(run: )?", "", line).strip() for line in workflow.splitlines())
    return [
        command
        for command in commands
        if not command.startswith("#")
        and INSTALLS.search(command)
        and not UV_ITSELF.fullmatch(command)
        and not FROM_THE_LOCK.fullmatch(command)
    ]


def toml(name: str) -> dict:
    return tomllib.loads((ROOT / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: path.name)
def test_workflows_install_only_from_the_lock_file(path):
    assert unlocked_installs(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    "command",
    [
        'python -m pip install -e ".[test,ui]"',
        "- run: pip install ruff",
        "python -m pip install uv",
        "python -m pip install uv==0.14.0 ruff",
        "uv sync --extra test",
        "uv sync --locked --extra test --upgrade",
        "uv pip install ruff",
        "uv run pytest",
        "uvx ruff check .",
    ],
)
def test_an_install_without_the_lock_file_is_found(command):
    assert len(unlocked_installs(f"        {command}\n")) == 1


def test_every_workflow_uses_the_same_uv():
    text = "\n".join(path.read_text(encoding="utf-8") for path in WORKFLOWS)
    assert len(set(UV_ITSELF.findall(text))) == 1


def test_the_lock_file_covers_every_extra():
    (app,) = (p for p in toml("uv.lock")["package"] if p["name"] == "gitkeeper")
    extras = {"test", "ui", "build"}
    assert set(toml("pyproject.toml")["project"]["optional-dependencies"]) == extras
    assert set(app["optional-dependencies"]) == extras


def test_the_lock_file_is_protected():
    assert "uv.lock" in toml("guardrails.toml")["pr"]["protected_globs"]
    owners = (ROOT / ".github" / "CODEOWNERS").read_text(encoding="utf-8")
    assert "/uv.lock @SumukhaK" in owners.splitlines()
