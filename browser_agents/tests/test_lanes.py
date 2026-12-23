"""Parallel reads on the proxy (lanes.py, cli.execute_read) with a stand-in browser-attach: one exit IP per page up to the
cap, `--contexts N` asked of the worker's own browser, pages back in the order asked, a page that needs a human handed
off, and an older version's container lanes still go with their task."""
import json
import sys
import textwrap

import pytest

from browser_agents import cli, lanes, service

FAKE = textwrap.dedent('''
    import json, sys
    args = sys.argv
    n = int(args[args.index("--contexts") + 1]) if "--contexts" in args else 1
    urls = args[args.index("--read") + 1:]
    order = list(reversed(range(len(urls))))   # contexts finish in any order
    for i in order:
        u = urls[i]
        needs = "captcha" if "captcha" in u else None
        print(json.dumps({"page": i + 1, "url": u, "final_url": u, "text": "ok", "needs": needs, "ms": 1,
                          "lane": i % n + 1, "ip": f"10.0.0.{i % n + 1}"}), flush=True)
    print(json.dumps({"end": {"pages": len(urls), "needs": None, "shot": None, "error": None, "ms": 1, "contexts": n,
                              "egress": [f"10.0.0.{k + 1}" for k in range(n)], "argv": args}}), flush=True)
''')


@pytest.fixture
def proxied(tmpdb, tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    monkeypatch.setattr(cli, "DATA", tmp_path)
    monkeypatch.setattr(cli, "notify", lambda *a, **k: None)
    monkeypatch.setattr(lanes, "_free_mb", lambda: 100_000)   # never this machine's free memory: 12 contexts need 3 GB, a busy host gave 10 (22/11)
    fake = tmp_path / "fake_attach.py"
    fake.write_text(FAKE)
    monkeypatch.setattr(cli, "_attach_cmd", lambda con, row, tid, a: [sys.executable, str(fake), row["name"]])
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "lire", ["example.org"])
    tmpdb.execute("update tasks set egress_used='proxy' where id=?", (tid,))
    tmpdb.commit()
    ident = service.ensure_worker(tmpdb, tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone())
    tmpdb.execute("update identities set observed='running'")
    tmpdb.commit()
    return tid, service._get(tmpdb, ident["name"])


def test_one_ip_per_page_up_to_the_cap(proxied, monkeypatch):
    _, ident = proxied
    monkeypatch.setattr(lanes, "_free_mb", lambda: 100_000)
    assert lanes.wanted(ident, ["u"]) == 1
    assert lanes.wanted(ident, ["u"] * 7) == 7
    assert lanes.wanted(ident, ["u"] * 200) == lanes.DEFAULT_LANES
    monkeypatch.setenv("BROWSER_AGENTS_LANES", "200")
    assert lanes.wanted(ident, ["u"] * 200) == 200
    home = dict(ident) | {"proxy": ""}
    assert lanes.wanted(home, ["u"] * 40) == 1           # this machine's IP: one rhythm, no split
    monkeypatch.setattr(lanes, "_free_mb", lambda: 2_600)   # little memory left: fewer contexts, never none
    assert lanes.wanted(ident, ["u"] * 200) == 10
    monkeypatch.setattr(lanes, "_free_mb", lambda: 100)
    assert lanes.wanted(ident, ["u"] * 200) == 1


def test_pages_come_back_in_the_order_asked_with_their_ip(tmpdb, proxied):
    tid, ident = proxied
    urls = [f"https://example.org/p{i}" for i in range(12)]
    pages, end = cli.execute_read(tmpdb, ident, tid, urls, echo=False)
    assert [p["url"] for p in pages] == urls and [p["page"] for p in pages] == list(range(1, 13))
    assert end["lanes"] == 12 and len({p["ip"] for p in pages}) == 12
    ev = json.loads(tmpdb.execute("select message from events where task_id=? and kind='read'", (tid,)).fetchone()[0])
    assert ev["lanes"] == 12 and ev["ips"] == 12 and len(ev["pages"]) == 12 and ev["pages"][0]["ip"] == "10.0.0.1"
    assert lanes.names_of(tmpdb, ident["name"]) == []    # no container per lane any more


def test_home_reads_ask_no_contexts(tmpdb, proxied):
    tid, ident = proxied
    home = dict(ident) | {"proxy": ""}
    pages, end = cli.execute_read(tmpdb, home, tid, [f"https://example.org/p{i}" for i in range(5)], echo=False)
    assert "lanes" not in end and all("ip" not in json.loads(tmpdb.execute(
        "select message from events where kind='read'").fetchone()[0])["pages"][i] for i in range(5))


def test_a_captcha_in_one_context_is_handed_off(tmpdb, proxied):
    tid, ident = proxied
    urls = [f"https://example.org/p{i}" for i in range(6)]
    urls[3] = "https://example.org/captcha"
    pages, end = cli.execute_read(tmpdb, ident, tid, urls, echo=False)
    assert cli.get_task(tmpdb, tid)["status"] == "captcha"


def test_old_container_lanes_go_with_their_task(tmpdb, proxied):
    tid, ident = proxied
    for k in (2, 3):
        service._insert(tmpdb, f"{ident['name']}-l{k}", "", "pro", proxy="residential")
    tmpdb.commit()
    names = lanes.names_of(tmpdb, ident["name"])
    assert len(names) == 2
    service.release_worker(tmpdb, tid)
    assert {r[0] for r in tmpdb.execute("select desired from identities where name in (?,?,?)",
                                        (ident["name"], *names))} == {"deleted"}
