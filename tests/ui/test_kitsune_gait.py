"""Kitsune's paw trajectories and two-bone leg inverse kinematics."""

import math
from pathlib import Path

import pytest
from PySide6.QtQml import QJSEngine

SCRIPT = Path(__file__).parents[2] / "src/gitkeeper/ui/qml/KitsuneGait.js"
PHASES = 16
UPPER = 12
LOWER = 12.5
LEGS = (
    ("nearHind", 27, 54.5, 1),
    ("nearFore", 61, 55, -1),
    ("farHind", 27, 54.5, 1),
    ("farFore", 61, 55, -1),
)
# A 31 px stride at y=77 exceeds the 24.5 px combined leg reach, so the run crouches.
ANKLE_Y = {"walk": 77, "run": 73}
EXPECTED_GAITS = {
    "walk": {
        "duration": 0.84,
        "stride": 19,
        "lift": 4.5,
        "duty": 0.62,
        "phases": [0, 0.25, 0.5, 0.75],
    },
    "run": {
        "duration": 0.4,
        "stride": 31,
        "lift": 8.5,
        "duty": 0.4,
        "phases": [0, 0.55, 0.12, 0.67],
    },
    "trot": {
        "duration": 0.44,
        "stride": 20,
        "lift": 9,
        "duty": 0.62,
        "phases": [0, 0.5, 0.5, 0],
    },
}


@pytest.fixture(scope="module")
def engine():
    script = QJSEngine()
    result = script.evaluate(SCRIPT.read_text(), str(SCRIPT))
    assert not result.isError(), result.toString()
    return script


def evaluate(engine, expression):
    result = engine.evaluate(expression)
    assert not result.isError(), result.toString()
    return result.toVariant()


def paw(engine, phase, gait):
    return evaluate(
        engine,
        f"paw({phase}, {gait['stride']}, {gait['lift']}, {gait['duty']})",
    )


def test_the_gaits_are_data(engine):
    assert evaluate(engine, "gaits") == EXPECTED_GAITS


@pytest.mark.parametrize(
    ("phase", "expected"),
    [
        (0, {"x": 9.5, "y": 0}),
        (0.31, {"x": 0, "y": 0}),
        (0.62, {"x": -9.5, "y": 0}),
        (0.81, {"x": 0, "y": -4.5}),
        (1, {"x": 9.5, "y": 0}),
        (-0.19, {"x": 0, "y": -4.5}),
    ],
)
def test_paw_follows_the_stance_and_half_sine_swing(engine, phase, expected):
    actual = paw(engine, phase, EXPECTED_GAITS["walk"])
    assert actual["x"] == pytest.approx(expected["x"])
    assert actual["y"] == pytest.approx(expected["y"])


@pytest.mark.parametrize("gait_name", ["walk", "run"])
def test_a_stance_paw_does_not_slide_on_the_page(engine, gait_name):
    gait = EXPECTED_GAITS[gait_name]
    for offset in gait["phases"]:
        page_places = []
        for frame in range(PHASES + 1):
            phase = frame / PHASES
            leg_phase = (phase + offset) % 1
            if leg_phase <= gait["duty"]:
                body_x = leg_phase * gait["stride"] / gait["duty"]
                page_places.append(body_x + paw(engine, leg_phase, gait)["x"])
        assert page_places
        assert max(page_places) - min(page_places) < 1
        assert all(
            abs(later - earlier) < 1
            for earlier, later in zip(page_places, page_places[1:], strict=False)
        )


@pytest.mark.parametrize("gait_name", ["walk", "run"])
@pytest.mark.parametrize("leg", LEGS)
def test_both_leg_parts_reach_every_paw(engine, gait_name, leg):
    gait = EXPECTED_GAITS[gait_name]
    _, hip_x, hip_y, bend = leg
    ground_y = ANKLE_Y[gait_name]
    leg_index = [item[0] for item in LEGS].index(leg[0])
    offset = gait["phases"][leg_index]
    for frame in range(PHASES):
        phase = (frame / PHASES + offset) % 1
        foot = paw(engine, phase, gait)
        paw_x, paw_y = hip_x + foot["x"], ground_y + foot["y"]
        angles = evaluate(engine, f"joints({hip_x}, {hip_y}, {paw_x}, {paw_y}, {bend})")
        hip = math.radians(angles["hip"])
        knee = math.radians(angles["hip"] + angles["knee"])
        knee_x = hip_x - UPPER * math.sin(hip)
        knee_y = hip_y + UPPER * math.cos(hip)
        reached_x = knee_x - LOWER * math.sin(knee)
        reached_y = knee_y + LOWER * math.cos(knee)
        assert math.hypot(knee_x - hip_x, knee_y - hip_y) == pytest.approx(UPPER)
        assert math.hypot(reached_x - knee_x, reached_y - knee_y) == pytest.approx(LOWER)
        assert reached_x == pytest.approx(paw_x, abs=1e-9)
        assert reached_y == pytest.approx(paw_y, abs=1e-9)


@pytest.mark.parametrize("gait_name", ["walk", "run"])
@pytest.mark.parametrize("leg", LEGS)
def test_knees_and_elbows_bend_in_their_own_directions(engine, gait_name, leg):
    gait = EXPECTED_GAITS[gait_name]
    _, hip_x, hip_y, bend = leg
    ground_y = ANKLE_Y[gait_name]
    leg_index = [item[0] for item in LEGS].index(leg[0])
    offset = gait["phases"][leg_index]
    for frame in range(PHASES):
        phase = (frame / PHASES + offset) % 1
        foot = paw(engine, phase, gait)
        paw_x, paw_y = hip_x + foot["x"], ground_y + foot["y"]
        angles = evaluate(engine, f"joints({hip_x}, {hip_y}, {paw_x}, {paw_y}, {bend})")
        hip = math.radians(angles["hip"])
        knee_x = hip_x - UPPER * math.sin(hip)
        knee_y = hip_y + UPPER * math.cos(hip)
        straight_x = hip_x + (paw_x - hip_x) * (knee_y - hip_y) / (paw_y - hip_y)
        assert (knee_x - straight_x) * bend > 0
