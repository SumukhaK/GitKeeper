"""Two providers can offer one model; a list that holds both says which is which."""

from dataclasses import replace

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtQml import QQmlExpression, qmlContext

from gitkeeper.relay.ladder import name_in
from gitkeeper.relay.state import Phase
from gitkeeper.ui.viewmodels.settings import SettingsViewModel
from tests.ui.test_home_viewmodel import record
from tests.ui.test_role_card_qml import BUILDING, part, show  # noqa: F401
from tests.ui.test_role_cards import STEP, card, task  # noqa: F401
from tests.ui.test_settings_viewmodel import FakeStore, make_config

ZEN, GO, HY4 = "opencode/claude-haiku-5-5", "opencode-go/claude-haiku-5-5", "opencode-go/hy4"
SARVAM = "sarvam-code:claude-haiku-5-5"
BOTH = (GO, ZEN, HY4)
GO_NAME, ZEN_NAME = "claude-haiku-5-5 (opencode-go)", "claude-haiku-5-5 (opencode)"


@pytest.mark.parametrize(
    ("model", "models", "shown"),
    [
        (GO, BOTH, GO_NAME),
        (ZEN, BOTH, ZEN_NAME),
        (HY4, BOTH, "hy4"),
        (GO, (GO, HY4), "claude-haiku-5-5"),
        (GO, (ZEN,), GO_NAME),  # It still runs after the owner took it out of the list.
        (GO, (GO, SARVAM), "claude-haiku-5-5"),
        (SARVAM, (GO, SARVAM), "claude-haiku-5-5 (Sarvam Code)"),
        ("a/x/glm", ("a/x/glm", "b/x/glm"), "x/glm (a)"),
    ],
)
def test_the_provider_shows_only_for_a_name_that_the_list_has_twice(model, models, shown):
    assert name_in(model, models) == shown


def test_settings_looks_at_each_list_on_its_own():
    settings = SettingsViewModel(FakeStore(), make_config(review=(GO, HY4), worker=BOTH))
    names = [
        [row["model"] for row in rows] for rows in (settings.workerModels, settings.reviewModels)
    ]
    assert names == [[GO_NAME, ZEN_NAME, "hy4"], ["claude-haiku-5-5", "hy4"]]

    settings.removeModel("worker", 1)
    assert [row["model"] for row in settings.workerModels] == ["claude-haiku-5-5", "hy4"]


def test_the_builder_card_and_its_dialog_name_the_provider(card):  # noqa: F811
    home = card(next_task=task(), ladders=((), BOTH))
    assert home.builderCard["model"] == GO_NAME
    assert home.nextTaskModels == f"{GO_NAME}, then {ZEN_NAME}"

    home = card(live=replace(STEP, model=ZEN, took_over_from=GO), ladders=((), BOTH))
    assert home.builderCard["model"] == ZEN_NAME
    assert home.builderCard["modelNote"] == f"took over from {GO_NAME}"

    home = card(next_task=task(), ladders=(BOTH, (GO, HY4)))
    assert home.builderCard["model"] == "claude-haiku-5-5"
    assert home.nextTaskModels == "claude-haiku-5-5, then hy4"


@pytest.mark.parametrize(("kind", "shown"), [("review", "claude-haiku-5-5"), ("fix", GO_NAME)])
def test_the_reviewer_card_looks_at_the_list_that_the_run_took_its_model_from(card, kind, shown):  # noqa: F811
    live = replace(STEP, kind=kind, model=GO)
    assert card(live=live, ladders=((GO, HY4), BOTH)).reviewerCard["model"] == shown


def test_the_reviewer_card_names_the_provider_of_the_next_model(card):  # noqa: F811
    active = [record(606, Phase.review_needed)]
    assert card(active=active, ladders=(BOTH, (GO,))).reviewerCard["model"] == GO_NAME


def cut(root, where):
    model = part(root, "Model")
    return QQmlExpression(qmlContext(model), model, f"elide === {where}").evaluate()[0]


@pytest.mark.parametrize("role", ["Builder", "Constructeur"])
def test_a_narrow_card_keeps_the_provider_before_the_note(show, role):  # noqa: F811
    narrow = {"role": role, "width": 340}
    _, plain = show(card=BUILDING | {"model": "claude-haiku-5-5", "queue": "Queue"}, **narrow)
    assert cut(plain, "Text.ElideRight")
    assert part(plain, "Note").property("width") > 0

    _, named = show(card=BUILDING | {"model": GO_NAME, "queue": "Queue"}, **narrow)
    assert cut(named, "Text.ElideMiddle")
    assert part(named, "Chip").property("width") > part(plain, "Chip").property("width")
    assert part(named, "Note").property("width") < 1
    assert part(named, "Note").property("opacity") == 0
    queue = part(named, "Queue")
    right = queue.mapToItem(named, QPoint(0, 0)).x() + queue.property("width")
    assert right == pytest.approx(340 - 16, abs=1), "nothing is pushed out of the card"
