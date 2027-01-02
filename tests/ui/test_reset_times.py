"""The usage card's reset times are local, in GitKeeper's language (#1041)."""

import time

import pytest

from gitkeeper.relay.usage import Meter
from tests.ui.test_home_viewmodel import FakeQuota, quota_home, quota_snapshot

# 20:00 in London is 01:30 on the next day in India.
METERS = (
    Meter("weekly", 48, False, "2027-01-08T20:00:00Z"),
    Meter("monthly", 61, False, "2027-01-18T20:00:00Z"),
)


@pytest.fixture
def india(monkeypatch):
    if not hasattr(time, "tzset"):
        pytest.skip("Windows cannot change its zone in a test")
    monkeypatch.setenv("TZ", "IST-5:30")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


@pytest.mark.parametrize(
    ("language", "week", "month"),
    [
        ("en", "resets Sat 01:30", "resets 19 Jan"),
        ("es", "se reinicia sáb 01:30", "se reinicia 19 ene"),
        ("fr", "réinitialisé sam. 01:30", "réinitialisé 19 janv."),
        ("de", "Reset Sa. 01:30", "Reset 19. Jan."),
        ("zh", "周六 01:30 重置", "1月19日 重置"),
    ],
)
def test_resets_are_local_and_in_the_chosen_language(india, language, week, month):
    home = quota_home(FakeQuota(quota_snapshot(meters=METERS)))
    home.refreshQuota()
    home._translator.set_language(language)
    assert [meter["reset"] for meter in home.quotaMeters] == [week, month]


def test_every_language_of_gitkeeper_has_its_own_names():
    home = quota_home(FakeQuota(quota_snapshot(meters=METERS)))
    home.refreshQuota()
    seen = set()
    for index in range(5):
        home._translator.select_language(index)
        seen.add(home.quotaMeters[0]["reset"].split(":")[0])
    assert len(seen) == 5
