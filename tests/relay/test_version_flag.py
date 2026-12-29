import os
from importlib.metadata import version

import os
from gitkeeper import __main__ as entrypoint


def fail(*args, **kwargs):
    raise AssertionError("the version flag must not start the app")


def test_version_flag_prints_the_installed_version_and_exits_zero(monkeypatch, capsys):
    monkeypatch.setattr(entrypoint, "data_dir", fail)
    monkeypatch.setattr(entrypoint.ui_app, "main", fail)

    assert entrypoint.main(["--version"]) == 0
    assert capsys.readouterr().out == f"GitKeeper {version('gitkeeper')}\n"


def test_short_version_flag_prints_the_installed_version_and_exits_zero(monkeypatch, capsys):
    monkeypatch.setattr(entrypoint, "data_dir", fail)
    monkeypatch.setattr(entrypoint.ui_app, "main", fail)

    assert entrypoint.main(["-V"]) == 0
    assert capsys.readouterr().out == f"GitKeeper {version('gitkeeper')}\n"


def test_version_flag_leaves_the_data_folder_alone(monkeypatch, tmp_path, capsys):
    folder = tmp_path / "data"
    monkeypatch.setattr(entrypoint, "data_dir", lambda: folder)
    monkeypatch.setattr(entrypoint, "_run", fail)

    assert entrypoint.main(["--version"]) == 0
    capsys.readouterr()
    assert not folder.exists()


def test_without_version_flag_main_still_runs_the_app(monkeypatch):
    class Instance:
        def claim(self):
            return entrypoint.Start.first

        def release(self):
            pass

    monkeypatch.setattr(entrypoint, "SingleInstance", lambda folder: Instance())
    monkeypatch.setattr(entrypoint, "_run", lambda argv, claimed: 17)

    assert entrypoint.main([]) == 17


def test_the_short_flag_wins_over_other_arguments(capsys):
    assert entrypoint.main(["-V", "--other"]) == 0
    assert capsys.readouterr().out.startswith("GitKeeper ")
