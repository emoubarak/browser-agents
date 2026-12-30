"""#43: `admin read N URL --keep` loads the page WITHOUT a model and leaves it open, recorded like the page an
`admin jev --keep` step left: `admin click`, `admin type`, `admin page` and `admin upload` act on it."""
import io
import json
import sys
import types
from types import SimpleNamespace

import pytest

from browsie import cli, service

URL = "https://quotes.toscrape.com/"


def make_task(tmpdb):
    service._insert(tmpdb, "pro")
    tid = service.add_task(tmpdb, "pro", "répondre aux commentaires", ["quotes.toscrape.com"])
    tmpdb.commit()
    return tid


def fake_worker(monkeypatch, tid):
    """cli._prepare and cli._run_child faked: the browser-attach command is captured, its one page arrives read."""
    ident = {"name": f"pro-t{tid}", "cdp_port": 9301, "proxy": "", "parent": None}

    def prepare(con, t, urls=None, mode="read", chosen=None):
        return cli.get_task(con, t), ident, SimpleNamespace(close=lambda: None)
    monkeypatch.setattr(cli, "_prepare", prepare)

    class FakeProc:
        stdout = io.StringIO(json.dumps({"page": 1, "url": URL, "final_url": URL, "text": "hello", "links": []}) + "\n"
                             + json.dumps({"end": {"pages": 1, "needs": None, "error": None, "ms": 5}}) + "\n")
        returncode = 0

        def wait(self):
            return 0

    cmds = []

    def run_child(cmd, **kw):
        cmds.append(cmd)
        return FakeProc()
    monkeypatch.setattr(cli, "_run_child", run_child)
    return cmds


def test_read_keep_asks_browser_attach_to_leave_the_page_open(tmpdb, monkeypatch):
    tid = make_task(tmpdb)
    cmds = fake_worker(monkeypatch, tid)
    cli.cmd_read(SimpleNamespace(id=tid, urls=[URL], links=None, pause="6-11", scroll=0, text_chars=100,
                                 link_cards=False, images=False, click=None, page_data=False, cached=0, out=None,
                                 keep=True))
    assert "--keep-open" in cmds[0], "admin read --keep must pass --keep-open to browser-attach (#43)"


def test_read_keep_refuses_several_urls(tmpdb, monkeypatch):
    tid = make_task(tmpdb)
    fake_worker(monkeypatch, tid)
    with pytest.raises(SystemExit, match="--keep"):
        cli.cmd_read(SimpleNamespace(id=tid, urls=[URL, "https://quotes.toscrape.com/page/2"], links=None, pause="6-11",
                                     scroll=0, text_chars=100, link_cards=False, images=False, click=None,
                                     page_data=False, cached=0, out=None, keep=True))


def test_read_keep_is_no_use_with_cached_pages(tmpdb, monkeypatch):
    """--keep needs the live page in the browser: a page served from its kept text has none to leave open."""
    tid = make_task(tmpdb)
    cmds = fake_worker(monkeypatch, tid)
    cli.cmd_read(SimpleNamespace(id=tid, urls=[URL], links=None, pause="6-11", scroll=0, text_chars=100,
                                 link_cards=False, images=False, click=None, page_data=False, cached=10, out=None,
                                 keep=True))
    assert "--keep-open" in cmds[0]


def test_run_read_keeps_the_page_open_when_asked(attach, monkeypatch):
    """browser-attach --read --keep-open: the tab is not closed, goes to the front, and stays recorded under the task
    (data/tabs/<worker>.json), which is what `admin click` / `admin type` look for (`_kept_page`)."""
    calls, closed = [], []
    pkg = types.ModuleType("browser_harness")
    helpers = types.ModuleType("browser_harness.helpers")

    def fake_cdp(method, session_id=None, **kw):
        calls.append(method)
        if method == "Target.createTarget":
            return {"targetId": "T1"}
        if method == "Target.attachToTarget":
            return {"sessionId": "S1"}
        return {}
    helpers.cdp = fake_cdp
    monkeypatch.setitem(sys.modules, "browser_harness", pkg)
    monkeypatch.setitem(sys.modules, "browser_harness.helpers", helpers)
    monkeypatch.setattr(attach, "start_daemon", lambda a: None)
    monkeypatch.setattr(attach, "exit_seen", lambda a: None)
    monkeypatch.setattr(attach, "human_fingerprint", lambda s: None)
    monkeypatch.setattr(attach, "close_own_tab", lambda name, target: closed.append(target))
    monkeypatch.setattr(attach, "read_at", lambda a, session, url, n, rotate=None: (
        {"page": n, "url": url, "final_url": url, "text": "les commentaires", "links": [], "ms": 5}, None))
    a = SimpleNamespace(name="w-t7", cdp="http://127.0.0.1:9301", task=7, read=[URL], front=False, shot=None,
                        contexts=1, keep_open=True, pause=(6.0, 11.0))
    attach.run_read(a)
    assert closed == [], "the read page must stay open for admin click/type (#43)"
    assert "Page.bringToFront" in calls
    tabs = json.loads((attach.TABS_DIR / "w-t7.json").read_text())
    assert tabs.get("T1") == 7   # recorded as the task's kept page, like an `admin jev --keep` step


def test_run_read_still_closes_the_page_without_keep_open(attach, monkeypatch):
    """Without --keep-open the read closes its tab as before: the change only touches --keep."""
    closed = []
    pkg = types.ModuleType("browser_harness")
    helpers = types.ModuleType("browser_harness.helpers")

    def fake_cdp(method, session_id=None, **kw):
        if method == "Target.createTarget":
            return {"targetId": "T2"}
        if method == "Target.attachToTarget":
            return {"sessionId": "S1"}
        return {}
    helpers.cdp = fake_cdp
    monkeypatch.setitem(sys.modules, "browser_harness", pkg)
    monkeypatch.setitem(sys.modules, "browser_harness.helpers", helpers)
    monkeypatch.setattr(attach, "start_daemon", lambda a: None)
    monkeypatch.setattr(attach, "exit_seen", lambda a: None)
    monkeypatch.setattr(attach, "human_fingerprint", lambda s: None)
    monkeypatch.setattr(attach, "close_own_tab", lambda name, target: closed.append(target))
    monkeypatch.setattr(attach, "read_at", lambda a, session, url, n, rotate=None: (
        {"page": n, "url": url, "final_url": url, "text": "les commentaires", "links": [], "ms": 5}, None))
    a = SimpleNamespace(name="w-t7", cdp="http://127.0.0.1:9301", task=7, read=[URL], front=False, shot=None,
                        contexts=1, keep_open=False, pause=(6.0, 11.0))
    attach.run_read(a)
    assert closed == ["T2"]