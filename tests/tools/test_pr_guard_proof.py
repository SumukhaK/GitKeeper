"""The PR rules ask for the kind of proof that fits the change (#1015)."""

import importlib.util
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("pr_guard", ROOT / "tools" / "pr_guard.py")
pr_guard = importlib.util.module_from_spec(_spec)
sys.modules["pr_guard"] = pr_guard
_spec.loader.exec_module(pr_guard)

CONFIG = pr_guard.load_config(ROOT / "guardrails.toml")
TEMPLATE = (ROOT / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
CODE = "src/gitkeeper/relay/verdict.py"
SCREEN = "src/gitkeeper/ui/qml/settings/AddModelSheet.qml"
ENGINES = [
    f"src/gitkeeper/relay/{name}.py"
    for name in ("engine", "engines", "cli_engine", "opencode", "sarvam_code", "process")
]
OUTPUT = "```\n$ pytest -q\n3 passed\n```"
ANY, LOOK, RUN = "only claims", "A screen changed", "another program"


def found(path, verification, notes="", config=CONFIG, branch="feature/x"):
    body = f"Closes #1\n\n## Verification\n{verification}\n\n## Notes\n{notes}\n"
    return pr_guard.check_proof([path], body, branch, config)


@pytest.mark.parametrize(
    ("path", "verification", "notes", "missing"),
    [
        (CODE, OUTPUT, "", []),
        (CODE, "~~~text\nok\n~~~", "", []),
        (CODE, "1. Run:\n   ```\n   ok\n   ```", "", []),
        (CODE, "![after](https://example.org/a.png)", "", []),
        (CODE, '<img src="https://example.org/a.png">', "", []),
        (CODE, "See the notes.", "No output: only a comment changed", []),
        (CODE, "Works fine.", "", [ANY]),
        (CODE, "```\n\n```\nWorks fine.", "", [ANY]),
        (CODE, "Works fine.", OUTPUT, [ANY]),
        (SCREEN, f"{OUTPUT}\nCompared with: the Merge popup, one more row", "", []),
        (SCREEN, f"{OUTPUT}\n- **Compared with:** home.png, nothing differs", "", []),
        (SCREEN, f"{OUTPUT}\n**Compared with**: home.png", "", []),
        (SCREEN, f"{OUTPUT}\n- **Compared with:** <design picture>", "", [LOOK]),
        (SCREEN, f"{OUTPUT}\n**Compared with:**", "", [LOOK]),
        (SCREEN, OUTPUT, "No screen change: a property was renamed", []),
        (SCREEN, OUTPUT, "", [LOOK]),
        (SCREEN, f"{OUTPUT}\nCompared with:", "", [LOOK]),
        (SCREEN, "Works fine", "", [ANY, LOOK]),
        *((path, f"Real run: on Ubuntu\n\n{OUTPUT}", "", []) for path in ENGINES),
        *((path, OUTPUT, "No real run: only a docstring changed", []) for path in ENGINES),
        *((path, OUTPUT, "", [RUN]) for path in ENGINES),
        (ENGINES[0], f"**Real run**: on Ubuntu\n{OUTPUT}", "", []),
        (ENGINES[0], f"Real run: not done\n\nThe tests:\n{OUTPUT}", "", [RUN]),
        (ENGINES[0], "Real run:\n```\n```\nIt works.", "", [ANY, RUN]),
        ("src/gitkeeper/relay/engine_notes.py", OUTPUT, "", []),
    ],
)
def test_each_kind_of_change_needs_its_own_proof(path, verification, notes, missing):
    problems = found(path, verification, notes)
    assert len(problems) == len(missing)
    assert all(part in problem for part, problem in zip(missing, problems, strict=True))


@pytest.mark.parametrize("line", ["## main...origin/main", "## Notes", "<!-- a page", "```text"])
@pytest.mark.parametrize("new_line", ["\n", "\r\n"])
def test_what_a_program_printed_is_neither_a_heading_nor_a_comment(line, new_line):
    output = f"````\n$ git status -sb\n{line}\n````\nCompared with: home.png"
    assert found(SCREEN, output.replace("\n", new_line)) == []
    assert found(SCREEN, f"Real run:\n{output}".replace("\n", new_line)) == []


def test_a_comment_sign_in_code_hides_nothing():
    assert found(CODE, f"It also reads `<!--` now.\n{OUTPUT}") == []


@pytest.mark.parametrize(
    "body",
    [
        "## Verification\n<!-- never closed",
        "## Verification\n<!-- closed -->\n",
        f"<!--\n## Verification\n{OUTPUT}\n-->",
        f"<!--\n## Verification\n{OUTPUT}",
    ],
)
def test_a_hidden_verification_is_an_empty_one(body):
    assert len(pr_guard.check_verification(body)) == 1


@pytest.mark.parametrize("end", ["-->", ""])
@pytest.mark.parametrize(
    ("path", "hidden", "missing"),
    [
        (CODE, OUTPUT, ANY),
        (CODE, "No output: x", ANY),
        (SCREEN, "Compared with: x", LOOK),
        (SCREEN, "No screen change: x", LOOK),
        (ENGINES[0], f"Real run:\n{OUTPUT}", RUN),
        (ENGINES[0], "No real run: x", RUN),
    ],
)
def test_text_in_a_comment_never_counts(path, hidden, missing, end):
    problems = found(path, f"Works fine.\n<!--\n{hidden}\n{end}")
    assert any(missing in problem for problem in problems)


def test_the_hints_of_the_template_do_not_pass():
    shown = TEMPLATE.replace("<!--", "").replace("-->", "")
    for body, count in ((TEMPLATE, 2), (shown, 3)):
        assert len(pr_guard.check_proof([SCREEN, ENGINES[0]], body, "feature/x", CONFIG)) == count
    for label in ("No output:", "Compared with:", "No screen change:", "Real run:", "No real run:"):
        assert label in TEMPLATE


def test_an_empty_verification_gets_one_error_not_two():
    assert found(CODE, "") == []
    assert len(pr_guard.check_verification("## Verification\n")) == 1


def test_an_integration_branch_is_free_of_the_three_rules():
    assert found(SCREEN, "Works fine", branch="develop") == []


def test_a_configuration_without_the_table_still_works(tmp_path):
    source = (ROOT / "guardrails.toml").read_text(encoding="utf-8")
    start, end = source.index("[proof]"), source.index("[codemap]")
    (tmp_path / "old.toml").write_text(source[:start] + source[end:], encoding="utf-8")
    config = pr_guard.load_config(tmp_path / "old.toml")
    assert config == replace(CONFIG, screen_globs=(), engine_globs=())
    assert found(SCREEN, OUTPUT, config=config) == []
