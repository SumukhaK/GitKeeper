import inspect
from pathlib import Path

import pytest

from gitkeeper.ui import app
from gitkeeper.ui.viewmodels.settings import SettingsViewModel


def test_config_publication_modules_are_removed():
    root = Path(__file__).parents[2]

    assert not (root / "src" / "gitkeeper" / "ui" / "services" / "config_publisher.py").exists()
    assert not (root / "tests" / "ui" / "test_config_publisher.py").exists()
    assert not (root / "tests" / "fakes" / "fake_config_publisher.py").exists()


def test_app_main_does_not_accept_a_config_publisher():
    assert "config_publisher" not in inspect.signature(app.main).parameters


def test_settings_viewmodel_does_not_accept_a_config_publisher():
    with pytest.raises(TypeError):
        SettingsViewModel(object())


def test_settings_viewmodel_exposes_no_remote_publication_api():
    view_model = SettingsViewModel()

    for name in (
        "publish_settings",
        "refresh_config_pr",
        "worker_enabled",
        "worker_enable_status",
        "config_pr_url",
        "config_pr_state",
        "config_pr_validation",
        "config_pr_merge_status",
        "publication_error",
        "merged_settings",
        "validation_message",
        "opencode_model_id",
        "available_models",
        "next_model_suggestion",
        "set_opencode_model_id",
        "use_model",
    ):
        assert not hasattr(view_model, name), name


def test_motion_preference_starts_empty():
    view_model = SettingsViewModel()

    assert view_model.motion_preference == ""


def test_motion_preference_can_be_updated_locally():
    view_model = SettingsViewModel()
    changes = []
    view_model.changed.connect(lambda: changes.append(True))

    view_model.set_motion_preference("reduced")

    assert view_model.motion_preference == "reduced"
    assert len(changes) == 1


def test_motion_preference_can_be_disabled_locally():
    view_model = SettingsViewModel()

    view_model.set_motion_preference("disabled")

    assert view_model.motion_preference == "disabled"
