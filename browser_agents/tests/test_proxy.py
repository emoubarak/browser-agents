"""Profiles on a residential proxy (`admin profile add NAME --proxy residential`): each task copy leaves through its
own provider port, is paced on its own key, never gets the credentials written into the compose file, and copies made
at the same moment never share a port."""
import multiprocessing
import os
import sqlite3
import sys
import time

import pytest

from test_instance import ENGINE, probe


# ---- pacing per exit IP ---------------------------------------------------------------------------------------------

def test_two_exit_ips_do_not_wait_for_each_other(attach):
    attach.EGRESS = "px:19305"
    attach.pace("https://www.leboncoin.fr/a", (0.3, 0.4))
    attach.EGRESS = "px:19306"   # another worker, another IP: its own rhythm
    t0 = time.monotonic()
    attach.pace("https://www.leboncoin.fr/b", (0.3, 0.4))
    assert time.monotonic() - t0 < 0.1
    attach.EGRESS = ""           # this machine's IP keeps its own rhythm too
    t0 = time.monotonic()
    attach.pace("https://www.leboncoin.fr/c", (0.3, 0.4))
    assert time.monotonic() - t0 < 0.1


def test_one_exit_ip_keeps_a_human_pace(attach):
    attach.EGRESS = "px:19305"
    attach.pace("https://www.leboncoin.fr/a", (0.3, 0.4))
    t0 = time.monotonic()
    attach.pace("https://www.leboncoin.fr/b", (0.3, 0.4))
    assert time.monotonic() - t0 >= 0.25
    con = sqlite3.connect(os.environ["BROWSER_AGENTS_SHARED_DB"])
    assert {r[0] for r in con.execute("select domain from site_visits")} == {"leboncoin.fr|px:19305"}


def test_egress_comes_from_the_identity_row(attach, tmp_path, monkeypatch):
    path = tmp_path / "state.db"
    monkeypatch.setenv("BROWSER_AGENTS_DB", str(path))
    con = sqlite3.connect(path)
    con.execute("create table identities (name text primary key, proxy text not null default '')")
    con.executemany("insert into identities values (?, ?)", [("anon-t3", "residential"), ("pro", "")])
    con.commit()
    assert attach.egress_of("anon-t3", "http://127.0.0.1:9305") == "px:19305"
    assert attach.egress_of("pro", "http://127.0.0.1:9302") == ""
    assert attach.egress_of("unknown", "http://127.0.0.1:9309") == ""


def test_both_copies_of_proxy_port_agree(attach):
    from browser_agents import runtime
    for port in (9301, 9305, 9401, 9499):
        assert attach.proxy_port(port) == runtime.proxy_port(port)
        assert 10000 <= runtime.proxy_port(port) <= 20000   # the provider's sticky range


# ---- compose and copies ---------------------------------------------------------------------------------------------

def test_compose_passes_proxy_credentials_by_name_only(tmp_path):
    home = tmp_path / "inst"
    home.mkdir()
    v = probe({"BROWSER_AGENTS_HOME": str(home), "BROWSER_AGENTS_DB": str(tmp_path / "s.db"), "PROXY_PASS": "s3cret-value"}, """
        import json
        from browser_agents import db, runtime
        con = db.connect()
        con.execute("insert into identities (name, cdp_port, novnc_port, created_at, proxy) values ('anon', 9305, 6305, 0, 'residential')")
        con.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('pro', 9302, 6302, 0)")
        con.commit()
        runtime.ComposeDriver().regenerate(con)
        print(json.dumps({"yaml": runtime.WORKERS_FILE.read_text()}))
    """)
    anon, pro = v["yaml"].split("worker-pro:")[0], v["yaml"].split("worker-pro:")[1]
    assert 'PROXY_HOST, PROXY_USER, PROXY_PASS, "PROXY_PORT=19305"' in anon
    assert "PROXY" not in pro and "s3cret-value" not in v["yaml"]


def test_a_task_copy_gets_a_terminal_without_network(tmp_path):
    """Every task copy: a terminal container next to the browser (admin exec), no network, only the relay's socket
    and /files, /work in memory, no credentials. A profile's own browser gets none."""
    home = tmp_path / "inst"
    home.mkdir()
    v = probe({"BROWSER_AGENTS_HOME": str(home), "BROWSER_AGENTS_DB": str(tmp_path / "s.db"), "PROXY_PASS": "s3cret-value"}, """
        import json
        from browser_agents import db, runtime
        con = db.connect()
        con.execute("insert into identities (name, cdp_port, novnc_port, created_at, proxy, parent) values ('ephemere-t7', 9305, 6305, 0, 'residential', 'ephemere')")
        con.execute("insert into identities (name, cdp_port, novnc_port, created_at, proxy, parent) values ('anon-t8', 9306, 6306, 0, 'residential', 'anon')")
        con.execute("insert into identities (name, cdp_port, novnc_port, created_at, parent) values ('pro-t9', 9307, 6307, 0, 'pro')")
        con.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('pro', 9308, 6308, 0)")
        con.commit()
        runtime.ComposeDriver().regenerate(con)
        print(json.dumps({"yaml": runtime.WORKERS_FILE.read_text()}))
    """)
    y = v["yaml"]
    assert "term-ephemere-t7:" in y and "term-anon-t8:" in y and "term-pro-t9:" in y and "term-pro:" not in y
    pro = y.split("  worker-pro:\n")[1].split("\n  term-")[0].split("\n  worker-")[0]
    assert "RELAY_SOCK" not in pro and "/relay" not in pro
    term = y.split("term-ephemere-t7:")[1].split("\n  worker-")[0]
    assert "network_mode: none" in term and "cap_drop: [ALL]" in term and "read_only: true" in term
    assert "/relay:z" in term and "/etc/hosts:ro" in term and "/work:mode=1777" in term and "/home" not in term and "/profile" not in term
    assert "PROXY_HOST" not in term and "PROXY_PASS" not in term and "s3cret-value" not in y
    worker = y.split("worker-ephemere-t7:")[1].split("\n  term-")[0]
    assert "/relay:z" in worker and "RELAY_SOCK=/relay/relay.sock" in worker


def test_a_task_copy_inherits_the_proxy(tmpdb, tmp_path, monkeypatch):
    from browser_agents import service
    monkeypatch.setattr(service, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "anon")
    tmpdb.execute("update identities set proxy='residential' where name='anon'")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "anon", "lire des pages")
    row = service.ensure_worker(tmpdb, tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone())
    assert row["name"] == f"anon-t{tid}" and row["proxy"] == "residential"


def _copy(db_path, profiles, n, q):
    os.environ["BROWSER_AGENTS_DB"] = db_path
    from browser_agents import db, service
    service.PROFILES_DIR = profiles
    service._slot_free = lambda port: (time.sleep(0.05), True)[1]   # the host check takes time: the race window
    con = db.connect()
    task = con.execute("select * from tasks where id=?", (n,)).fetchone()
    q.put(service.ensure_worker(con, task)["cdp_port"])


def test_copies_made_at_the_same_moment_get_distinct_ports(tmp_path, monkeypatch):
    """Four lanes started together (2026-10-08): two pairs of copies got the same port and shared a browser."""
    path = tmp_path / "state.db"
    monkeypatch.setenv("BROWSER_AGENTS_DB", str(path))
    from browser_agents import db, service
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    con = db.connect()
    service._insert(con, "anon")
    con.commit()
    ids = [service.add_task(con, "anon", f"voie {i}") for i in range(4)]
    con.close()
    q = multiprocessing.Queue()
    ps = [multiprocessing.Process(target=_copy, args=(str(path), tmp_path / "profiles", n, q)) for n in ids]
    [p.start() for p in ps]
    [p.join(30) for p in ps]
    ports = [q.get(timeout=5) for _ in ids]
    assert len(set(ports)) == 4, ports


# ---- parallel reads: leased ports and relay slots -------------------------------------------------------------------

def test_leased_ports_are_distinct_machine_wide_and_given_back(attach):
    a = attach.lease_ports(40, "w1:1")
    b = attach.lease_ports(40, "w2:2")
    assert len(set(a) | set(b)) == 80
    assert all(attach.POOL_PORTS[0] <= p <= attach.POOL_PORTS[1] for p in a + b)   # never a worker's own 19xxx port
    attach.release_ports(holder="w1:1", keep=a[0])           # a hand-off keeps its IP
    con = sqlite3.connect(os.environ["BROWSER_AGENTS_SHARED_DB"])
    held = {r[0] for r in con.execute("select port from proxy_ports")}
    assert held == set(b) | {a[0]}


def _free_port(lo=10000, hi=19999):
    import random
    import socket
    while True:
        p = random.randint(lo, hi)
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue


def test_relay_slot_goes_to_its_own_sticky_port(tmp_path):
    """A slot answers 502 until it is given a port, then tunnels to that port with the credentials added."""
    import socket
    import subprocess
    import threading
    up_port, base = _free_port(), _free_port(30000, 39000)
    seen = []
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", up_port))
    srv.listen()

    def upstream():
        c, _ = srv.accept()
        seen.append(c.recv(4096))
        c.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
        c.close()
    threading.Thread(target=upstream, daemon=True).start()
    relay = ENGINE / "worker" / "proxy-relay.py"
    env = dict(os.environ, PROXY_HOST="127.0.0.1", PROXY_PORT="10001", PROXY_USER="u", PROXY_PASS="p",
               PROXY_POOL="2", PROXY_POOL_BASE=str(base))
    proc = subprocess.Popen([sys.executable, str(relay)], env=env, stdout=subprocess.PIPE, text=True)
    try:
        proc.stdout.readline()   # listening
        def ask(port, raw):
            with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
                s.sendall(raw)
                return s.recv(4096)
        assert b"502" in ask(base, b"CONNECT example.org:443 HTTP/1.1\r\nHost: example.org\r\n\r\n")   # no port yet
        # the slot is set through the main port (127.0.0.1:3128 in a worker); here the relay listens on 3128 too,
        # so set it only when that port is ours
        try:
            r = ask(3128, f"GET /slot?k=0&port={up_port} HTTP/1.1\r\n\r\n".encode())
        except OSError:
            pytest.skip("127.0.0.1:3128 is taken on this machine")
        assert b'"port": %d' % up_port in r
        assert b"200" in ask(base, b"CONNECT example.org:443 HTTP/1.1\r\nHost: example.org\r\n\r\n")
        assert seen and b"Proxy-Authorization: Basic" in seen[0] and seen[0].startswith(b"CONNECT example.org:443")
    finally:
        proc.terminate()
        srv.close()


def test_an_ephemeral_task_needs_no_profile_and_is_hidden(tmpdb, monkeypatch):
    from browser_agents import service
    for k, v in (("PROXY_HOST", "gw.example"), ("PROXY_USER", "u"), ("PROXY_PASS", "p")):
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    tid = service.add_task(tmpdb, service.EPHEMERAL, "lire des pages", proxy=True)
    t = tmpdb.execute("select identity, egress from tasks where id=?", (tid,)).fetchone()
    assert (t["identity"], t["egress"]) == (service.EPHEMERAL, "proxy")
    assert service.EPHEMERAL not in [p["name"] for p in service.list_profiles(tmpdb)]
    assert tmpdb.execute("select desired from identities where name=?", (service.EPHEMERAL,)).fetchone()[0] == "stopped"
    assert service.add_task(tmpdb, service.EPHEMERAL, "encore") > tid   # the hidden row is made once
    with pytest.raises(service.Refused):
        service.add_task(tmpdb, service.EPHEMERAL, "x", shared=True)
