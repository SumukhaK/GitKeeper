import os
from pathlib import Path

from gitkeeper.relay.config import data_dir


def test_localappdata_points_to_a_temporary_folder(tmp_path):
    local = os.environ.get("LOCALAPPDATA")
    assert local
    assert Path(local).is_relative_to(tmp_path)


def test_data_dir_is_inside_the_temporary_localappdata(tmp_path):
    assert data_dir(windows=True).is_relative_to(Path(os.environ["LOCALAPPDATA"]))
    assert Path(os.environ["LOCALAPPDATA"]).is_relative_to(tmp_path)
