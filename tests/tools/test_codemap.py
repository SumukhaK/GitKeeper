from pathlib import Path

from tools.codemap import render, scan


def test_each_file_is_listed_with_its_summary_and_symbols(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "fox.py").write_text(
        '"""Walk the fox.\n\nMore detail."""\n\n\ndef walk():\n    pass\n', encoding="utf-8"
    )
    (tmp_path / "src" / "den.py").write_text("class Den:\n    pass\n", encoding="utf-8")

    text = render(scan(tmp_path, ("src",)))

    assert "- `src/fox.py`: Walk the fox. `def walk`\n" in text
    assert "- `src/den.py`: `class Den`\n" in text


def test_every_module_says_what_it_is_for():
    entries = scan(Path(__file__).parents[2], ("src",))

    assert [
        entry.path
        for entry in entries
        if not entry.summary and not entry.path.endswith("__init__.py")
    ] == []
