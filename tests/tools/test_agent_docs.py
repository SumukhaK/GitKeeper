"""An agent shares the owner's Python, so its instructions never install into it (#580)."""

from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
INSTRUCTIONS = [
    ROOT / "AGENTS.md",
    *sorted((ROOT / "prompts").glob("*.md")),
    *sorted((ROOT / "src/gitkeeper/relay/default_prompts").glob("*.md")),
]


@pytest.mark.parametrize("path", INSTRUCTIONS, ids=lambda path: str(path.relative_to(ROOT)))
def test_agents_are_never_told_to_install_the_repository(path):
    assert "pip install -e" not in path.read_text(encoding="utf-8")
