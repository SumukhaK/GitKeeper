"""Kitsune's deterministic route across visible lines of text."""

import json
import math
from pathlib import Path

import pytest
from PySide6.QtQml import QJSEngine

SCRIPT = Path(__file__).parents[2] / "src/gitkeeper/ui/qml/KitsuneRoute.js"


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


def line(identifier, x, y, width=1000, height=20, visible=True):
    return {
        "id": identifier,
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "visible": visible,
    }


def route(engine, start, goal, lines, random_values=(0.9, 0.0)):
    expression = f"""
        (function() {{
            var values = {json.dumps(random_values)};
            var index = 0;
            return route({json.dumps(start)}, {json.dumps(goal)}, {json.dumps(lines)},
                function() {{ return values[Math.min(index++, values.length - 1)]; }});
        }})()
    """
    return evaluate(engine, expression)


def assert_text_steps_are_reachable(steps, start, lines):
    by_id = {item["id"]: item for item in lines}
    previous = start
    for step in steps:
        assert step["kind"] == "step"
        text = by_id[step["lineId"]]
        assert step["y"] == text["y"]
        assert text["x"] + 0.15 * text["width"] <= step["x"]
        assert step["x"] <= text["x"] + 0.95 * text["width"]
        assert math.hypot(step["x"] - previous["x"], step["y"] - previous["y"]) <= 130
        previous = step


@pytest.mark.parametrize("direction", ["up", "down"])
def test_route_climbs_in_the_goal_direction_and_ends_there(engine, direction):
    start = {"x": 50, "y": 300 if direction == "up" else 60}
    goal = {"x": 250, "y": 60 if direction == "up" else 300}
    heights = [240, 180, 120, 60] if direction == "up" else [120, 180, 240, 300]
    lines = [
        line("a", 40, heights[0], width=200),
        line("b", 80, heights[1], width=200),
        line("c", 40, heights[2], width=200),
        line("d", 100, heights[3], width=200),
    ]

    result = route(engine, start, goal, lines)

    assert [step["lineId"] for step in result[:-1]] == ["a", "b", "c", "d"]
    assert [step["x"] for step in result[:-1]] == [86, 122, 158, 130]
    assert_text_steps_are_reachable(result[:-1], start, lines)
    assert result[-1] == {"kind": "jump", "x": goal["x"], "y": goal["y"], "lineId": None}


def test_a_gap_after_a_text_step_uses_a_jump(engine):
    start = {"x": 50, "y": 0}
    goal = {"x": 400, "y": 300}
    lines = [line("near", 40, 50, width=200), line("far", 500, 150, width=100)]

    result = route(engine, start, goal, lines)

    assert result == [
        {"kind": "step", "x": 86, "y": 50, "lineId": "near"},
        {"kind": "jump", "x": 400, "y": 300, "lineId": None},
    ]


def test_one_line_is_used_at_most_once(engine):
    result = route(
        engine,
        {"x": 50, "y": 100},
        {"x": 250, "y": 0},
        [line("only", 40, 0, width=200)],
    )

    assert result == [
        {"kind": "step", "x": 86, "y": 0, "lineId": "only"},
        {"kind": "jump", "x": 250, "y": 0, "lineId": None},
    ]


def test_no_lines_returns_one_jump_to_the_goal(engine):
    goal = {"x": 250, "y": 80}

    assert route(engine, {"x": 20, "y": 10}, goal, []) == [
        {"kind": "jump", "x": 250, "y": 80, "lineId": None}
    ]


def test_invisible_empty_and_opposite_direction_lines_are_not_footholds(engine):
    lines = [
        line("hidden", 0, 50, visible=False),
        line("empty", 0, 50, width=0),
        line("behind", 0, 150),
    ]

    assert route(engine, {"x": 20, "y": 100}, {"x": 20, "y": 0}, lines) == [
        {"kind": "jump", "x": 20, "y": 0, "lineId": None}
    ]


def test_a_landing_exactly_130_px_away_is_accepted(engine):
    result = route(
        engine,
        {"x": 0, "y": 0},
        {"x": 120, "y": 50},
        [line("edge", 105, 50, width=100)],
    )

    assert result == [{"kind": "step", "x": 120, "y": 50, "lineId": "edge"}]


def test_a_landing_beyond_130_px_is_rejected(engine):
    result = route(
        engine,
        {"x": 0, "y": 0},
        {"x": 0, "y": 51},
        [line("too-far", 105, 51, width=100)],
    )

    assert result == [{"kind": "jump", "x": 0, "y": 51, "lineId": None}]


@pytest.mark.parametrize(
    ("start_x", "random_values", "expected_x"),
    [(0, (0.9, 0.0), 115), (300, (0.1, 0.0), 195)],
)
def test_narrow_lines_clamp_landings_to_their_edges(engine, start_x, random_values, expected_x):
    result = route(
        engine,
        {"x": start_x, "y": 50},
        {"x": expected_x, "y": 0},
        [line("narrow", 100, 0, width=100)],
        random_values,
    )

    assert result == [{"kind": "step", "x": expected_x, "y": 0, "lineId": "narrow"}]


def test_equal_distance_candidates_use_stable_id_order(engine):
    lines = [line("z-last", 40, 50, width=200), line("a-first", 40, 50, width=200)]

    result = route(engine, {"x": 50, "y": 100}, {"x": 86, "y": 50}, lines)

    assert result == [{"kind": "step", "x": 86, "y": 50, "lineId": "a-first"}]


@pytest.mark.parametrize(
    ("run_length", "expected_x"),
    [(3, [236, 272, 308, 272]), (4, [236, 272, 308, 344, 308])],
)
def test_zigzag_reverses_after_three_or_four_steps(engine, run_length, expected_x):
    heights = list(range(160, -1, -40))[: run_length + 1]
    lines = [line(str(y), 0, y) for y in heights]
    random_values = (0.9, 0.9 if run_length == 4 else 0.0, 0.0)

    result = route(engine, {"x": 200, "y": 200}, {"x": 500, "y": heights[-1]}, lines, random_values)

    assert [step["x"] for step in result[:-1]] == expected_x


def test_route_is_repeatable_and_does_not_mutate_its_inputs(engine):
    start = {"x": 50, "y": 100}
    goal = {"x": 250, "y": 0}
    lines = [line("only", 40, 0, width=200)]
    expression = f"""
        (function() {{
            var from = {json.dumps(start)}, to = {json.dumps(goal)}, lines = {json.dumps(lines)};
            var before = JSON.stringify([from, to, lines]);
            function fixedRandom() {{
                var values = [0.9, 0.0], index = 0;
                return function() {{ return values[Math.min(index++, values.length - 1)]; }};
            }}
            var first = route(from, to, lines, fixedRandom());
            var second = route(from, to, lines, fixedRandom());
            return {{
                same: JSON.stringify(first) === JSON.stringify(second),
                unchanged: before === JSON.stringify([from, to, lines])
            }};
        }})()
    """

    assert evaluate(engine, expression) == {"same": True, "unchanged": True}


def test_lines_closer_than_her_body_are_stepped_over(engine):
    rows = json.dumps([line(f"row{index}", 0, 100 + 25 * index) for index in range(8)])
    fox = "{ body: 60, left: 14, right: 63, least: 30, most: 900, leap: 400 }"
    ends = "{ x: 1200, y: 60 }, { x: 300, y: 400 }"
    steps = evaluate(engine, f"route({ends}, {rows}, () => 0.9, {fox})")
    assert [step["lineId"] for step in steps] == ["row1", "row5", None]
    assert [step["kind"] for step in steps] == ["jump", "step", "jump"]  # far away: she leaps on
