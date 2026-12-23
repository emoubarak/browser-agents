"""Connection cuts (net.py): an error during an outage is never taken for the site's answer, the work waits for the
connection and goes on; a run an outage broke is relaunched. No network: the probe is faked or pointed at a local port."""
import json
import socket
import time

import pytest

from browser_agents import cli, db, egress, launcher, net, service
from test_lifecycle import Proc, profile, proxy_env, quiet_host, task   # noqa: F401  (fixtures)

REAL_PROBE = net.probe   # taken at import, before the autouse fixture fakes it
TIMEOUT = "_IPCResponseTimeout: Page.navigate timed out after 15s waiting for the daemon"   # measured on a dead box


@pytest.fixture
def offline(monkeypatch):
    """The machine is offline until `back()`; wait_online returns at once (seconds faked)."""
    state = {"up": False, "waits": 0}
    monkeypatch.setattr(net, "probe", lambda timeout=2.5: state["up"])
    net._cache.update(at=0.0, up=True)

    def wait(max_s=net.WAIT_S, step=5.0):
        state["waits"] += 1
        return 12.0 if state.get("comes_back") and (state.update(up=True) or True) else None
    monkeypatch.setattr(net, "wait_online", wait)
    return state


def test_the_probe_sees_a_local_port_come_and_go(monkeypatch, tmp_path):
    from browser_agents import runtime
    monkeypatch.setattr(net, "probe", net.probe.__wrapped__ if hasattr(net.probe, "__wrapped__") else REAL_PROBE)
    monkeypatch.setattr(net, "_state_file", lambda: tmp_path / "net.json")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    monkeypatch.setenv("NET_PROBE", f"127.0.0.1:{port}")
    monkeypatch.setenv("NET_PROBE_DNS", "")
    net._cache.update(at=0.0, up=True)
    assert net.online(0) is False and net.state()["down_since"]   # nothing listens: down, recorded
    s.listen()
    assert net.online(0) is True
    st = net.state()
    assert st["down_since"] is None and len(st["outages"]) == 1
    a, b = st["outages"][0]
    assert net.overlapped(a - 10, a + 1) and not net.overlapped(b + 5, b + 10)
    s.close()


def test_a_dead_box_timeout_is_an_outage_only_when_the_probe_fails(offline):
    assert net.outage(TIMEOUT)
    offline["up"] = True
    assert not net.outage(TIMEOUT)   # online: a slow site, the ordinary path
    assert not net.outage("the page says no")


def test_a_read_cut_by_an_outage_waits_and_reads_the_rest_again(tmpdb, profile, monkeypatch, offline):
    offline["comes_back"] = True
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"]))
    ident = service.ensure_worker(tmpdb, t)
    urls = ["https://books.toscrape.com/a", "https://books.toscrape.com/b"]
    calls = []

    def child(cmd, **kw):
        asked = cmd[cmd.index("--read") + 1:]
        calls.append(asked)
        if len(calls) == 1:   # a was read, then the connection went
            return Proc([{"page": 1, "url": urls[0], "text": "A"}, {"page": 2, "url": urls[1], "error": TIMEOUT},
                         {"end": {"pages": 2}}])
        return Proc([{"page": 1, "url": asked[0], "text": "B"}, {"end": {"pages": 1}}])
    monkeypatch.setattr(cli, "_run_child", child)
    monkeypatch.setattr(cli, "_handoff", lambda *a: pytest.fail("no hand-off during an outage"))
    pages, end = cli.execute_read(tmpdb, ident, t["id"], urls, echo=False)
    assert calls == [urls, [urls[1]]]   # only the unread page again
    assert [p.get("text") for p in pages] == ["A", "B"] and not end.get("error")
    notes = [m for (m,) in tmpdb.execute("select message from events where task_id=? and kind='note'", (t["id"],))]
    assert any(m.startswith("Internet outage during the read") for m in notes)
    assert any(m.startswith("Connection back after 12 s") for m in notes)


def test_an_outage_never_sends_a_proxied_task_home_nor_marks_the_proxy(tmpdb, profile, proxy_env, monkeypatch, offline):
    """Offline + proxy: the relay answers 502, Chrome says TUNNEL_CONNECTION_FAILED. Before: the auto task went home and
    the provider was marked failing for every task."""
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["github.com"]))
    ident = service.ensure_worker(tmpdb, t)
    assert ident["proxy"]
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: Proc([
        {"page": 1, "url": "https://github.com/a", "error": "RuntimeError: net::ERR_TUNNEL_CONNECTION_FAILED"},
        {"end": {"pages": 1}}]))
    pages, end = cli.execute_read(tmpdb, ident, t["id"], ["https://github.com/a"], echo=False)
    assert end["offline"] and end["error"].startswith("INTERNET OUTAGE") and "switched" not in end
    assert cli.get_task(tmpdb, t["id"])["egress_used"] == "proxy"
    from browser_agents import runtime
    assert not (runtime.DATA / "proxy-probe.json").exists()


def test_a_step_that_sees_a_block_while_offline_hands_nothing_off(tmpdb, profile, monkeypatch, offline):
    """The decision model looking at Chrome's error page may say `blocked`: no hand-off, no 2 h pause of the site."""
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"], egress="home"))
    ident = service.ensure_worker(tmpdb, t)

    class Done:
        def communicate(self):
            return json.dumps({"status": "done", "url": "https://books.toscrape.com/", "actions": [], "needs": "blocked",
                               "text": ""}), ""
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: Done())
    monkeypatch.setattr(cli, "_handoff", lambda *a: pytest.fail("no hand-off during an outage"))
    out = cli.execute_step(tmpdb, ident, t["id"], "https://books.toscrape.com/", "lire")
    assert out["offline"] and out["needs"] is None
    assert not service.cooldown_left(tmpdb, "https://books.toscrape.com/")[0]
    assert cli.get_task(tmpdb, t["id"])["status"] == "en_cours" or cli.get_task(tmpdb, t["id"])["status"] == "en_attente"


def test_online_errors_keep_their_old_path(tmpdb, profile, monkeypatch, offline):
    offline["up"] = True   # a slow site with the connection fine: no wait, no retry
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"], egress="home"))
    ident = service.ensure_worker(tmpdb, t)
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: Proc([
        {"page": 1, "url": "https://books.toscrape.com/a", "error": TIMEOUT}, {"end": {"pages": 1}}]))
    pages, end = cli.execute_read(tmpdb, ident, t["id"], ["https://books.toscrape.com/a"], echo=False)
    assert offline["waits"] == 0 and not end.get("offline") and pages[0]["error"] == TIMEOUT


def test_a_run_an_outage_broke_is_relaunched_as_a_followup(tmpdb, profile, monkeypatch, tmp_path):
    t = task(tmpdb, ["toscrape.com"], status="en_cours")
    now = time.time()
    net._state_file().write_text(json.dumps({"down_since": None, "outages": [[now - 50, now - 20]]}))
    assert not launcher._relaunch_after_outage(tmpdb, t["id"], now - 100, ok=True)   # waited out a short cut, ended fine
    for k in range(launcher.OUTAGE_RELAUNCHES):
        assert launcher._relaunch_after_outage(tmpdb, t["id"], now - 100)
        tmpdb.execute("update tasks set launch='erreur', followup='' where id=?", (t["id"],))
    assert not launcher._relaunch_after_outage(tmpdb, t["id"], now - 100)   # capped: an ordinary error
    assert not launcher._relaunch_after_outage(tmpdb, t["id"], now - 10)    # no outage in that window
    tmpdb.execute("delete from events where kind='launch'")
    assert launcher._relaunch_after_outage(tmpdb, t["id"], now - 100)
    row = cli.get_task(tmpdb, t["id"])
    assert row["launch"] == "demandee" and "internet connection" in row["followup"]


def test_nothing_starts_while_offline(tmpdb, profile, monkeypatch, offline):
    t = task(tmpdb, ["toscrape.com"])
    tmpdb.execute("update tasks set launch='demandee', launch_engine='sonnet' where id=?", (t["id"],))
    tmpdb.commit()
    monkeypatch.setattr(launcher, "_start", lambda tid: pytest.fail("started while offline"))
    assert launcher.tick(tmpdb) == []
    offline["up"] = True
    net._cache.update(at=0.0)
    started = []
    monkeypatch.setattr(launcher, "_start", lambda tid: started.append(tid))
    assert launcher.tick(tmpdb) == [t["id"]]


def test_a_connection_that_keeps_dropping_is_never_the_sites_answer(tmpdb, profile, proxy_env, monkeypatch, offline):
    """Review 2026-10-15: after 3 retries the guard fell through to the proxy branch (provider marked failing, task sent
    home). Every wait sees a short up-blip, every read fails offline again."""
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["github.com"]))
    ident = service.ensure_worker(tmpdb, t)

    def blip(max_s=net.WAIT_S, step=5.0):
        offline["waits"] += 1
        return 1.0   # « back », and down again at the next probe
    monkeypatch.setattr(net, "wait_online", blip)
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: Proc([
        {"page": 1, "url": "https://github.com/a", "error": "RuntimeError: net::ERR_PROXY_CONNECTION_FAILED"}, {"end": {"pages": 1}}]))
    pages, end = cli.execute_read(tmpdb, ident, t["id"], ["https://github.com/a"], echo=False)
    assert end["offline"] and offline["waits"] == 3
    assert cli.get_task(tmpdb, t["id"])["egress_used"] == "proxy"
    from browser_agents import runtime
    assert not (runtime.DATA / "proxy-probe.json").exists()
    assert tmpdb.execute("select 1 from events where message like 'Internet outage: gave up%'").fetchone()


def test_a_cut_over_before_the_check_still_counts(tmpdb, profile, monkeypatch, offline):
    """Online again when the read ends, but the reconciler recorded an outage meanwhile: the pages are read again."""
    offline["up"] = True
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"], egress="home"))
    ident = service.ensure_worker(tmpdb, t)
    calls = []

    def child(cmd, **kw):
        calls.append(1)
        if len(calls) == 1:
            now = time.time()
            net._state_file().write_text(json.dumps({"down_since": None, "outages": [[now, now + 1]]}))
            return Proc([{"page": 1, "url": "https://books.toscrape.com/a", "error": TIMEOUT}, {"end": {"pages": 1}}])
        return Proc([{"page": 1, "url": "https://books.toscrape.com/a", "text": "A"}, {"end": {"pages": 1}}])
    monkeypatch.setattr(cli, "_run_child", child)
    monkeypatch.setattr(net, "wait_online", lambda max_s=0, step=0: 0.0)
    pages, end = cli.execute_read(tmpdb, ident, t["id"], ["https://books.toscrape.com/a"], echo=False)
    assert len(calls) == 2 and pages[0]["text"] == "A" and pages[0]["page"] == 1


def test_a_step_that_already_acted_is_never_redone(tmpdb, profile, monkeypatch, offline):
    offline["comes_back"] = True
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"], egress="home"))
    ident = service.ensure_worker(tmpdb, t)
    runs = []

    class Done:
        def communicate(self):
            runs.append(1)
            return json.dumps({"status": "error", "url": None, "actions": ["typed: bonjour"], "needs": None, "text": "",
                               "error": TIMEOUT}), ""
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: Done())
    out = cli.execute_step(tmpdb, ident, t["id"], "https://books.toscrape.com/", "écrire")
    assert out["offline"] and runs == [1] and offline["waits"] == 0


def test_the_autopilot_stops_waiting_on_a_dead_model(monkeypatch, offline):
    from browser_agents import autopilot
    from browser_agents.brain import BrainError
    monkeypatch.setattr(net, "wait_online", lambda max_s=0, step=0: 1.0)   # blips: back, and dead again
    asked = []

    def decide(ctx, refusal):
        asked.append(1)
        raise BrainError("APIConnectionError")
    st = autopilot.State(goal="lire", sites=["toscrape.com"])
    h = autopilot.Hooks(decide=decide, read=None, step=None, status=lambda: "en_cours", a_valider=None, propose=None,
                        event=lambda *a: None, emit=lambda *a: None)
    out = autopilot.run(st, h)
    assert out["run"] == "offline" and len(asked) == 4 and out["decisions"] == 0


def test_a_dns_failure_is_a_false_not_a_traceback(monkeypatch, capsys):
    import socket as sk
    monkeypatch.setattr(sk, "getaddrinfo", lambda *a: (_ for _ in ()).throw(sk.gaierror("no name")))
    assert net._dns("x.invalid", 1.0) is False
    assert "Traceback" not in capsys.readouterr().err
