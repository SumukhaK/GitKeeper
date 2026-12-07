import sqlite3
from datetime import datetime, timedelta
from types import SimpleNamespace

from gitkeeper.ui.viewmodels import home as home_module
from gitkeeper.ui.viewmodels.home import HomeViewModel

NOW = datetime(2026, 12, 7, 10, 0, 0)


class FakeStore:
    def __init__(self, active=(), fail=False):
        self.settings, self.active, self.fail = {}, list(active), fail

    def get_setting(self, key, default=""):
        return self.settings.get(key, default)

    def set_setting(self, key, value):
        if self.fail:
            raise sqlite3.OperationalError("read only")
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


def test_auth_action_and_start_report_inline():
    home = make("gh: not logged in")
    home.checkAuth()
    assert (home.authStatus, home.activity[-1]["level"]) == ("signed_out", "ERROR")
    home.start()
    assert home.state == "auth_needed"

    failed = make(store=FakeStore(fail=True))
    failed.start()
    assert (failed.state, failed.activity[-1]["level"]) == ("error", "ERROR")


def test_autopilot_status_feeds_stage_current_pr_queue_and_level():
    home = make(store=FakeStore(active=[object(), object()]))
    assert home.queue == 2
    home.autopilotStatus("#57: approved by kimi-k3.1-pro")
    assert home.stage == "#57: approved by kimi-k3.1-pro"
    assert (home.currentPr, home.queue, home.activity[-1]["level"]) == ("#57", 2, "OK")
    home.autopilotStatus("autopilot error: boom")
    assert home.activity[-1]["level"] == "ERROR"


def test_default_auth_check_runs_the_token_provider(monkeypatch):
    calls = []
    monkeypatch.setattr(home_module, "gh_token_provider", lambda: lambda: calls.append(1))
    monkeypatch.setattr(home_module.model_catalog, "list_models", lambda: SimpleNamespace(error=""))
    assert home_module.default_auth_check() == ""
    assert calls == [1]

    def failing():
        raise OSError("gh missing")

    monkeypatch.setattr(home_module, "gh_token_provider", lambda: failing)
    view_model = HomeViewModel()
    view_model.start()
    assert (view_model.state, view_model.activity[-1]["level"]) == ("auth_needed", "ERROR")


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
