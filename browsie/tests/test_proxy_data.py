"""The proxy's data and the exits a site deserves: the relay refuses Chrome's own background traffic (a proxied
worker billed 1,04 MB of Google models for three pages, 2026-12-01), the reconciler sums what every relay counted,
the month's budget sends reads home when it is spent (egress.py), and a site that refuses both exits is not a
worker's job."""
import importlib.util
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from browsie import db, egress, reconciler

ROOT = Path(__file__).resolve().parents[2]


def relay_module():
    """worker/proxy-relay.py, loaded as a module (it has no .py name in the usual import sense)."""
    spec = importlib.util.spec_from_file_location("proxy_relay", ROOT / "worker" / "proxy-relay.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def relay(monkeypatch):
    """worker/proxy-relay.py as a proxied worker sees it (PROXY_PORT set: Chrome is pinned to it)."""
    monkeypatch.setenv("PROXY_PORT", "823")
    monkeypatch.setenv("PROXY_HOST", "gw.example")
    monkeypatch.setenv("PROXY_USER", "u")
    monkeypatch.setenv("PROXY_PASS", "p")
    return relay_module()


def test_the_relay_refuses_chromes_own_traffic_and_not_a_pages_host(relay):
    assert relay.blocked("rr2---sn-25glenez.gvt1.com")          # Chrome's on-device models: 1,04 MB at each start
    assert relay.blocked("www.gstatic.com") and relay.blocked("update.googleapis.com")
    assert not relay.blocked("www.leboncoin.fr") and not relay.blocked("books.toscrape.com")
    assert not relay.blocked("gvt1.com.example")                # a suffix, not a substring: this host is a site


def test_a_worker_on_this_machines_ip_blocks_nothing(monkeypatch):
    monkeypatch.delenv("PROXY_PORT", raising=False)
    r = relay_module()
    assert r.DIRECT and not r.blocked("rr2---sn-25glenez.gvt1.com"), "nothing is billed here, so nothing is refused"


def test_the_reconciler_adds_what_each_relay_counted(tmpdb, monkeypatch):
    monkeypatch.setattr(reconciler, "PROXY_USE_MIN", 0)
    monkeypatch.setattr(reconciler, "_use_seen", 0.0)
    monkeypatch.setattr(reconciler, "engine", lambda: "podman")

    def run(cmd, **kw):
        if "ps" in cmd:
            return SimpleNamespace(stdout="browsie_worker-pro-t1_1\n", returncode=0)
        return SimpleNamespace(stdout='{"up": 1200, "down": 4800, "since": 1}', returncode=0)

    monkeypatch.setattr(reconciler.subprocess, "run", run)
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, proxy, created_at) "
                  "values ('pro-t1', 9399, 7399, 'residential', 0)")
    tmpdb.commit()
    reconciler.proxy_usage_once()
    assert egress.proxy_bytes(31) == 6000
    sh = db.shared()
    assert sh.execute("select worker, up, down from proxy_usage").fetchone()["worker"] == "pro-t1"
    sh.close()


def test_a_second_read_adds_only_the_delta(tmpdb, monkeypatch):
    monkeypatch.setattr(reconciler, "PROXY_USE_MIN", 0)
    monkeypatch.setattr(reconciler, "_use_seen", 0.0)
    monkeypatch.setattr(reconciler, "engine", lambda: "podman")
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, proxy, created_at) "
                  "values ('pro-t1', 9399, 7399, 'residential', 0)")
    tmpdb.commit()
    stats = iter(['{"up": 1000, "down": 1000}', '{"up": 1500, "down": 1500}'])

    def run(cmd, **kw):
        if "ps" in cmd:
            return SimpleNamespace(stdout="x_worker-pro-t1_1\n", returncode=0)
        return SimpleNamespace(stdout=next(stats), returncode=0)

    monkeypatch.setattr(reconciler.subprocess, "run", run)
    reconciler.proxy_usage_once()
    reconciler.proxy_usage_once()
    assert egress.proxy_bytes(31) == 3000, "the relay's counter is cumulative: only the difference is billed"


# ---- which exit a site deserves (exit_rep, learned page by page) -----------------------------------------------

@pytest.fixture
def proxy_env(monkeypatch):
    for k, v in (("PROXY_HOST", "gw.example"), ("PROXY_USER", "u"), ("PROXY_PASS", "p")):
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(egress, "load_env", lambda: None)
    monkeypatch.setattr(egress, "provider_refuses", lambda: "")


def feed(domain, side, n, ok):
    for _ in range(n):
        egress.note_exit(domain, side, ok=ok, refused=not ok)


def task_row(con, goal="lire", sites=("example.com",)):
    tid = con.execute("insert into tasks (id, identity, goal, created_at, updated_at, sites) values (100, 'pro', ?, ?, ?, ?)",
                      (goal, time.time(), time.time(), json.dumps(list(sites)))).lastrowid
    con.commit()
    return con.execute("select * from tasks where id=?", (tid,)).fetchone()


def test_a_site_that_refused_this_pcs_ip_is_read_on_the_proxy(tmpdb, proxy_env):
    feed("data-dome-shop.com", "home", 6, ok=False)
    feed("data-dome-shop.com", "proxy", 6, ok=True)
    choice, why = egress.decide(tmpdb, task_row(tmpdb, sites=["data-dome-shop.com"]), ["https://data-dome-shop.com/"])
    assert choice == "proxy" and "refused this PC's IP" in why


def test_a_site_that_refused_residential_ips_is_read_at_home(tmpdb, proxy_env):
    feed("reddit.com", "proxy", 6, ok=False)
    feed("reddit.com", "home", 6, ok=True)
    choice, why = egress.decide(tmpdb, task_row(tmpdb, sites=["reddit.com"]), ["https://www.reddit.com/r/x/"])
    assert choice == "home" and "refused the residential IPs" in why


def test_a_site_that_refuses_both_is_not_the_workers_job(tmpdb, proxy_env):
    feed("mouser.fr", "home", 6, ok=False)
    feed("mouser.fr", "proxy", 6, ok=False)
    with pytest.raises(Exception) as e:
        egress.decide(tmpdb, task_row(tmpdb, sites=["mouser.fr"]), ["https://mouser.fr/"])
    assert "a browser you control" in str(e.value) and "refused both" in str(e.value)


def test_half_a_window_of_refusals_is_not_enough(tmpdb, proxy_env):
    feed("shop.example", "home", 3, ok=False)
    feed("shop.example", "home", 5, ok=True)
    choice, _ = egress.decide(tmpdb, task_row(tmpdb, sites=["shop.example"]), ["https://shop.example/"])
    assert choice == "proxy", "the prior stands until the evidence is more than a handful of pages"


def test_the_monthly_proxy_budget_sends_reads_home(tmpdb, proxy_env, monkeypatch):
    monkeypatch.setenv("PROXY_BUDGET_GB", "1")
    sh = db.shared()
    sh.execute("insert or replace into proxy_usage_day (day, worker, bytes) values (?,?,?)",
               (time.strftime("%Y-%m-%d"), "pro-t1", 1_400_000_000))
    sh.commit()
    sh.close()
    choice, why = egress.decide(tmpdb, task_row(tmpdb, sites=["books.toscrape.com"]), ["https://books.toscrape.com/"])
    assert choice == "home" and "budget" in why


def test_the_budget_is_a_hard_limit_even_for_a_site_that_refuses_home(tmpdb, proxy_env, monkeypatch):
    monkeypatch.setenv("PROXY_BUDGET_GB", "1")
    sh = db.shared()
    sh.execute("insert or replace into proxy_usage_day (day, worker, bytes) values (?,?,?)",
               (time.strftime("%Y-%m-%d"), "pro-t1", 1_400_000_000))
    sh.commit()
    sh.close()
    feed("data-dome-shop.com", "home", 6, ok=False)
    t = task_row(tmpdb, sites=["data-dome-shop.com"])
    choice, why = egress.decide(tmpdb, t, ["https://data-dome-shop.com/"])
    assert choice == "home" and "budget" in why
    with pytest.raises(egress.Refused, match="budget"):   # always undercover: it stops, it does not go on through this PC's IP
        egress.decide(tmpdb, {**dict(t), "egress": "proxy"}, ["https://data-dome-shop.com/"])


# ---- the residential IPs an identity keeps (lease_ports) ----------------------------------------------------------

def test_the_same_identity_keeps_the_residential_ips_it_leased(attach, monkeypatch):
    monkeypatch.setattr(attach, "POOL_PORTS", (10000, 10060))
    first = attach.lease_ports(3, "pro-t1")
    assert len(set(first)) == 3
    assert set(attach.lease_ports(3, "pro-t1")) == set(first), "the same worker reads the same site from the same IPs for LEASE_S"
    other = attach.lease_ports(2, "pro-t2")
    assert not set(other) & set(first), "two workers of this machine never share one exit IP"
    five = attach.lease_ports(5, "pro-t1")
    assert set(five) >= set(first) and len(five) == 5, "asking for more lanes keeps the ones held and adds fresh ports"


def test_animations_are_killed_only_where_nobody_scores_behaviour(attach):
    js = attach.KILL_ANIMATIONS
    assert "scored.some" in js and "x.com" in js and "linkedin.com" in js
    assert "animation-duration:0s" in js, "else a read waits for every carousel to fade"
