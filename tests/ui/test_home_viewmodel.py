from datetime import datetime, timedelta

import pytest

from gitkeeper.ui.viewmodels.home import HomeViewModel

NOW = datetime(2026, 12, 7, 10, 0, 0)


class FakeStore:
    def __init__(self, active=()):
        self.settings, self.active = {}, list(active)

    def get_setting(self, key, default=""):
        return self.settings.get(key, default)

    def set_setting(self, key, value):
        self.settings[key] = value

    def list_active(self):
        return self.active


def make(auth="", store=None, times=None):
    times = times or [NOW]
    return HomeViewModel(store, auth_check=lambda: auth, now=lambda: times[0])


def test_start_checks_auth_then_resumes_and_stop_pauses():
    store = FakeStore()
    home = make(store=store)
    home.start()
    assert (home.state, store.settings["autopilot_paused"]) == ("working", "false")
    home.stop()
    assert (home.state, store.settings["autopilot_paused"]) == ("paused", "true")


@pytest.mark.parametrize("auth", ["", "gh: not logged in"])
def test_auth_action_and_start_report_inline(auth):
    store = FakeStore()
    home = make(auth, store)
    home.checkAuth()
    assert home.authStatus == ("signed_in" if not auth else "signed_out")
    home.start()
    if auth:
        assert home.state == "auth_needed" and "autopilot_paused" not in store.settings
        assert home.activity[-1]["level"] == "ERROR"


def test_autopilot_status_feeds_stage_current_pr_queue_and_level():
    home = make(store=FakeStore(active=[object(), object()]))
    home.autopilotStatus("#57: approved by kimi-k3.1-pro")
    assert (home.stage, home.currentPr, home.queue, home.activity[-1]["level"]) == (
        "#57: approved by kimi-k3.1-pro",
        "#57",
        2,
        "OK",
    )
    home.autopilotStatus("autopilot error: boom")
    assert home.activity[-1]["level"] == "ERROR"


def test_elapsed_log_cap_and_auto_follow():
    times = [NOW]
    home = make(times=times)
    home.start()
    times[0] = NOW + timedelta(seconds=65)
    home.tick()
    home.append("INFO", "after a minute")
    assert (home.elapsed, home.activity[-1]["time"]) == ("01:05", "10:01:05")

    home.setAutoFollow(False)
    for number in range(205):
        home.append("INFO", f"line {number}")
    assert home.autoFollow is False
    assert len(home.activity) == 200
    assert home.activity[-1]["message"] == "line 204"
