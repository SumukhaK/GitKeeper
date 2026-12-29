"""Settings, Models: only cards, from top to bottom, and each thing said once."""

import pytest
from PySide6.QtCore import QPointF
from test_qml_accessibility import (
    click,
    connection_status,
    find_control,
    make_config,
    open_settings,
    visual_children,
)

IN = dict(connection_status(), account="SumukhaK")
OUT = dict(connection_status(), github="not signed in")
OPENCODE_OUT = dict(IN, opencode="not signed in")


def shown(window, name):
    return find_control(window, name).property("visible")


def top(window, name):
    return find_control(window, name).mapToScene(QPointF(0, 0)).y()


def test_the_page_has_its_cards_in_order_and_no_small_text(qtbot):
    config = make_config(worker=("gone/worker",))
    _, engine, window, settings = open_settings(settings_config=config)
    window.setWidth(720)  # One column, so the lists have an order too.
    settings.addModel("review", settings.catalogModels[-1])
    settings.save()
    qtbot.wait(50)

    names = ("EnginesCard", "Github", "ModelNotices", "WorkerList", "ReviewList", "GoSection")
    tops = [top(window, "settings" + name) for name in names]
    assert tops == sorted(set(tops))
    page = find_control(window, "settingsEnginesCard").parentItem()
    sizes = [
        (item.property("font").pixelSize(), item.property("text"))
        for item in visual_children(page)
        if item.isVisible() and item.property("text") and item.property("font")
    ]
    assert len(sizes) > 15 and min(sizes)[0] >= 12, min(sizes)
    engine.deleteLater()


def test_the_github_card_says_who_is_signed_in_and_whose_prs_are_watched():
    _, engine, window, settings = open_settings(connection_check=lambda: IN)
    settings._config.owner = "SumukhaK"
    settings.changed.emit()
    assert find_control(window, "settingsGithubStatus").property("text") == "Signed in as SumukhaK"
    owner = find_control(window, "settingsConfigOwner")
    assert owner.property("text") == "Watching PRs by @SumukhaK"
    settings._owner_notice = "SumukhaK"
    settings.changed.emit()
    assert owner.property("text") == settings.ownerNotice
    engine.deleteLater()


@pytest.mark.parametrize(
    ("status", "sign_in", "opencode"),
    [(IN, False, False), (OUT, True, False), (OPENCODE_OUT, True, True)],
)
def test_sign_in_shows_only_when_something_is_not_signed_in(status, sign_in, opencode):
    _, engine, window, _ = open_settings(connection_check=lambda: status)
    assert shown(window, "settingsSignIn") is sign_in
    assert shown(window, "settingsOpencodeStatus") is opencode
    engine.deleteLater()


def test_the_one_check_again_also_checks_the_github_sign_in():
    calls = []
    _, engine, window, _ = open_settings(connection_check=lambda: calls.append(1) or IN)
    before = len(calls)
    click(window, "settingsCheckEngines")
    assert len(calls) == before + 1
    buttons = [i for i in visual_children(window.contentItem()) if i.isVisible() and i.objectName()]
    assert [i.property("text") for i in buttons].count("Check again") == 1
    engine.deleteLater()


def test_reset_is_offered_only_for_lists_changed_in_the_app():
    _, engine, window, settings = open_settings()
    assert not shown(window, "settingsResetLadders") and not shown(window, "settingsModelNotices")
    settings.moveModel("review", 0, 1)
    settings.save()
    assert shown(window, "settingsResetLadders")
    click(window, "settingsResetLadders")
    assert settings.ladderSource == "config.toml" and not shown(window, "settingsResetLadders")
    engine.deleteLater()


def test_an_error_with_a_long_path_breaks_inside_the_window():
    error = "Cannot read " + "x" * 200
    _, engine, window, _ = open_settings(catalog_error=error)
    label = find_control(window, "settingsCatalogError")
    assert error in label.property("text")
    assert label.property("contentWidth") <= label.width()
    engine.deleteLater()
