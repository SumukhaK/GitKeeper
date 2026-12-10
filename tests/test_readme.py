import re
import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")


def _section(title: str) -> str:
    match = re.search(rf"^## {title}\n(.*?)(?=^## )", README, re.DOTALL | re.MULTILINE)
    assert match, title
    return match.group(1)


def test_readme_names_every_runtime_dependency():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    names = [re.match(r"[A-Za-z0-9_.-]+", spec).group(0) for spec in project["dependencies"]]
    stack = _section("Tech stack")
    assert [name for name in names if f"`{name}`" not in stack] == []


def test_development_says_to_reinstall_after_every_pull():
    development = _section("Development")
    assert 'pip install -e ".[test,ui]"' in development
    assert "after every pull" in development
