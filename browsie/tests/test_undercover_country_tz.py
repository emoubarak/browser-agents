"""Undercover (#66): a browser on the proxy takes the time zone of the country it opens pages from (PROXY_PARAMS carries it as
cr.us, as the page writes it), PROXY_TZ still wins, and no country keeps Europe/Paris."""
import re
from pathlib import Path

import pytest

from browsie import runtime


@pytest.fixture(autouse=True)
def stealth_on(monkeypatch):
    """The zone of the country is read with stealth on (opt-in), as the exit IP's zone is."""
    monkeypatch.setenv("STEALTH", "1")
    monkeypatch.delenv("PROXY_TZ", raising=False)
    monkeypatch.delenv("PROXY_PARAMS", raising=False)


def test_a_proxied_browser_takes_the_zone_of_the_country_picked(monkeypatch):
    monkeypatch.setenv("PROXY_PARAMS", "__cr.us;sessttl.120")
    assert runtime.worker_tz(True) == "America/New_York"
    monkeypatch.setenv("PROXY_PARAMS", "__cr.jp;sessttl.120")
    assert runtime.worker_tz(True) == "Asia/Tokyo"


def test_proxy_tz_still_wins_over_the_country(monkeypatch):
    monkeypatch.setenv("PROXY_PARAMS", "__cr.us;sessttl.120")
    monkeypatch.setenv("PROXY_TZ", "Europe/Brussels")
    assert runtime.worker_tz(True) == "Europe/Brussels"


def test_no_country_keeps_europe_paris(monkeypatch):
    assert runtime.worker_tz(True) == "Europe/Paris"   # PROXY_PARAMS not set
    monkeypatch.setenv("PROXY_PARAMS", "")              # any country
    assert runtime.worker_tz(True) == "Europe/Paris"
    monkeypatch.setenv("PROXY_PARAMS", "__sessttl.120")  # a session length, no country
    assert runtime.worker_tz(True) == "Europe/Paris"


def test_the_country_is_read_the_way_the_page_reads_it(monkeypatch):
    monkeypatch.setenv("PROXY_PARAMS", "__asn.1;cr.de,au")
    assert runtime.proxy_country() == "DE"
    monkeypatch.setenv("PROXY_PARAMS", "__CR.BE;sessttl.30")
    assert runtime.worker_tz(True) == "Europe/Brussels"


def test_a_home_worker_does_not_follow_the_proxy_country(monkeypatch):
    monkeypatch.setenv("PROXY_PARAMS", "__cr.us;sessttl.120")
    monkeypatch.setattr(runtime, "exit_tz_state", lambda: {"tz": "Europe/Rome"})
    assert runtime.worker_tz(False) == "Europe/Rome"


def test_stealth_off_keeps_this_machines_zone_whatever_the_country(monkeypatch):
    monkeypatch.delenv("STEALTH", raising=False)
    monkeypatch.delenv("WORKER_TZ", raising=False)
    monkeypatch.setenv("PROXY_PARAMS", "__cr.us;sessttl.120")
    expected = runtime.host_tz() or runtime.DEFAULT_TZ
    assert runtime.worker_tz(True) == expected


def test_every_country_the_page_offers_has_a_zone():
    ui = (Path(__file__).resolve().parents[1] / "browsie" / "static" / "ui.js").read_text(encoding="utf-8")
    offered = re.search(r'const COUNTRIES = "([^"]+)"', ui).group(1).split()
    assert len(offered) > 200
    assert [c for c in offered if c not in runtime.COUNTRY_TZ] == []
    assert all(runtime.tz_name(zone) == zone for zone in runtime.COUNTRY_TZ.values())
