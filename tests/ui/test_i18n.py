import os
import re
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

import pytest
from PySide6.QtCore import QMetaObject, QObject
from PySide6.QtGui import QAccessible

from gitkeeper.relay import live_steps
from gitkeeper.relay.config import (
    ConfigError,
    create_config,
    parse_repository_input,
    validate_models,
)
from gitkeeper.relay.explain import CODES, classify, explain
from gitkeeper.relay.state import _BLOCKING_CHECKS, Phase
from gitkeeper.relay.update_check import UpdateStatus
from gitkeeper.ui import i18n
from gitkeeper.ui.i18n import LANGUAGES, Translator
from gitkeeper.ui.viewmodels import reviews
from gitkeeper.ui.viewmodels.settings import SettingsViewModel, SetupViewModel
from tests.relay.test_update_check import Git as FakeGit
from tests.relay.test_update_check import checker as make_checker
from tests.ui.test_qml_accessibility import (
    chip,
    connection_status,
    find_control,
    load_main_window,
    open_reviews,
)
from tests.ui.test_reviews_viewmodel import make as make_reviews
from tests.ui.test_settings_viewmodel import FakeStore, make_config

ENGLISH_TAGLINE = "Your local PR companion"


def test_home_quota_labels_are_in_every_catalogue():
    translator, english = Translator(), Translator().strings
    keys = {key for key in english if key.startswith("quota.")}
    keys |= {key for key in english if key.startswith("usage.")}
    assert len(keys) == 28 and english["quota.header"] == "OpenCode Go plan · live"
    assert english["quota.limitUnknown"] == "limit unknown"
    for code in ("es", "fr", "de", "zh"):
        translator.set_language(code)
        prefixes = ("quota.", "usage.")
        assert {key for key in translator.strings if key.startswith(prefixes)} == keys, code
        assert all(translator.strings[key].strip() for key in keys), code
    translator.set_language("es")
    assert translator.strings["quota.limitUnknown"] != "limit unknown"


def test_sha256_note_explains_the_checkout_limit_in_every_language():
    translator = Translator()
    assert translator.strings["settings.sha256Note"] == (
        "SHA-256 repositories: required checks need actions/checkout v6.0.3 or later; "
        "older versions cannot fetch 64-hex commits."
    )
    for code in ("es", "fr", "de", "zh"):
        translator.set_language(code)
        assert "SHA-256" in translator.strings["settings.sha256Note"]
        assert "v6.0.3" in translator.strings["settings.sha256Note"]


def test_english_is_the_default_and_unknown_codes_fall_back():
    translator = Translator()
    assert translator.strings["queue.many"].format(n=2) == "2 open PRs"
    translator.set_language("xx")
    assert translator.language == "en"


@pytest.mark.parametrize("code", [code for code, _ in LANGUAGES])
def test_the_update_line_leaves_the_version_to_the_words_before_it(code):
    translator = Translator()
    translator.set_language(code)
    strings = translator.strings

    assert "{version}" not in strings["update.noRelease"] + strings["update.packagedCurrent"]


@pytest.mark.parametrize("code", [code for code, _ in LANGUAGES])
def test_every_language_defines_and_translates_every_english_string(code):
    translator = Translator()
    translator.set_language(code)
    english = Translator().strings
    assert set(translator.strings) == set(english)
    assert all(value.strip() for value in translator.strings.values())
    assert code == "en" or translator.strings["app.tagline"] != ENGLISH_TAGLINE


@pytest.mark.parametrize("code", [code for code, _ in LANGUAGES])
def test_every_engine_card_string_is_in_the_chosen_language(code):
    translator = Translator()
    translator.set_language(code)
    english = Translator().strings
    keys = [key for key in english if key.startswith("settings.engine")]
    assert {"settings.engineMissing", "settings.engineUpdate", "settings.engineRepair"} <= set(keys)
    for key in keys:
        assert translator.strings[key].strip()
        assert code == "en" or translator.strings[key] != english[key], key


@pytest.mark.parametrize(("saved", "expected"), [("fr", "fr"), ("xx", "en")])
def test_the_saved_language_is_restored_at_startup(saved, expected):
    store = FakeStore()
    store.set_setting("language", saved)
    assert Translator(store=store).language == expected


def test_a_restarted_window_opens_in_the_saved_language():
    store = FakeStore()
    store.set_setting("language", "es")
    application, engine, window, *_ = load_main_window(translator=Translator(store=store))
    assert window.findChild(QObject, "settingsTabButton").property("text") == "Ajustes"
    assert window.findChild(QObject, "settingsLanguage").property("currentIndex") == 1
    engine.deleteLater()


def test_the_picker_lists_each_language_in_its_own_words():
    translator = Translator()
    assert translator.languageLabels == ["English", "Español", "Français", "Deutsch", "简体中文"]
    translator.select_language(2)
    assert (translator.language, translator.languageIndex) == ("fr", 2)


def test_switching_language_retranslates_the_open_window():
    translator = Translator()
    application, engine, window, *_ = load_main_window(translator=translator)
    reviews_tab = window.findChild(QObject, "reviewsTabButton")
    assert reviews_tab.property("text") == "Reviews"

    translator.select_language(1)
    application.processEvents()

    assert reviews_tab.property("text") == "Revisiones"
    idle = window.findChild(QObject, "idleStatusText")
    assert idle.property("text") == "no hay revisiones pendientes"
    assert window.findChild(QObject, "settingsLanguage").property("currentIndex") == 1
    engine.deleteLater()


def test_settings_page_follows_the_chosen_language():
    translator = Translator()
    application, engine, window, *_ = load_main_window(translator=translator)
    translator.select_language(1)
    application.processEvents()

    assert find_control(window, "settingsRepositoryAdd").property("text") == "Añadir repositorio"
    assert find_control(window, "settingsSignIn").property("text") == "Iniciar sesión"
    assert find_control(window, "settingsSignOut").property("text") == "Cerrar sesión"
    assert find_control(window, "settingsMotionPreference").property("currentText") == "sistema"
    engine.deleteLater()


def test_setup_page_follows_the_chosen_language(tmp_path):
    translator = Translator()
    setup = SetupViewModel(tmp_path / "config.toml")
    application, engine, window, *_ = load_main_window(
        setup_view_model=setup, translator=translator
    )
    translator.select_language(1)
    application.processEvents()

    assert find_control(window, "setupTitle").property("text") == "Configura GitKeeper"
    assert find_control(window, "setupOwnerLabel").property("text") == "Propietario"
    assert find_control(window, "setupSave").property("text") == "Guardar y reiniciar"
    engine.deleteLater()


QML = Path(i18n.__file__).parent / "qml"


def _english_labels(source: str) -> list[str]:
    """Screen reader labels with words of their own instead of a catalogue text."""
    label = (
        r"(?:accessibleLabel|Accessible\.name)\s*:\s*(\{.*?\n\s*\}|[^;\n]*(?:\n\s*[+?:][^;\n]*)*)"
    )
    found = []
    for value in re.findall(label, source, re.DOTALL):
        own = re.sub(r't\["[^"]*"\]|[!=]==? "[^"]*"|"\{\w+\}"', "", value)
        found += [text for text in re.findall(r'"[^"]*"', own) if re.search(r"[^\W\d_]", text)]
    return found


def test_the_label_scan_finds_words_but_not_catalogue_keys():
    assert _english_labels('Accessible.name: "Close it"; text: "x"') == ['"Close it"']
    assert _english_labels('accessibleLabel: a ? "On" : t["b.c"] + ", " + d') == ['"On"']
    assert _english_labels('accessibleLabel: text\n    + " for PR #" + n') == ['" for PR #"']
    assert _english_labels('accessibleLabel: t["a.b"].replace("{n}", s === "x" ? 1 : 2)') == []


def test_no_screen_reader_label_is_english_only():
    english = {
        path.name: labels
        for path in sorted(QML.glob("**/*.qml"))
        if (labels := _english_labels(path.read_text(encoding="utf-8")))
    }
    assert english == {}


@pytest.fixture
def screen_reader():
    """Qt names a button after its text only while a screen reader is on."""
    QAccessible.setActive(True)
    yield
    QAccessible.setActive(False)


def test_the_auto_follow_button_tells_a_screen_reader_its_state(screen_reader):
    translator = Translator()
    application, engine, window, *_ = load_main_window(translator=translator)
    button = find_control(window, "homeAutoFollow")

    def name():
        application.processEvents()
        return QAccessible.queryAccessibleInterface(button).text(QAccessible.Text.Name)

    assert name() == "Auto-follow on"
    window._home_view_model.setAutoFollow(False)
    assert name() == "Auto-follow off"
    translator.set_language("es")
    assert name() == "Seguimiento inactivo"
    engine.deleteLater()


def test_settings_buttons_name_their_model_in_the_chosen_language():
    translator = Translator()
    application, engine, window, *_ = load_main_window(translator=translator)
    translator.set_language("de")
    application.processEvents()

    def label(name):
        return find_control(window, name).property("accessibleLabel")

    model = make_config(enabled=True).autopilot.review_models[0]
    assert label("settingsReviewMoveUp0") == f"{model} nach oben"
    assert label("settingsReviewRemove0") == f"{model} entfernen"
    assert label("settingsReviewAdd") == "Review: Modell hinzufügen"
    engine.deleteLater()


def _configuration_errors(path):
    checks = {"o/r": ("build",)}
    return {
        "empty repository": lambda: parse_repository_input(""),
        "no slash": lambda: parse_repository_input("nonsense"),
        "other host": lambda: parse_repository_input("https://gitlab.com/o/r"),
        "no repository in url": lambda: parse_repository_input("https://github.com/owner"),
        "unknown url kind": lambda: parse_repository_input("https://github.com/o/r/wiki"),
        "bad pull number": lambda: parse_repository_input("https://github.com/o/r/pull/none"),
        "invalid repository": lambda: parse_repository_input("bad owner/r"),
        "invalid owner": lambda: create_config(path, "not a login", ["o/r"], checks),
        "missing checks": lambda: create_config(path, "owner", ["o/r"], {}),
        "unwatched checks": lambda: create_config(path, "owner", ["o/r"], {**checks, "o/x": ()}),
        "empty check name": lambda: create_config(path, "owner", ["o/r"], {"o/r": ("",)}),
        "empty models": lambda: validate_models("autopilot.review_models", []),
    }


def test_every_configuration_error_carries_a_catalogue_key(tmp_path):
    calls = _configuration_errors(tmp_path / "config.toml")
    for name, call in calls.items():
        with pytest.raises(ConfigError) as caught:
            call()
        error = caught.value
        assert error.key, name
        assert Translator().message(error.key, error.values) == str(error), name


def test_setup_errors_follow_the_chosen_language(tmp_path):
    translator = Translator()
    setup = SetupViewModel(tmp_path / "config.toml", translator=translator)
    application, engine, window, *_ = load_main_window(
        setup_view_model=setup, translator=translator
    )
    translator.select_language(1)
    setup.setField("repository", "nonsense")
    setup.save()
    application.processEvents()

    assert find_control(window, "setupError").property("text") == "Introduce owner/repo."
    engine.deleteLater()


def test_unclosed_quote_error_is_in_every_language():
    translator = Translator()
    assert translator.strings["setup.checksUnclosedQuote"] == (
        "A required check starts with a quote that is not closed."
    )
    for code in ("es", "fr", "de", "zh"):
        translator.set_language(code)
        text = translator.strings["setup.checksUnclosedQuote"]
        assert text.strip()
        assert text != "A required check starts with a quote that is not closed.", code


def test_unclosed_quote_setup_error_follows_the_chosen_language(tmp_path):
    translator = Translator()
    translator.set_language("es")
    setup = SetupViewModel(tmp_path / "config.toml", translator=translator)
    setup.setField("owner", "SumukhaK")
    setup.setField("repository", "SumukhaK/GitKeeper")
    setup.setField("checks", '"open')
    setup.save()
    assert setup.error == translator.strings["setup.checksUnclosedQuote"]


def test_settings_repository_errors_follow_the_chosen_language():
    translator = Translator()
    settings = SettingsViewModel(FakeStore(), make_config(enabled=True), translator=translator)
    translator.select_language(1)

    settings.addRepository("nonsense", "")

    assert settings.repositoryError == "Introduce owner/repo."


def test_re_review_action_is_translated_in_every_language():
    translator = Translator()
    assert translator.strings["reviews.action.reReview"] == "Re-review"
    for code in ("es", "fr", "de", "zh"):
        translator.set_language(code)
        assert translator.strings["reviews.action.reReview"] != "Re-review"


def test_every_review_action_has_translations_and_a_qml_handler():
    qml = (
        Path(__file__).parents[2] / "src" / "gitkeeper" / "ui" / "qml" / "ReviewsPage.qml"
    ).read_text(encoding="utf-8")
    rows = {
        action: (token, key)
        for token, key, action in re.findall(
            r'\[\s*"(\w+)",\s*t\["(reviews\.action\.[\w.]+)"\],\s*'
            r'root\.allows\(item,\s*"(\w+)"\)\s*\]',
            qml,
        )
    }
    actions = {action for keys in reviews._ACTIONS.values() for action in keys}
    actions -= {"merge", "reset"}  # Buttons of their own on the row.
    for action in actions:
        assert action in rows, action
        token, key = rows[action]
        assert f'modelData[0] === "{token}"' in qml, action
        for code, _ in i18n.LANGUAGES:
            assert i18n._CATALOGUES[code].get(key, "").strip(), (code, key)


def test_review_cards_follow_the_chosen_language():
    translator = Translator()
    application, engine, window, _ = open_reviews(Phase.ready_to_merge, translator=translator)
    translator.select_language(1)
    application.processEvents()

    packet = find_control(window, "reviewPacket56Button")
    assert packet.property("text") == "Copiar paquete de revisión"
    assert find_control(window, "reviewMerge56Button").property("text") == "Revisar y fusionar"
    QMetaObject.invokeMethod(find_control(window, "reviewMerge56Button"), "clicked")
    title = find_control(window, "reviewMergeDialogTitle").property("text")
    assert title == "¿Fusionar #56 en develop?"
    engine.deleteLater()


def test_connection_states_follow_the_language():
    translator = Translator()
    settings = SettingsViewModel(
        FakeStore(),
        make_config(),
        connection_check=connection_status,
        connections_async=False,
        translator=translator,
    )
    settings.refreshConnections()
    assert settings.connections["github"] == "signed in"
    seen = []
    settings.changed.connect(lambda: seen.append(True))

    translator.select_language(1)

    assert settings.connections["github"] == "sesión iniciada"
    assert seen


def test_autopilot_status_follows_the_language():
    translator = Translator()
    _, reviews = make_reviews(translator=translator)
    assert reviews.autopilotStatus == "autopilot off"

    translator.select_language(1)

    assert reviews.autopilotStatus == "piloto automático desactivado"


def test_the_reviews_build_status_is_translated_in_every_language():
    translator = Translator()
    assert translator.strings["reviews.building"] == "building #{n}"
    for code in ("es", "fr", "de", "zh"):
        translator.set_language(code)
        line = translator.strings["reviews.building"]
        assert "{n}" in line and line != "building #{n}", code


def test_the_top_line_names_the_build_in_the_chosen_language():
    translator = Translator()
    application, engine, window, _ = open_reviews(autopilot=True, translator=translator)
    live_steps.begin_run("builder", "build", "opencode-go/hy4", "setu", 894, "Pair by QR")
    try:
        window._home_view_model.followRun()
        translator.select_language(1)
        application.processEvents()
        assert find_control(window, "autopilotStatusText").property("text") == (
            "Piloto automático: activado · construyendo #894"
        )
    finally:
        live_steps.end("builder")
        engine.deleteLater()


def test_phase_chips_follow_the_chosen_language():
    translator = Translator()
    application, engine, window, _ = open_reviews(translator=translator)
    assert chip(window) == "review needed"

    translator.select_language(1)
    application.processEvents()

    assert chip(window) == "revisión necesaria"
    engine.deleteLater()


def test_update_messages_follow_the_language():
    translator = Translator()
    settings = SettingsViewModel(
        FakeStore(),
        make_config(),
        updates=SimpleNamespace(check=lambda: None, update=lambda: None),
        translator=translator,
    )
    assert settings.updateMessage == "Not checked yet."

    translator.select_language(1)

    assert settings.updateMessage == "Sin comprobar."
    settings._apply_update_status(
        UpdateStatus(
            "behind",
            "3 commits behind origin/main. Update, then restart.",
            "",
            3,
            key="update.behindMany",
            values={"n": 3, "upstream": "origin/main"},
        )
    )
    assert settings.updateMessage == ("3 commits por detrás de origin/main. Actualiza y reinicia.")


def test_english_update_templates_match_the_relay_messages(tmp_path):
    translator = Translator()
    gits = (FakeGit(), FakeGit(counts="0\t3"), FakeGit(status=" M file"), FakeGit(upstream_code=1))

    statuses = [make_checker(tmp_path, git).check() for git in gits]
    result = make_checker(tmp_path, FakeGit()).update()

    for status in statuses:
        assert status.key
        assert translator.message(status.key, status.values) == status.message
    assert translator.message(result.key, result.values) == result.message


def test_activating_the_picker_switches_and_saves_the_language():
    store = FakeStore()
    application, engine, window, *_ = load_main_window(translator=Translator(store=store))
    picker = window.findChild(QObject, "settingsLanguage")
    picker.setProperty("currentIndex", 3)
    picker.activated.emit(3)
    application.processEvents()

    assert window.findChild(QObject, "settingsTabButton").property("text") == "Einstellungen"
    assert store.get_setting("language", "") == "de"
    engine.deleteLater()


def test_every_blocked_reason_the_relay_sets_is_explained():
    relay = Path(__file__).parents[2] / "src" / "gitkeeper" / "relay"
    code = "\n".join(path.read_text(encoding="utf-8") for path in relay.glob("*.py"))
    reasons = set(
        re.findall(r'blocked_reason="(\w+)"|(?:\.block\(\w+, \w+, |\._block\()f?"(\w+)', code)
    )
    reasons = {first or second for first, second in reasons} | set(_BLOCKING_CHECKS.values())

    explained = {key[8:] for key in Translator().strings if key.startswith("blocked.")}

    assert reasons | {"checks_missing"} == explained
    assert [reason for reason in explained if classify(reason=reason) == "unknown"] == []


def test_a_blocked_card_says_why_and_what_to_do():
    translator = Translator()
    application, engine, window, reviews = open_reviews(phase=Phase.blocked, translator=translator)
    store = reviews._store
    store.list_active.return_value = [
        replace(record, blocked_reason="checks_missing: lint, test")
        for record in store.list_active()
    ]
    reviews.refresh()
    application.processEvents()
    reason = find_control(window, "reviewsStatusLine56")
    assert reason.property("visible")
    assert reason.property("text").startswith(
        "Blocked: These required checks never ran: lint, test."
    )

    translator.select_language(1)
    application.processEvents()

    assert "lint, test" in find_control(window, "reviewsStatusLine56").property("text")
    assert "no se ejecutaron" in find_control(window, "reviewsStatusLine56").property("text")
    engine.deleteLater()


def test_an_asks_missing_blocked_card_names_the_ask_and_is_translated():
    translator = Translator()
    application, engine, window, reviews = open_reviews(phase=Phase.blocked, translator=translator)
    store = reviews._store
    store.list_active.return_value = [
        replace(record, blocked_reason="asks_missing: Ask 1") for record in store.list_active()
    ]
    reviews.refresh()
    application.processEvents()
    reason = find_control(window, "reviewsStatusLine56")
    assert reason.property("visible")
    assert reason.property("text") == (
        "Blocked: " + Translator().strings["blocked.asks_missing"].replace("{asks}", "Ask 1")
    )

    translator.select_language(1)
    application.processEvents()

    text = find_control(window, "reviewsStatusLine56").property("text")
    assert "Ask 1" in text
    assert "no dijo" in text
    engine.deleteLater()


@pytest.mark.parametrize("language", [code for code, _name in LANGUAGES])
def test_every_failure_has_a_title_and_a_next_step(language):
    translator = Translator()
    english = dict(translator.strings)
    translator.set_language(language)
    texts = {key: text for key, text in translator.strings.items() if key.startswith("problem.")}

    explanations = [explain(code) for code in CODES]
    assert set(texts) == {key for e in explanations for key in (e.title_key, e.step_key)}
    for key, text in texts.items():
        assert text.strip(), key
        assert language == "en" or text != english[key], key
        assert not re.search(r"\w_\w|[a-z]\.[a-z]|Error\b", text), f"{key} holds a code: {text}"
    assert english["problem.review.asks_missing.title"] == "A review reply skipped an earlier ask"
    assert english["problem.review.asks_missing.step"] == (
        "Press Reset to review again. If it keeps happening with this model, move it down the "
        "review ladder."
    )
    assert "Press Start to resume" in english["problem.crash.thread.step"]
    assert "restart" not in english["problem.crash.thread.step"].lower()


@pytest.mark.parametrize("language", [code for code, _ in LANGUAGES])
def test_the_sign_in_hint_names_the_command_that_powershell_runs(language):
    translator = Translator()
    translator.language = language
    hint = translator.text("settings.catalogHint")
    assert "`cmd /c opencode auth login`" in hint
    assert hint.count("opencode auth login") == 1
