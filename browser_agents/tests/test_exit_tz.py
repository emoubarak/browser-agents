"""A browser's timezone is the one of the IP it leaves through (#53): decided once per machine, never in a compose
regeneration, and the proxy keeps France."""
import json
import re

import pytest

from browser_agents import doctor, runtime, settings

from test_instance import probe


@pytest.fixture(autouse=True)
def stealth_on(monkeypatch):
    """Following the exit IP's time zone is stealth mode (opt-in)."""
    monkeypatch.setenv("STEALTH", "1")


def state(tmp_path, **kw):
    runtime.EXIT_TZ_FILE.write_text(json.dumps(kw))


def test_a_home_worker_takes_the_exit_zone_and_a_proxied_one_stays_in_france(monkeypatch):
    state(None, tz="America/New_York", ip="1.2.3.4", seen_tz="America/New_York", seen_ip="1.2.3.4", seen_at=1)
    assert runtime.worker_tz(False) == "America/New_York"
    assert runtime.worker_tz(True) == "Europe/Paris"
    monkeypatch.setenv("PROXY_TZ", "Europe/Brussels")
    assert runtime.worker_tz(True) == "Europe/Brussels"


def test_the_settings_win_over_the_looked_up_zone_and_a_bad_name_is_ignored(monkeypatch):
    state(None, tz="America/New_York")
    monkeypatch.setenv("WORKER_TZ", "America/Argentina/Buenos_Aires")
    assert runtime.worker_tz(False) == "America/Argentina/Buenos_Aires"
    monkeypatch.setenv("WORKER_TZ", 'Europe/Paris", "EVIL=1')   # it ends up in a YAML list: never taken as is
    assert runtime.worker_tz(False) == "America/New_York"


def test_nothing_known_yet_keeps_the_former_default_and_never_reaches_the_network(monkeypatch):
    def no_network(*a, **k):
        raise AssertionError("a compose regeneration must not look anything up")
    monkeypatch.setattr(runtime, "lookup_exit_tz", no_network)
    assert runtime.worker_tz(False) == runtime.DEFAULT_TZ == "Europe/Paris"


def test_the_first_lookup_decides_and_a_later_move_of_the_ip_only_shows_in_seen():
    calls = []

    def lookup_a():
        calls.append(1)
        return "203.0.113.10", "America/New_York"
    first = runtime.refresh_exit_tz(lookup_a, now=1000)
    assert first["tz"] == "America/New_York" and first["seen_tz"] == "America/New_York" and runtime.worker_tz(False) == "America/New_York"
    runtime.refresh_exit_tz(lookup_a, now=1000 + 60)   # inside the TTL: not asked again
    assert len(calls) == 1
    later = runtime.refresh_exit_tz(lambda: ("5.6.7.8", "Europe/Paris"), now=1000 + runtime.EXIT_TZ_TTL + 1)
    assert later["tz"] == "America/New_York" and later["seen_tz"] == "Europe/Paris" and later["seen_ip"] == "5.6.7.8"
    assert runtime.worker_tz(False) == "America/New_York"   # a profile keeps its zone for life


def test_a_failed_lookup_decides_nothing_and_is_tried_again():
    assert runtime.refresh_exit_tz(lambda: None, now=5) == {} and not runtime.EXIT_TZ_FILE.exists()
    assert runtime.refresh_exit_tz(lambda: ("1.1.1.1", "America/New_York"), now=6)["tz"] == "America/New_York"


def _compose(tmp_path, extra_env=None):
    home = tmp_path / "inst"
    home.mkdir()
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / "exit-tz.json").write_text(json.dumps({"tz": "America/New_York", "seen_tz": "America/New_York", "seen_ip": "1.2.3.4", "seen_at": 1}))
    return probe({"BROWSER_AGENTS_HOME": str(home), "BROWSER_AGENTS_DB": str(tmp_path / "s.db"), "BROWSER_AGENTS_SHARED": str(shared),
                  "STEALTH": "1", **(extra_env or {})}, """
        import json
        from browser_agents import db, runtime
        con = db.connect()
        con.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('pro', 9302, 6302, 0)")
        con.execute("insert into identities (name, cdp_port, novnc_port, created_at, parent) values ('pro-t9', 9307, 6307, 0, 'pro')")
        con.execute("insert into identities (name, cdp_port, novnc_port, created_at, proxy, parent) values ('ephemere-t7', 9305, 6305, 0, 'residential', 'ephemere')")
        con.commit()
        runtime.ComposeDriver().regenerate(con)
        print(json.dumps({"yaml": runtime.WORKERS_FILE.read_text()}))
    """)["yaml"]


def block(y: str, name: str) -> str:
    """One compose service, from its header to the next service."""
    return re.split(r"\n  (?:worker|term)-", y.split(f"  {name}:\n")[1])[0]


def test_compose_gives_each_worker_and_its_terminal_the_zone_of_its_exit(tmp_path):
    y = _compose(tmp_path)
    for name in ("worker-pro", "worker-pro-t9", "term-pro-t9"):   # this machine's line: the zone of its IP
        assert '"TZ=America/New_York"' in block(y, name), name
    for name in ("worker-ephemere-t7", "term-ephemere-t7"):   # the residential proxy: French IP
        assert '"TZ=Europe/Paris"' in block(y, name), name
    assert "Europe/Paris" not in block(y, "worker-pro") + block(y, "term-pro-t9")   # nothing hard-coded for a home worker


def test_compose_takes_worker_tz_and_proxy_tz_from_the_settings(tmp_path):
    y = _compose(tmp_path, {"WORKER_TZ": "Pacific/Noumea", "PROXY_TZ": "Europe/Brussels"})
    assert '"TZ=Pacific/Noumea"' in block(y, "worker-pro") and '"TZ=Europe/Brussels"' in block(y, "worker-ephemere-t7")


def test_the_settings_page_checks_the_zone_names():
    assert settings.clean({"WORKER_TZ": "America/New_York", "PROXY_TZ": " Europe/Paris "}) == {"WORKER_TZ": "America/New_York", "PROXY_TZ": "Europe/Paris"}
    with pytest.raises(settings.Invalid):
        settings.clean({"WORKER_TZ": "La Réunion"})
    assert "stealth" in settings.GROUPS


def test_stealth_off_keeps_this_machines_zone_and_reads_no_ip(monkeypatch):
    """Opt-in: without STEALTH, no exit-IP lookup, the same zone at home and on the proxy."""
    monkeypatch.delenv("STEALTH", raising=False)
    monkeypatch.delenv("WORKER_TZ", raising=False)
    monkeypatch.delenv("PROXY_TZ", raising=False)
    state(None, tz="America/New_York", ip="1.2.3.4", seen_tz="America/New_York", seen_ip="1.2.3.4", seen_at=1)
    expected = runtime.host_tz() or runtime.DEFAULT_TZ
    assert runtime.worker_tz(False) == expected and runtime.worker_tz(True) == expected
    def no_network(*a, **k):
        raise AssertionError("no lookup when stealth is off")
    monkeypatch.setattr(runtime, "lookup_exit_tz", no_network)
    assert runtime.refresh_exit_tz() == runtime.exit_tz_state()


def test_stealth_off_uses_one_plain_screen_and_cores(monkeypatch):
    monkeypatch.delenv("STEALTH", raising=False)
    monkeypatch.delenv("WORKER_SCREEN", raising=False)
    assert runtime.worker_screen("pro") == "1920x1080@30"
    monkeypatch.setenv("STEALTH", "1")
    assert runtime.worker_screen("pro").endswith("@30")


def check(monkeypatch, zones=None):
    monkeypatch.setattr(doctor, "container_zones", lambda: zones or {})
    doctor.RESULTS.clear()
    doctor.check_timezone()
    return doctor.RESULTS[0]


def test_doctor_says_when_the_zone_no_longer_fits_the_ip_with_the_command(tmpdb, monkeypatch):
    state(None, tz="Europe/Paris", ip="1.1.1.1", seen_tz="America/New_York", seen_ip="83.1.2.3", seen_at=1)
    level, what, hint = check(monkeypatch)
    assert level == "WARN" and "Europe/Paris" in what and "America/New_York" in what and "83.1.2.3" in what
    assert "WORKER_TZ=America/New_York" in hint


def test_doctor_is_calm_when_it_fits_or_when_nothing_is_known_yet(tmpdb, monkeypatch):
    state(None, tz="America/New_York", seen_tz="America/New_York", seen_ip="1.2.3.4", seen_at=1)
    level, what, _ = check(monkeypatch)
    assert level == "OK" and "America/New_York" in what and len(doctor.RESULTS) == 1
    runtime.EXIT_TZ_FILE.unlink()
    level, what, _ = check(monkeypatch)
    assert level == "OK" and "not read yet" in what


def test_doctor_names_the_running_browsers_created_before_the_zone_changed(tmpdb, monkeypatch):
    """compose recreates a container only when it starts again: a running profile keeps the zone it was created with."""
    state(None, tz="America/New_York", seen_tz="America/New_York", seen_ip="1.2.3.4", seen_at=1)
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('recherche', 9302, 6302, 0)")
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, created_at, proxy) values ('proxi', 9303, 6303, 0, 'residential')")
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, created_at, parent) values ('recherche-t5', 9304, 6304, 0, 'recherche')")
    tmpdb.commit()
    check(monkeypatch, {"recherche": "Europe/Paris", "proxi": "Europe/Paris", "recherche-t5": "America/New_York", "gone": "UTC"})
    assert [r[0] for r in doctor.RESULTS] == ["OK", "WARN"]
    level, what, hint = doctor.RESULTS[1]
    assert "1 running browser does not" in what and "recherche (Europe/Paris, wanted America/New_York)" in what
    assert "proxi" not in what and "gone" not in what and "recherche-t5" not in what   # the proxy's is right, a copy is new
    assert "bin/admin profile stop NAME" in hint and "session cookie" in hint


def test_doctor_reads_the_zone_a_container_was_created_with(monkeypatch):
    inspected = [{"Config": {"Labels": {"com.docker.compose.service": "worker-pro"}, "Env": ["PATH=/bin", "TZ=America/New_York"]}},
                 {"Config": {"Labels": {"com.docker.compose.service": "term-pro-t1"}, "Env": ["TZ=Europe/Paris"]}},
                 {"Config": {"Labels": {"com.docker.compose.service": "worker-old"}, "Env": []}}]
    monkeypatch.setattr(doctor, "sh", lambda *c: "abc def ghi")
    monkeypatch.setattr(doctor.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": json.dumps(inspected)})())
    assert doctor.container_zones() == {"pro": "America/New_York", "old": ""}


def test_the_zone_file_is_readable_by_the_instances_of_other_users():
    runtime.refresh_exit_tz(lambda: ("1.2.3.4", "America/New_York"), now=1)
    assert runtime.EXIT_TZ_FILE.stat().st_mode & 0o777 == 0o644


def test_the_lookup_asks_a_second_service_when_the_first_fails(monkeypatch):
    import io
    import urllib.request
    asked = []

    def fake(req, timeout=0):
        asked.append(req.full_url)
        if "ipinfo" in req.full_url:
            raise OSError("down")
        return io.BytesIO(b'{"ip": "5.6.7.8", "timezone": {"id": "America/New_York"}}')
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    assert runtime.lookup_exit_tz() == ("5.6.7.8", "America/New_York") and len(asked) == 2
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=0: io.BytesIO(b'{"ip": "1.1.1.1", "timezone": "<script>"}'))
    assert runtime.lookup_exit_tz() is None   # a name that is not a zone is never taken


def test_regenerating_the_compose_file_never_looks_the_zone_up(tmp_path):
    home = tmp_path / "inst"
    home.mkdir()
    # STEALTH=1 as in every test here (the probe's own environment does not inherit the fixture's): the mode that would look
    # the zone up; without it the worker takes this machine's zone, which depends on the machine (UTC on a CI runner)
    v = probe({"BROWSER_AGENTS_HOME": str(home), "BROWSER_AGENTS_DB": str(tmp_path / "s.db"), "BROWSER_AGENTS_SHARED": str(tmp_path / "empty"),
               "STEALTH": "1"}, """
        import json
        from browser_agents import db, runtime
        def boom(*a, **k):
            raise AssertionError("the compose regeneration looked the zone up")
        runtime.lookup_exit_tz = boom
        runtime.refresh_exit_tz = boom
        con = db.connect()
        con.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('pro', 9302, 6302, 0)")
        con.commit()
        runtime.ComposeDriver().regenerate(con)
        print(json.dumps({"tz": "TZ=Europe/Paris" in runtime.WORKERS_FILE.read_text()}))
    """)
    assert v["tz"]   # nothing known yet: the former default, no network
