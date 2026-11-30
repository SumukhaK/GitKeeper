import inspect
from pathlib import Path

import pytest

from gitkeeper.policy.models import DEFAULT_MODEL_ID, OWNER_LADDER, ModelLadder
from gitkeeper.ui import app
from gitkeeper.ui.viewmodels.settings import SettingsViewModel


def owner_ladder() -> ModelLadder:
    return ModelLadder.from_ids(OWNER_LADDER, active=DEFAULT_MODEL_ID)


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


def test_model_ladder_is_exposed_in_order_for_the_desktop_picker():
    view_model = SettingsViewModel(model_ladder=owner_ladder())

    assert view_model.opencode_model_id == DEFAULT_MODEL_ID
    assert view_model.available_models == list(OWNER_LADDER)
    assert view_model.next_model_suggestion == "opencode/glm-5.3"


def test_model_ladder_is_read_only():
    view_model = SettingsViewModel(model_ladder=owner_ladder())

    assert not hasattr(view_model, "set_opencode_model_id")
    assert not hasattr(view_model, "use_model")


def test_model_ladder_is_optional():
    view_model = SettingsViewModel()

    assert view_model.opencode_model_id == ""
    assert view_model.available_models == []
    assert view_model.next_model_suggestion == ""


def test_invalid_model_ladder_is_rejected():
    with pytest.raises(TypeError, match="model_ladder must be a ModelLadder or None"):
        SettingsViewModel(model_ladder="opencode/model")
