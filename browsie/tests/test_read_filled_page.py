"""#35: reading the address of a kept page again reloads it, so a filled form came back empty. Once something was typed,
chosen or uploaded in the kept page, `admin read` of that address is refused, and `admin page --fields` says which files
are attached and which boxes are ticked."""
import io
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from browsie import cli, media, service
from test_select_dom import chrome  # noqa: F401  (the headless Chrome fixture)

URL = "https://example.com/listing/new"
SHOWN = URL + "/step-1"   # the site redirected: what the tab shows is not what was asked
OTHER = "https://example.com/rules"


@pytest.fixture
def kept(tmpdb, tmp_path, monkeypatch):
    """A task and its worker, faked: a read "loads" its page in a tab, `kept.tab` is the task's kept one."""
    monkeypatch.delenv("BROWSIE_AGENT", raising=False)
    service._insert(tmpdb, "pro")
    tid = service.add_task(tmpdb, "pro", "sell a desk", ["example.com"])
    tmpdb.commit()
    row = tmpdb.execute("select * from identities where name='pro'").fetchone()
    state = SimpleNamespace(tid=tid, tab="T7", shown=URL, loaded=[])
    monkeypatch.setattr(service, "TABS_DIR", tmp_path / "tabs")
    (tmp_path / "tabs").mkdir()

    def open_tab(tab, shown):
        state.tab, state.shown = tab, shown
        (tmp_path / "tabs" / "pro.json").write_text(json.dumps({tab: tid}))
    state.open_tab = open_tab
    open_tab("T7", URL)
    monkeypatch.setattr(media.urllib.request, "urlopen", lambda url, timeout=0: io.BytesIO(
        json.dumps([{"id": state.tab, "type": "page", "url": state.shown}]).encode()))

    ident = {"name": f"pro-t{tid}", "cdp_port": 9301, "proxy": "", "parent": None}
    monkeypatch.setattr(cli, "_prepare", lambda con, t, urls=None, mode="read", chosen=None:
                        (cli.get_task(con, t), ident, SimpleNamespace(close=lambda: None)))

    def run_child(cmd, **kw):
        url = cmd[-1]
        state.loaded.append(url)
        lines = [{"page": 1, "url": url, "final_url": url, "text": "the form", "links": []},
                 {"end": {"pages": 1, "needs": None, "error": None, "ms": 5}}]
        return SimpleNamespace(stdout=io.StringIO("".join(json.dumps(x) + "\n" for x in lines)), returncode=0,
                               wait=lambda: 0)
    monkeypatch.setattr(cli, "_run_child", run_child)
    # `type`, `select`, `upload` and `click` act on the kept tab; the page itself is faked
    monkeypatch.setattr(cli, "_kept_page", lambda con, t: (cli.get_task(con, t), row, state.tab))
    monkeypatch.setattr(media, "type_text", lambda *a, **k: {"field": "Title"})
    monkeypatch.setattr(media, "select_option", lambda *a, **k: {"selected": "Used"})
    monkeypatch.setattr(media, "share_files", lambda *a: None)
    monkeypatch.setattr(media, "place", lambda *a: Path("/files/photo.jpg"))
    monkeypatch.setattr(media, "upload", lambda *a, **k: {"how": "the page's file input"})
    monkeypatch.setattr(media, "click", lambda *a, **k: {"clicked": "Publish"})
    return state


def read(kept, url=URL, keep=True):
    cli.cmd_read(SimpleNamespace(id=kept.tid, urls=[url], links=None, pause="6-11", scroll=0, text_chars=100,
                                 link_cards=False, images=False, click=None, page_data=False, cached=0, out=None,
                                 keep=keep))


def type_title(kept):
    cli.cmd_type(SimpleNamespace(id=kept.tid, text="Walnut desk", field=None, replace=False))


def upload_photo(kept):
    cli.cmd_upload(SimpleNamespace(id=kept.tid, files=["photo.jpg"], click=None, near=None))


def choose_state(kept):
    cli.cmd_select(SimpleNamespace(id=kept.tid, field="Condition", option="Used", nth=None))


@pytest.mark.parametrize("fill", [type_title, upload_photo, choose_state])
@pytest.mark.parametrize("keep", [True, False])   # without --keep too: any read closes the task's kept page
def test_a_filled_kept_page_is_not_loaded_again(kept, fill, keep):
    read(kept)
    fill(kept)
    with pytest.raises(SystemExit, match=f"admin page {kept.tid} --fields"):
        read(kept, keep=keep)
    assert kept.loaded == [URL]


def test_the_asked_address_is_refused_too_after_a_redirect(kept):
    read(kept)
    kept.open_tab("T7", SHOWN)
    type_title(kept)
    for url in (URL, SHOWN):
        with pytest.raises(SystemExit, match="already open"):
            read(kept, url)
    assert kept.loaded == [URL]


def test_other_reads_still_load(kept):
    read(kept)
    read(kept)   # nothing filled: a reload loses nothing
    type_title(kept)
    read(kept, OTHER, keep=False)   # another address
    kept.open_tab("T8", URL)   # a page loaded since (`admin jev --keep`): not the one that was filled
    read(kept)
    assert kept.loaded == [URL, URL, OTHER, URL]


def test_after_the_final_click_the_address_may_be_read_again(kept, monkeypatch):
    monkeypatch.delenv("BROWSIE_LAUNCHED", raising=False)
    read(kept)
    type_title(kept)
    cli.cmd_click(SimpleNamespace(id=kept.tid, label="Publish", near=None, option=False, final="publish it", css=False))
    read(kept)
    assert kept.loaded == [URL, URL]


FORM = """<!doctype html><meta charset="utf-8"><label>Title <input name="title"></label>
<label>Photos <input type="file" id="photos" multiple></label>
<label><input type="checkbox" checked style="opacity:0"> Pick-up only</label>
<label><input type="checkbox"> Delivery</label>
<label><input type="radio" name="state" checked> Used</label>
<label><input type="radio" name="state"> New</label>"""


def test_page_fields_lists_attached_files_and_ticked_boxes(chrome, tmp_path):   # noqa: F811
    from browsie.cdp import CDP
    port, target = chrome
    (tmp_path / "form.html").write_text(FORM)
    (tmp_path / "desk.jpg").write_bytes(b"x")
    c = CDP(port, timeout=20, target=target)
    try:
        c.call("Page.enable")
        c.call("DOM.enable")
        c.call("Page.navigate", url=(tmp_path / "form.html").as_uri())
        time.sleep(0.8)
        oid = c.call("Runtime.evaluate", expression="document.getElementById('photos')")["result"]["objectId"]
        c.call("DOM.setFileInputFiles", files=[str(tmp_path / "desk.jpg")], objectId=oid)
    finally:
        c.close()
    rows = media.fields(port, target)
    assert [r["n"] for r in rows if "n" in r] == [1]   # the numbering of `type` and `select` does not move
    assert [(r["type"], r["name"], r.get("files") or r.get("checked")) for r in rows if "n" not in r] == [
        ("file", "Photos", ["desk.jpg"]), ("checkbox", "Pick-up only", True), ("radio", "Used", True)]
