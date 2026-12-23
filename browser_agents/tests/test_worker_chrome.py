"""`admin doctor` and the Chrome of the worker image (#54): it says how far behind the stable it is, with the command,
and it never builds anything itself."""
import subprocess

from browser_agents import doctor, worker_chrome as wc

# the real index of Google's apt source (2026-11-20), shortened to what matters: five packages, the stable one in the middle
PACKAGES = """Package: google-chrome-beta
Version: 159.0.8154.13-1
Architecture: amd64

Package: google-chrome-canary
Version: 160.0.8173.0-1
Architecture: amd64

Package: google-chrome-repo
Version: 3
Architecture: all

Package: google-chrome-stable
Version: 158.0.8127.36-1
Architecture: amd64
Depends: ca-certificates, fonts-liberation

Package: google-chrome-unstable
Version: 160.0.8157.0-1
Architecture: amd64
"""


def test_the_stable_version_comes_from_its_own_stanza_without_the_package_revision():
    assert wc.parse_stable(PACKAGES) == "158.0.8127.36"
    assert wc.parse_stable("Package: google-chrome-beta\nVersion: 159.0.1-1\n") is None
    assert wc.parse_stable("") is None


def test_majors_behind():
    assert wc.majors_behind("151.0.7922.75", "158.0.8127.36") == 7
    assert wc.majors_behind("159.0.1.1", "158.0.8127.36") == 0   # a beta is not late
    assert wc.majors_behind(None, "158.0.1") is None and wc.majors_behind("151.0.1", None) is None


def test_the_stable_version_is_asked_once_a_day_and_the_last_one_survives_an_outage():
    calls = []

    def fetch():
        calls.append(1)
        return PACKAGES
    assert wc.stable_version(fetch, now=1000) == "158.0.8127.36"
    assert wc.stable_version(fetch, now=1000 + 3600) == "158.0.8127.36" and len(calls) == 1

    def down():
        calls.append(2)
        raise OSError("hors ligne")
    day = 1000 + wc.STABLE_TTL + 1
    assert wc.stable_version(down, now=day) == "158.0.8127.36"   # the doctor runs every 5 min: no alarm for an outage
    assert wc.stable_version(down, now=day + 60) == "158.0.8127.36" and calls.count(2) == 1   # not hammered either


def test_nothing_known_when_google_was_never_reached():
    assert wc.stable_version(lambda: (_ for _ in ()).throw(OSError("x")), now=5) is None


def test_the_image_version_is_read_once_per_image_id(monkeypatch):
    monkeypatch.setattr(wc, "image_id", lambda image: "sha256:abc")
    runs = []
    monkeypatch.setattr(wc, "_run_version", lambda image: runs.append(image) or "158.0.8127.36")
    assert wc.image_version("browser-agents-worker") == "158.0.8127.36" and wc.image_version("browser-agents-worker") == "158.0.8127.36"
    assert runs == ["browser-agents-worker"]
    monkeypatch.setattr(wc, "image_id", lambda image: "sha256:new")   # an image rebuilt is read again
    wc.image_version("browser-agents-worker")
    assert len(runs) == 2
    monkeypatch.setattr(wc, "image_id", lambda image: None)   # no image: unknown, not an error
    assert wc.image_version("browser-agents-worker") is None


def test_a_failed_read_of_the_image_is_not_retried_at_every_pass_of_the_doctor(monkeypatch):
    monkeypatch.setattr(wc, "image_id", lambda image: "sha256:abc")
    tries = []

    def broken(image):
        tries.append(1)
        raise subprocess.TimeoutExpired("podman", 90)
    assert wc.image_version("browser-agents-worker", run=broken, now=1000) is None
    assert wc.image_version("browser-agents-worker", run=broken, now=1000 + 300) is None and len(tries) == 1   # the next pass, 5 min on
    assert wc.image_version("browser-agents-worker", run=lambda image: "158.0.1.1", now=1000 + wc.RETRY_AFTER + 1) == "158.0.1.1"


def test_the_cold_read_runs_one_throwaway_container_without_network_and_never_a_build(monkeypatch):
    calls = []

    def fake(cmd, **kw):
        calls.append(cmd)
        out = "sha256:abc\n" if "inspect" in cmd else "Google Chrome 158.0.8127.36 \n"
        return subprocess.CompletedProcess(cmd, 0, out, "")
    monkeypatch.setattr(subprocess, "run", fake)
    monkeypatch.setattr(wc, "engine", lambda: "podman")
    import browser_agents.runtime as rt
    monkeypatch.setattr(rt, "engine", lambda: "podman")
    assert wc.image_version("browser-agents-worker") == "158.0.8127.36"
    run = [c for c in calls if "run" in c]
    assert len(run) == 1 and {"--rm", "--pull=never", "--network", "none"} <= set(run[0]) and run[0][-1] == "--version"
    assert not [c for c in calls if "build" in c]


def test_the_cache_files_are_readable_by_the_instances_of_other_users():
    wc.stable_version(lambda: PACKAGES, now=5)
    assert wc.STABLE_FILE.stat().st_mode & 0o777 == 0o644


def doctor_says(monkeypatch, have, stable):
    monkeypatch.setattr(wc, "image_version", lambda image=None, run=None: have)
    monkeypatch.setattr(wc, "stable_version", lambda fetch=None, now=None: stable)
    doctor.RESULTS.clear()
    doctor.check_worker_chrome()
    return doctor.RESULTS[-1]


def test_doctor_warns_past_two_majors_with_both_versions_and_the_command(monkeypatch):
    level, what, hint = doctor_says(monkeypatch, "151.0.7922.75", "158.0.8127.36")
    assert level == "WARN" and "151.0.7922.75" in what and "158.0.8127.36" in what and "7" in what
    assert "bin/admin build" in hint and "grep en_cours" in hint and "Nothing is rebuilt automatically" in hint
    assert doctor_says(monkeypatch, "155.0.1.1", "158.0.8127.36")[0] == "WARN"   # 3 behind


def test_doctor_is_calm_within_two_majors(monkeypatch):
    assert doctor_says(monkeypatch, "156.0.7000.1", "158.0.8127.36")[0] == "OK"
    assert doctor_says(monkeypatch, "158.0.8127.36", "158.0.8127.36")[0] == "OK"


def test_doctor_never_fails_on_what_it_cannot_know(monkeypatch):
    for have, stable in (("151.0.1.1", None), (None, "158.0.1.1"), (None, None)):
        level, what, _ = doctor_says(monkeypatch, have, stable)
        assert level == "OK" and "not checked" in what


def test_the_doctor_check_never_builds_even_with_nothing_cached(monkeypatch):
    seen = []

    def fake(cmd, **kw):
        seen.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "sha256:abc\n" if "inspect" in cmd else "Google Chrome 151.0.7922.75 \n", "")
    monkeypatch.setattr(subprocess, "run", fake)
    monkeypatch.setattr(subprocess, "call", lambda *a, **k: seen.append(a[0]) or 1)
    monkeypatch.setattr(wc, "stable_version", lambda fetch=None, now=None: "158.0.8127.36")
    doctor.RESULTS.clear()
    doctor.check_worker_chrome()
    assert doctor.RESULTS[-1][0] == "WARN" and any("run" in c for c in seen)   # the cold path really ran
    assert not [c for c in seen if "build" in c]
