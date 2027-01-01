"""A task shorter than the reconciler's timer was billed and never counted (#40): the driver reads the relay's counter
one last time before it stops or removes a worker."""
import json
import subprocess

import pytest

from browsie import db, egress, reconciler, runtime


class Relay:
    """The container engine with one proxied worker, pro-t1, and the counter of its relay."""

    def __init__(self):
        self.running, self.answers, self.calls = True, True, []
        self.stats = {"up": 1000, "down": 4000, "since": 100.5}

    def run(self, cmd, **kw):
        self.calls.append((cmd, kw))
        out = ""
        if "ps" in cmd:
            if "--format" in cmd:   # the timer: names of the running containers
                out = "browsie_worker-pro-t1_1\n" if self.running else ""
            elif "label=com.docker.compose.service=worker-pro-t1" in cmd and (self.running or "-aq" in cmd):
                out = "abc123\n"
        elif "exec" in cmd:
            assert self.running, "the counter is read while the worker is still up"
            if not self.answers:
                raise subprocess.TimeoutExpired(cmd, kw["timeout"])
            out = json.dumps(self.stats)
        elif "stop" in cmd or "rm" in cmd:
            self.running = False
        return subprocess.CompletedProcess(cmd, 0, out, "")


@pytest.fixture
def relay(tmpdb, monkeypatch, tmp_path):
    fake = Relay()
    monkeypatch.setattr(runtime, "DATA", tmp_path / "data")
    monkeypatch.setattr(subprocess, "run", fake.run)
    monkeypatch.setattr(runtime, "engine", lambda: "podman")
    monkeypatch.setattr(reconciler, "engine", lambda: "podman")
    monkeypatch.setattr(reconciler, "PROXY_USE_MIN", 0)
    monkeypatch.setattr(reconciler, "_use_seen", 0.0)
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, proxy, created_at) "
                  "values ('pro-t1', 9399, 7399, 'residential', 0)")
    tmpdb.commit()
    return fake


def end(how: str) -> None:
    driver = runtime.ComposeDriver()
    driver.stop("pro-t1") if how == "stop" else driver.remove("pro-t1", purge=False)


@pytest.mark.parametrize("how", ["stop", "remove"])
def test_a_worker_the_timer_never_saw_is_counted(relay, how):
    end(how)
    assert not relay.running
    assert egress.proxy_bytes(31) == 5000
    sh = db.shared()
    assert [tuple(r) for r in sh.execute("select worker, bytes from proxy_usage_day")] == [("pro-t1", 5000)]
    sh.close()


def test_read_by_the_timer_and_at_removal_is_counted_once(relay):
    reconciler.proxy_usage_once()
    relay.stats.update(up=1500, down=6000)
    end("stop")
    end("remove")   # stopped already: nothing left to read
    assert egress.proxy_bytes(31) == 7500


def test_a_restarted_relay_is_counted_from_zero_even_past_the_old_total(relay):
    end("stop")
    relay.running = True
    relay.stats = {"up": 2000, "down": 7000, "since": 200.5}
    end("remove")
    assert egress.proxy_bytes(31) == 5000 + 9000


def test_a_relay_that_does_not_answer_never_blocks_the_removal(relay):
    relay.answers = False
    end("remove")
    assert not relay.running
    assert egress.proxy_bytes(31) == 0
    cmd, kw = next((c, k) for c, k in relay.calls if "exec" in c)
    assert "--max-time" in cmd and kw["timeout"] <= 5


def test_a_shared_db_that_fails_never_blocks_the_removal(relay, monkeypatch, capsys):
    def locked(*a, **k):
        raise db.sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(db, "shared", locked)
    end("remove")
    assert not relay.running
    assert "proxy usage not recorded" in capsys.readouterr().err
