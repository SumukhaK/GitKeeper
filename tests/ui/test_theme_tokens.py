"""The design tokens of #527: exact values, old names, and readable contrast."""

from pathlib import Path

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtWidgets import QApplication

THEME = Path(__file__).parents[2] / "src" / "gitkeeper" / "ui" / "qml" / "Theme.qml"
COLOURS = {
    "canvas": "#0e0e0d",
    "s1": "#161615",
    "s2": "#1e1e1c",
    "s3": "#262624",
    "hairline": "#2a2927",
    "controlLine": "#6a665e",
    "ink": "#ece7dc",
    "ink2": "#a9a398",
    "ink3": "#8a857b",
    "shu": "#e4633f",
    "matcha": "#9dbb86",
    "kincha": "#d2ae5b",
    "beni": "#ec7b70",
    "workingEdge": "#4c5c40",
    "accent": "#ff6b2c",
}
ALIASES = {
    "surface": "s1",
    "raised": "s2",
    "hover": "s3",
    "text": "ink",
    "textStrong": "ink",
    "muted": "ink2",
    "mutedSoft": "ink2",
    "dim": "ink3",
    "pass": "matcha",
    "fail": "beni",
    "working": "matcha",
    "needsYou": "shu",
    "waiting": "kincha",
    "problem": "beni",
    "inset": "canvas",
    "hairlineSoft": "s3",
    "buttonLine": "hairline",
    "buttonText": "ink",
    "ghostText": "ink2",
}
TINTS = {
    "chipPassFill": ("matcha", 0.08),
    "chipPassStroke": ("matcha", 0.32),
    "chipFailFill": ("beni", 0.09),
    "chipFailStroke": ("beni", 0.34),
}
SIZES = {
    **{f"space{size}": size for size in (4, 8, 12, 16, 20, 24, 32)},
    "fontTitle": 20,
    "fontHeading": 16,
    "fontBody": 14,
    "fontCaption": 12,
    "radiusChip": 6,
    "radiusControl": 8,
    "radiusCard": 12,
    "radiusDialog": 14,
}


@pytest.fixture(scope="module")
def theme():
    QApplication.instance() or QApplication([])
    engine = QQmlEngine()
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(THEME)))
    created = component.create()
    assert created is not None, component.errorString()
    yield created
    created.deleteLater()
    engine.deleteLater()


def luminance(colour: QColor) -> float:
    channels = [
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in (colour.redF(), colour.greenF(), colour.blueF())
    ]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(first: QColor, second: QColor) -> float:
    lighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def test_the_colour_tokens_have_the_values_of_the_design(theme):
    assert {name: QColor(theme.property(name)).name() for name in COLOURS} == COLOURS
    hues = theme.property("repoHues").toVariant()
    assert hues == ["#8DA6DB", "#B3A5DC", "#78BFC0", "#E0A7B0"]


def test_old_names_and_meaning_names_point_at_the_palette(theme):
    found = {name: QColor(theme.property(name)).name() for name in ALIASES}
    assert found == {name: COLOURS[token] for name, token in ALIASES.items()}


def test_the_chip_tints_are_the_palette_at_their_old_opacity(theme):
    for name, (token, opacity) in TINTS.items():
        tint = QColor(theme.property(name))
        assert tint.name() == COLOURS[token], name
        assert tint.alphaF() == pytest.approx(opacity, abs=0.005), name


def test_type_spacing_and_radius_tokens(theme):
    assert {name: theme.property(name) for name in SIZES} == SIZES


@pytest.mark.parametrize("token", ["space48", "fontDisplay"])
def test_unused_sizes_are_gone(theme, token):
    assert theme.property(token) is None


@pytest.mark.parametrize(
    "token, wanted, fallback",
    [
        ("sans", "Segoe UI Variable Text", "Segoe UI"),
        ("mono", "Cascadia Mono", "Consolas"),
    ],
)
def test_a_font_token_is_the_wanted_family_only_where_it_is_installed(
    theme, token, wanted, fallback
):
    installed = wanted in QFontDatabase.families()
    assert theme.property(token) == (wanted if installed else fallback)


@pytest.mark.parametrize("ground", ["canvas", "s1"])
@pytest.mark.parametrize(
    "token, least",
    [
        *((name, 4.5) for name in ("ink", "ink2", "ink3", "shu", "matcha", "kincha", "beni")),
        ("controlLine", 3.0),
    ],
)
def test_every_token_is_readable_on_the_grounds(theme, token, least, ground):
    ratio = contrast(QColor(theme.property(token)), QColor(theme.property(ground)))
    print(f"{token} on {ground}: {ratio:.1f}:1")
    assert ratio >= least


def on_top(tint: QColor, ground: QColor) -> QColor:
    mixed = (
        over * tint.alphaF() + under * (1 - tint.alphaF())
        for over, under in zip(tint.getRgbF()[:3], ground.getRgbF()[:3], strict=True)
    )
    return QColor.fromRgbF(*mixed)


@pytest.mark.parametrize(
    "text, ground, below",
    [
        ("buttonText", "raised", "canvas"),
        ("ghostText", "raised", "canvas"),
        ("passInk", "pass", "canvas"),
        ("pass", "chipPassFill", "s1"),
        ("fail", "chipFailFill", "s1"),
    ],
)
def test_text_on_buttons_and_chips_is_readable(theme, text, ground, below):
    surface = on_top(QColor(theme.property(ground)), QColor(theme.property(below)))
    ratio = contrast(QColor(theme.property(text)), surface)
    print(f"{text} on {ground}: {ratio:.1f}:1")
    assert ratio >= 4.5
