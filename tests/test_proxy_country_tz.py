"""With stealth on, a browser on the proxy takes the time zone of the country picked in Settings (#66), not Paris'.

Standard library only: CI runs this folder with unittest discover as well as pytest.
"""
import os
import re
import sys
import tempfile
import unittest
import zoneinfo
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class ProxyCountryTimeZone(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"STEALTH": "1"})
        env.start()
        self.addCleanup(env.stop)
        if str(ROOT / "browsie") not in sys.path:
            sys.path.insert(0, str(ROOT / "browsie"))
        from browsie import runtime
        self.runtime = runtime
        no_env = mock.patch.object(runtime, "ENV_FILE", Path(tmp.name) / "no.env")
        no_env.start()
        self.addCleanup(no_env.stop)
        for key in ("PROXY_TZ", "PROXY_PARAMS", "WORKER_TZ"):
            os.environ.pop(key, None)

    def test_the_picked_country_gives_the_zone(self):
        for params, zone in (("__cr.us;sessttl.120", "America/New_York"), ("__sessttl.120;cr.JP", "Asia/Tokyo")):
            os.environ["PROXY_PARAMS"] = params
            self.assertEqual(self.runtime.worker_tz(True), zone, params)

    def test_proxy_tz_still_wins(self):
        os.environ.update(PROXY_PARAMS="__cr.us;sessttl.120", PROXY_TZ="America/Los_Angeles")
        self.assertEqual(self.runtime.worker_tz(True), "America/Los_Angeles")

    def test_no_country_keeps_the_former_zone(self):
        self.assertEqual(self.runtime.worker_tz(True), "Europe/Paris")
        for params in ("", "__sessttl.120"):
            os.environ["PROXY_PARAMS"] = params
            self.assertEqual(self.runtime.worker_tz(True), "Europe/Paris", params)

    def test_every_country_of_the_page_has_a_zone(self):
        ui = (ROOT / "browsie" / "browsie" / "static" / "ui.js").read_text(encoding="utf-8")
        offered = re.search(r'const COUNTRIES = "([A-Z ]+)"', ui).group(1).split()
        self.assertEqual(sorted(self.runtime.COUNTRY_TZ), sorted(offered))

    @unittest.skipUnless(zoneinfo.available_timezones(), "no time zone database on this machine")
    def test_every_zone_exists(self):
        self.assertEqual(sorted(set(self.runtime.COUNTRY_TZ.values()) - zoneinfo.available_timezones()), [])


if __name__ == "__main__":
    unittest.main()
