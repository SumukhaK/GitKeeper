from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from gitkeeper.relay.packet import (
    EarlierReview,
    FixChanges,
    PacketIssue,
    PacketPr,
    build_review_packet,
    changed_file_paths,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _pr() -> PacketPr:
    return PacketPr(
        number=58,
        title="Add review packet builder",
        body="Implements the packet contract.\n\n## Verification\n\nTests pass.",
        head_sha="0123456789abcdef0123456789abcdef01234567",
        url="https://github.com/SumukhaK/GitKeeper/pull/58",
    )


def _kwargs() -> dict[str, object]:
    return {
        "review_prompt": (
            "Review the pull request below against the linked issue.\n\n<REVIEW PACKET>"
        ),
        "pr": _pr(),
        "issue": PacketIssue(
            number=58,
            title="R5: Review packet builder",
            body="Build the packet.\n\n- Preserve the diff.",
        ),
        "checks": (("Python checks", "passed"), ("No copy-paste", "passed")),
        "diff": "diff --git a/src/packet.py b/src/packet.py\n+packet = True",
    }


def test_builds_deterministic_golden_review_packet() -> None:
    expected = (FIXTURES / "packet_golden.md").read_text(encoding="utf-8").rstrip("\n")

    first = build_review_packet(**_kwargs())
    second = build_review_packet(**_kwargs())

    assert first == second == expected
    assert first.index("## Issue") < first.index("## Pull request")
    assert first.index("## Pull request") < first.index("## CI results")
    assert first.index("## CI results") < first.index("## Diff")


def test_renders_missing_issue_placeholder() -> None:
    kwargs = _kwargs()
    kwargs["issue"] = None

    packet = build_review_packet(**kwargs)

    assert "## Issue\n_No linked issue — check the PR body._" in packet


def test_truncates_diff_at_a_complete_line_with_character_counts() -> None:
    diff = "first line\nsecond line\nthird line\nfourth line"
    kwargs = _kwargs()
    kwargs["diff"] = diff
    kwargs["max_diff_chars"] = 23

    packet = build_review_packet(**kwargs)

    assert "```diff\nfirst line\nsecond line\n```" in packet
    assert "second line\n[diff truncated:" not in packet
    assert "third line" not in packet
    notice = (
        "[diff truncated: 22 of 45 characters shown — review the rest on GitHub: "
        "https://github.com/SumukhaK/GitKeeper/pull/58/files]"
    )
    assert packet.endswith(notice)


def test_keeps_a_first_line_longer_than_the_limit() -> None:
    long_line = "x" * 100
    diff = f"{long_line}\nsecond line"
    kwargs = _kwargs()
    kwargs["diff"] = diff
    kwargs["max_diff_chars"] = 20

    packet = build_review_packet(**kwargs)

    assert f"```diff\n{long_line}\n```" in packet
    assert "second line" not in packet
    notice = (
        f"[diff truncated: 100 of {len(diff)} characters shown — review the rest on GitHub: "
        "https://github.com/SumukhaK/GitKeeper/pull/58/files]"
    )
    assert packet.endswith(notice)


def test_does_not_truncate_diff_at_or_below_limit() -> None:
    diff = "diff --git a/src/packet.py b/src/packet.py\n+packet = True"
    assert len(diff) == 57
    kwargs = _kwargs()
    kwargs["diff"] = diff
    kwargs["max_diff_chars"] = len(diff)

    packet = build_review_packet(**kwargs)

    assert "[diff truncated:" not in packet
    assert f"```diff\n{diff}\n```" in packet


def test_appends_packet_when_placeholder_is_missing() -> None:
    kwargs = _kwargs()
    kwargs["review_prompt"] = "Review this PR.\n"

    packet = build_review_packet(**kwargs)

    assert packet.startswith("Review this PR.\n")
    assert "## Issue #58:" in packet
    assert "## Pull request #58:" in packet
    assert "## CI results" in packet
    assert "## Diff" in packet
    assert packet.index("## Issue") < packet.index("## Pull request")
    assert packet.index("## Pull request") < packet.index("## CI results")
    assert packet.index("## CI results") < packet.index("## Diff")
    assert "<REVIEW PACKET>" not in packet


def test_appends_packet_after_existing_text_with_standard_spacing() -> None:
    kwargs = _kwargs()
    kwargs["review_prompt"] = "Review this PR."

    packet = build_review_packet(**kwargs)

    assert packet.startswith("Review this PR.\n\n## Issue #58:")


def test_pr_and_issue_records_are_frozen() -> None:
    pr = _pr()
    issue = kwargs_issue = PacketIssue(58, "R5: Review packet builder", "Build the packet.")

    with pytest.raises(FrozenInstanceError):
        pr.title = "Changed"
    with pytest.raises(FrozenInstanceError):
        issue.title = "Changed"
    with pytest.raises(FrozenInstanceError):
        kwargs_issue.number = 99


def _diff_section(packet: str) -> str:
    return packet[packet.index("## Diff\n") + len("## Diff\n") :]


def test_one_ask_covers_a_whole_numbered_worker_prompt() -> None:
    prompt = "1. Fix the parser.\n2. Add the regression test.\n3. Run the suite."
    kwargs = _kwargs()
    kwargs["earlier_reviews"] = (EarlierReview("CHANGES_REQUESTED", "a" * 40, prompt),)

    packet = build_review_packet(**kwargs)

    assert f"### Ask 1 · VERDICT: CHANGES_REQUESTED · head {'a' * 40}" in packet
    assert "Ask 1 covers this whole worker prompt (including any numbered items)" in packet
    assert "needs exactly one ASKS line" in packet
    assert f"WORKER PROMPT:\n{prompt}" in packet
    assert "### Ask 2" not in packet


@pytest.mark.parametrize(
    ("diff", "fence"),
    [
        ("@@ -1,4 +1,4 @@\n # Title\n ```\n-old\n+new\n ```", "````"),
        ("@@ -1 +1 @@\n-````text\n+````md", "`````"),
        ("diff --git a/src/packet.py b/src/packet.py\n+packet = True", "```"),
    ],
    ids=["context-fence", "four-backtick-run", "no-backticks"],
)
def test_diff_fence_is_longer_than_any_backtick_run_in_the_diff(diff: str, fence: str) -> None:
    kwargs = _kwargs()
    kwargs["diff"] = diff

    section = _diff_section(build_review_packet(**kwargs))

    assert section == f"{fence}diff\n{diff}\n{fence}"


def test_earlier_follow_ups_are_listed_under_their_review_without_an_ask_number() -> None:
    kwargs = _kwargs()
    kwargs["earlier_reviews"] = (
        EarlierReview("CHANGES_REQUESTED", "a" * 40, "Fix it.", ("Rename `x`.", "Add a case.")),
        EarlierReview("APPROVE", "b" * 40, None, ("Shorten the test.",)),
    )

    packet = build_review_packet(**kwargs)

    noted = "Follow-ups already noted (not asks, so they need no ASKS line):"
    assert f"Fix it.\n{noted}\n- Rename `x`.\n- Add a case.\n### Earlier review" in packet
    assert f"WORKER PROMPT: (none)\n{noted}\n- Shorten the test." in packet
    assert "### Ask 2" not in packet


def test_the_scope_names_what_may_block_and_sends_the_rest_to_follow_ups() -> None:
    packet = build_review_packet(**_kwargs(), fix_changes=FixChanges("a" * 40, "+fix"))

    scope = packet[packet.index("## Re-review scope") : packet.index("## Issue")]
    for rule in ("An open ask", "The fix", "Something serious, anywhere", "not sure", "approve"):
        assert rule in scope
    for serious in ("acceptance criterion", "wrong result", "crash", "security", "weakened"):
        assert serious in scope
    assert "FOLLOW-UPS:\n- " in scope
    assert packet.index("## Changes since the last review\n") < packet.index("## Diff\n")


@pytest.mark.parametrize(
    ("diff", "fix"),
    [("+one\n+two", "+one"), ("+one", "+one\n+two"), ("+one", " \n")],
    ids=["long-diff", "long-fix", "empty-fix"],
)
def test_a_diff_that_cannot_be_shown_whole_keeps_the_full_review(diff: str, fix: str) -> None:
    kwargs = _kwargs() | {"diff": diff, "max_diff_chars": 6}

    packet = build_review_packet(**kwargs, fix_changes=FixChanges("a" * 40, fix))

    assert packet == build_review_packet(**kwargs)


SECTION = "Changed files in full"


def _section(packet: str) -> str:
    start = packet.index(f"## {SECTION}\n")
    end = packet.find("\n## ", start + 3)
    return packet[start:] if end == -1 else packet[start:end]


def test_the_changed_files_section_comes_just_before_the_diff():
    packet = build_review_packet(**_kwargs(), changed_files=(("src/packet.py", "packet = True"),))
    assert "## Earlier reviews\n_No earlier reviews._\n\n## Changed files in full" in packet
    assert packet.index("## Changed files in full") < packet.index("## Diff\n")
    assert "### src/packet.py\n```\npacket = True\n```" in packet


def test_a_re_review_has_the_section_without_changing_its_scope():
    kwargs = _kwargs() | {"changed_files": (("src/packet.py", "packet = True"),)}
    first = build_review_packet(**kwargs)
    again = build_review_packet(**kwargs, fix_changes=FixChanges("a" * 40, "+fix"))
    assert "## Re-review scope" not in first
    assert "\n## Re-review scope\n" in again
    assert again.index("## Changed files in full") < again.index("## Changes since the last review")
    scope = again[again.index("## Re-review scope") : again.index("## Issue")]
    assert "FOLLOW-UPS:\n- " in scope and "Something serious, anywhere" in scope


def test_a_large_changed_files_section_does_not_turn_a_re_review_into_a_full_review():
    packet = build_review_packet(
        **_kwargs() | {"changed_files": (("src/big.py", "x" * 39_000),)},
        fix_changes=FixChanges("a" * 40, "+fix"),
    )
    assert "\n## Re-review scope\n" in packet and "### src/big.py" in packet


def test_paths_come_from_diff_headers_not_from_lines_inside_a_change():
    diff = (
        "diff --git a/src/one.py b/src/one.py\n--- a/src/one.py\n+++ b/src/one.py\n"
        "@@ -1,2 +1,3 @@\n+diff --git a/fake.py b/fake.py\n context\n"
        "diff --git a/tests/two.py b/tests/two.py\n@@ -1 +1 @@\n"
        "-diff --git a/also_fake.py b/also_fake.py\n diff --git a/x.py b/x.py\n"
    )
    assert changed_file_paths(diff) == ("src/one.py", "tests/two.py")


def test_deleted_files_are_left_out_and_a_renamed_file_uses_its_new_path():
    diff = (
        "diff --git a/gone.py b/gone.py\ndeleted file mode 100644\n--- a/gone.py\n+++ /dev/null\n"
        "diff --git a/old.py b/new.py\nsimilarity index 90%\nrename from old.py\n"
        "rename to new.py\n@@ -1 +1 @@\n-old\n+new\n"
        "diff --git a/added.py b/added.py\nnew file mode 100644\n--- /dev/null\n+++ b/added.py\n"
    )
    assert changed_file_paths(diff) == ("new.py", "added.py")


@pytest.mark.parametrize(
    ("header", "path"),
    [
        (r'"a/caf\303\251.py" "b/caf\303\251.py"', "café.py"),
        (r'a/old.py "b/na\303\257ve b/x.py"', "naïve b/x.py"),
        (r'"a/caf\303\251.py" b/new name.py', "new name.py"),
        (r'"a/say \"hi\" \\303.py" "b/say \"hi\" \\303.py"', r'say "hi" \303.py'),
        (r'"a/caf\351.py" "b/caf\351.py"', r'"b/caf\351.py"'),
        (r'"a/x\n## Diff.py" "b/x\n## Diff.py"', r'"b/x\n## Diff.py"'),
    ],
    ids=["non-english", "renamed-to", "renamed-from", "escapes", "not-utf-8", "line-break"],
)
def test_a_name_that_git_quotes_becomes_the_real_name_when_it_can(header, path):
    diff = f"diff --git {header}\nindex 1..2 100644\n@@ -1 +1 @@\n+x\n"
    assert changed_file_paths(diff) == (path,)


def test_an_added_file_with_a_quoted_name_is_listed_and_a_deleted_one_is_not():
    name = r"caf\303\251.py"
    header = f'diff --git "a/{name}" "b/{name}"\n'
    assert changed_file_paths(header + "new file mode 100644\n") == ("café.py",)
    assert changed_file_paths(header + "deleted file mode 100644\n") == ()


def test_a_long_document_does_not_push_out_code():
    files = (("docs/long.md", "d" * 1000), ("src/a.py", "a" * 1000))
    section = _section(
        build_review_packet(**_kwargs() | {"changed_files": files, "max_section_chars": 1600})
    )
    assert "### src/a.py" in section
    assert "### docs/long.md" not in section and "- `docs/long.md`" in section


def test_code_comes_first_then_tests_then_documents_each_in_diff_order():
    paths = [
        "README.md",
        "tests/b.py",
        "docs/x.TXT",
        "src/a.py",
        "pkg/tests/c.md",
        "docs/y.rst",
        "src/d.py",
    ]
    files = tuple((path, "x") for path in paths)
    section = _section(build_review_packet(**_kwargs(), changed_files=files))
    assert [line[4:] for line in section.splitlines() if line.startswith("### ")] == [
        "src/a.py",
        "src/d.py",
        "tests/b.py",
        "pkg/tests/c.md",
        "README.md",
        "docs/x.TXT",
        "docs/y.rst",
    ]


@pytest.mark.parametrize("text", ["x" * 41, None], ids=["too-large", "unreadable"])
def test_a_file_over_the_limit_or_unreadable_is_named_as_not_shown(text):
    kwargs = _kwargs() | {
        "changed_files": (("src/big.py", text), ("src/small.py", "ok")),
        "max_file_chars": 40,
    }
    section = _section(build_review_packet(**kwargs))
    assert "### src/small.py\n```\nok\n```" in section
    assert "### src/big.py" not in section and "- `src/big.py`" in section


def test_the_section_limit_skips_a_file_but_shows_a_later_one_that_fits():
    files = (("a.py", "a" * 1000), ("b.py", "b" * 1000), ("c.py", "c"))
    section = _section(
        build_review_packet(**_kwargs() | {"changed_files": files, "max_section_chars": 1600})
    )
    assert "### a.py" in section and "### c.py" in section
    assert "### b.py" not in section and "- `b.py`" in section
    assert len(section) <= 1600


def test_a_section_limit_near_the_content_size_shows_both_files_without_a_note():
    files = (("a.py", "a" * 100), ("b.py", "b" * 100))
    section = _section(
        build_review_packet(**_kwargs() | {"changed_files": files, "max_section_chars": 650})
    )
    assert "### a.py" in section and "### b.py" in section
    assert "Not shown" not in section
    assert len(section) <= 650


def test_a_file_with_backtick_fences_gets_a_fence_no_line_can_close():
    text = "Guide\n````python\nprint('hi')\n````\n"
    section = _section(build_review_packet(**_kwargs(), changed_files=(("docs/guide.md", text),)))
    assert f"### docs/guide.md\n`````\n{text}\n`````" in section


def test_the_section_tells_the_reviewer_how_to_use_it():
    section = _section(build_review_packet(**_kwargs()))
    for phrase in (
        "before saying that something is missing",
        "check every use of it",
        "could not check it",
        "at the head commit",
    ):
        assert phrase in section
