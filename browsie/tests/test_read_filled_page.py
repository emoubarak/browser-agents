"""#35: re-reading the kept page emptied a form already filled (title, price, description, photos). Once something was typed
or uploaded there, a read of its address is refused, with --keep or not. Offline: the CDP page is a stand-in whose `window`
lives as long as its document; the page's own scripts run in headless Chrome at the end."""
import io
import json
import time
from types import SimpleNamespace

import pytest

from browsie import cli, media, service
from browsie.cdp import CDP
from test_wide_table_dom import chrome   # noqa: F401  (the headless Chrome fixture)

SELL = "https://example.com/sell"


class Tab:
    """The kept tab T7: its address, and whether its current document was marked as filled."""
    def __init__(self):
        self.url, self.marked = SELL, False

    def go(self, url):   # a real navigation: a new document, a new `window`
        self.url, self.marked = url, False

    def call(self, method, **p):
        expr = p.get("expression") or ""
        if "__browsie_filled = true" in expr:
            self.marked = True
        return {"result": {"value": self.marked if "__browsie_filled ===" in expr else None}}

    def close(self):
        pass


def kept(tmpdb, tmp_path, monkeypatch):
    """A task with tab T7 kept on the sell form; browser-attach is faked and its commands recorded."""
    monkeypatch.delenv("BROWSIE_AGENT", raising=False)
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set desired='running', observed='running' where name='pro'")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "sell a bike", ["example.com"], shared=True)
    monkeypatch.setattr(service, "TABS_DIR", tmp_path / "tabs")
    (tmp_path / "tabs").mkdir()
    (tmp_path / "tabs" / "pro.json").write_text(json.dumps({"T7": tid}))
    tab, cmds = Tab(), []
    monkeypatch.setattr(media.urllib.request, "urlopen",
                        lambda url, timeout=0: io.BytesIO(json.dumps([{"id": "T7", "type": "page", "url": tab.url}]).encode()))
    monkeypatch.setattr("browsie.cdp.CDP", lambda *a, **k: tab)
    monkeypatch.setattr("browsie.cdp.FEED", None)   # note_gestures sets it: put back after the test
    monkeypatch.setattr(media, "type_text", lambda *a, **k: {"field": "Title"})
    monkeypatch.setattr(media, "choose", lambda *a, **k: {"chose": "Used"})
    monkeypatch.setattr(media, "select_option", lambda *a, **k: {"selected": "Bikes"})
    ident = {"name": "pro", "cdp_port": 9301, "proxy": "", "parent": None}
    monkeypatch.setattr(cli, "_prepare", lambda con, t, *a, **k: (cli.get_task(con, t), ident, SimpleNamespace(close=lambda: None)))

    def run_child(cmd, **kw):
        cmds.append(cmd)
        url = cmd[-1]
        out = [{"page": 1, "url": url, "final_url": url, "text": "Sell your bike", "links": []},
               {"end": {"pages": 1, "needs": None, "error": None, "ms": 5}}]
        return SimpleNamespace(stdout=io.StringIO("".join(json.dumps(r) + "\n" for r in out)), returncode=0, wait=lambda: 0)
    monkeypatch.setattr(cli, "_run_child", run_child)
    return tid, tab, cmds


def read(tid, *urls, keep=True):
    cli.cmd_read(SimpleNamespace(id=tid, urls=list(urls), links=None, pause="6-11", scroll=0, text_chars=100, link_cards=False,
                                 images=False, click=None, page_data=False, cached=0, out=None, keep=keep))


def type_title(tid, text="Bike"):
    cli.cmd_type(SimpleNamespace(id=tid, text=text, field="Title", replace=False))


@pytest.mark.parametrize("keep", [True, False])
@pytest.mark.parametrize("url", [SELL, SELL + "/", SELL + "#photos"])
def test_a_filled_page_is_not_read_again(tmpdb, tmp_path, monkeypatch, keep, url):
    tid, _, cmds = kept(tmpdb, tmp_path, monkeypatch)
    type_title(tid)
    with pytest.raises(SystemExit, match=f"already open and filled.*admin page {tid} --fields"):
        read(tid, url, keep=keep)
    assert cmds == []   # browser-attach never ran: no reload, and the kept tab was not closed


@pytest.mark.parametrize("fill", [
    lambda tid: cli.cmd_select(SimpleNamespace(id=tid, field="Category", option="Bikes")),
    lambda tid: cli.cmd_click(SimpleNamespace(id=tid, label="Used", near=None, final=None, option=True, css=False))])
def test_a_chosen_option_counts_as_filled(tmpdb, tmp_path, monkeypatch, fill):
    tid, _, cmds = kept(tmpdb, tmp_path, monkeypatch)
    fill(tid)
    with pytest.raises(SystemExit, match="already open and filled"):
        read(tid, "https://example.com/other", SELL, keep=False)   # one address among several is enough
    assert cmds == []


def test_the_address_the_page_was_opened_with_counts_after_a_redirect(tmpdb, tmp_path, monkeypatch):
    tid, tab, cmds = kept(tmpdb, tmp_path, monkeypatch)
    read(tid, SELL)
    tab.go(SELL + "/draft-12")   # where the site sent it
    type_title(tid)
    for url in (SELL, SELL + "/draft-12"):
        with pytest.raises(SystemExit, match="already open and filled"):
            read(tid, url)
    assert len(cmds) == 1


def test_reads_that_empty_nothing_still_work(tmpdb, tmp_path, monkeypatch):
    tid, tab, cmds = kept(tmpdb, tmp_path, monkeypatch)
    read(tid, SELL)
    read(tid, SELL)                                   # nothing typed yet
    type_title(tid, "")                               # an empty text only forgets the typed one
    read(tid, SELL)
    type_title(tid)
    read(tid, "https://example.com/help", keep=False)   # another address
    tab.go("https://example.com/results?q=Bike")      # the click led elsewhere: the document filled is gone
    read(tid, SELL)
    assert len(cmds) == 5


@pytest.fixture
def form(chrome, tmp_path):   # noqa: F811
    port, target = chrome
    (tmp_path / "photo.jpg").write_bytes(b"x")
    (tmp_path / "form.html").write_text(
        '<input id="q" type="search"><input id="title"><input id="file" type="file" style="display:none">'
        '<label><input type="checkbox" checked> Pickup only</label><label><input type="radio" name="s"> New</label>')
    c = CDP(port, timeout=20, target=target)
    c.call("Page.enable")
    c.call("DOM.enable")
    c.call("Page.navigate", url=(tmp_path / "form.html").as_uri())
    time.sleep(0.8)
    yield port, target, c, str(tmp_path / "photo.jpg")
    c.close()


def test_the_mark_and_the_attached_files_in_a_real_page(form):
    port, target, c, photo = form
    c.call("Runtime.evaluate", expression="document.getElementById('q').focus()")
    media.mark_filled(port, target, typed=True)
    assert media.filled(port, target) is False        # a search box fills no form
    c.call("Runtime.evaluate", expression="document.getElementById('title').focus()")
    media.mark_filled(port, target, typed=True)
    assert media.filled(port, target) is True
    oid = c.call("Runtime.evaluate", expression="document.getElementById('file')")["result"]["objectId"]
    c.call("DOM.setFileInputFiles", files=[photo], objectId=oid)
    rows = media.fields(port, target)
    assert [r["n"] for r in rows if "n" in r] == [1, 2]   # the numbers `--field "#N"` counts are unchanged
    assert {"tag": "input", "type": "file", "files": ["photo.jpg"]} in rows
    assert [r["ticked"] for r in rows if "ticked" in r] == ["Pickup only"]
    c.call("Page.reload")
    time.sleep(0.8)
    assert media.filled(port, target) is False        # a new document holds nothing of ours
