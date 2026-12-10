import pytest

from gitkeeper.relay.cadence import FAST, IDLE_CAP, WAITING_CAP, next_delay
from gitkeeper.relay.state import Phase

WAITING = [phase for phase in Phase if phase not in (Phase.ci_pending, Phase.done)]


def test_the_caps_are_fifteen_seconds_one_minute_and_five_minutes():
    assert (FAST, WAITING_CAP, IDLE_CAP) == (15, 60, 300)


@pytest.mark.parametrize("previous", [15, 60, 300])
def test_running_ci_keeps_polling_fast(previous):
    phases = (Phase.review_needed, Phase.ci_pending, Phase.done)
    assert next_delay(previous, phases, activity=False) == 15


@pytest.mark.parametrize("phases", [(), (Phase.done,), (Phase.blocked,)])
def test_activity_resets_to_fast(phases):
    assert next_delay(300, phases, activity=True) == 15


@pytest.mark.parametrize("phase", WAITING)
def test_a_pr_waiting_on_a_person_doubles_up_to_one_minute(phase):
    delays, delay = [], FAST
    for _ in range(4):
        delay = next_delay(delay, (phase, Phase.done), activity=False)
        delays.append(delay)
    assert delays == [30, 60, 60, 60]


def test_nothing_open_doubles_up_to_five_minutes():
    delays, delay = [], FAST
    for _ in range(6):
        delay = next_delay(delay, (Phase.done,), activity=False)
        delays.append(delay)
    assert delays == [30, 60, 120, 240, 300, 300]


def test_a_new_waiting_pr_brings_an_idle_delay_down_to_one_minute():
    assert next_delay(300, (Phase.blocked,), activity=False) == 60
