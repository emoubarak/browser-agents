"""`admin page N --text [--links] [--scroll]` (#37): the kept page's text and links are read back as it stands, without
reloading it (a filter, a tab or a sort set by `admin click` stays), in the same format `admin read` gives. Offline:
the CDP page is a stand-in that answers the reads and records every evaluate."""
import json
from types import SimpleNamespace

import pytest

from browser_agents import cli, media, service


class Answer:
    def __init__(self, body):
        self.body = json.dumps(body).encode()

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def kept_task(tmpdb, tmp_path, monkeypatch):
    """A task whose `admin jev --keep` step left tab T7 open in the profile's own browser."""
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set desired='running', observed='running' where name='pro'")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "veille", ["tiktok.com"], shared=True)
    monkeypatch.setattr(service, "TABS_DIR", tmp_path / "tabs")
    (tmp_path / "tabs").mkdir()
    (tmp_path / "tabs" / "pro.json").write_text(json.dumps({"T7": tid}))
    pages = [{"id": "T7", "type": "page"}]
    monkeypatch.setattr(media.urllib.request, "urlopen", lambda url, timeout=0: Answer(pages))
    port = tmpdb.execute("select cdp_port from identities where name='pro'").fetchone()[0]
    return tid, port


class FakeCDPPage:
    """Answers the reads of media.page_read with `value`; records every evaluated expression."""
    def __init__(self, value):
        self.value, self.expressions = value, []

    def call(self, method, **p):
        if method == "Runtime.evaluate":
            expr = p["expression"]
            self.expressions.append(expr)
            js = media.attach_js()
            if expr == js.SCROLL_JS:
                return {"result": {"value": None}}
            if expr.startswith(js.PAGE_READ):
                return {"result": {"value": self.value}}
            return {"result": {"value": ""}}   # location.href, document.title, the dialog probe: nothing
        return {}

    def close(self):
        pass


def read_value(links=None):
    return {"url": "https://www.tiktok.com/tiktokstudio/inspiration?Region=FR", "title": "Inspirations",
            "text": "Vidéo famille France\nTitre A\nTitre B", "links": links, "images": []}


def test_page_text_reads_the_kept_page_without_reloading_it(tmpdb, tmp_path, monkeypatch, capsys):
    """#37: with the filters of the reproduction (France / Famille et relations), `admin page N --text` gives the
    filtered list's titles, the page never navigates: what `admin click` set stays."""
    tid, port = kept_task(tmpdb, tmp_path, monkeypatch)
    page = FakeCDPPage(read_value())
    monkeypatch.setattr("browser_agents.cdp.CDP", lambda *a, **k: page)
    cli.cmd_page(SimpleNamespace(id=tid, field=None, text_chars=4000, fields=False,
                                 text=True, links=None, scroll=0))
    out = json.loads(capsys.readouterr().out)
    assert out["text"] == "Vidéo famille France\nTitre A\nTitre B"
    assert out["url"].endswith("?Region=FR") and out["title"] == "Inspirations"
    assert "links" not in out   # no --links: no links asked, none returned (the format of `admin read`)
    joined = " ".join(page.expressions)
    assert "location.reload" not in joined and "Page.navigate" not in joined   # never reloaded
    assert page.expressions[-1].startswith(media.attach_js().PAGE_READ)   # the very extraction of `admin read`


def test_page_text_caps_the_text_and_counts_it(tmpdb, tmp_path, monkeypatch, capsys):
    tid, port = kept_task(tmpdb, tmp_path, monkeypatch)
    page = FakeCDPPage(read_value())
    monkeypatch.setattr("browser_agents.cdp.CDP", lambda *a, **k: page)
    cli.cmd_page(SimpleNamespace(id=tid, field=None, text_chars=5, fields=False, text=True, links=None, scroll=0))
    out = json.loads(capsys.readouterr().out)
    assert out["text"] == "Vidéo" and out["chars"] == len("Vidéo famille France\nTitre A\nTitre B")


def test_page_links_have_the_same_shape_and_caps_as_admin_read(tmpdb, tmp_path, monkeypatch, capsys):
    """`--links` gives [{u, t}] like `admin read`; without a regex only the main region's links, capped at 60 (#37)."""
    tid, port = kept_task(tmpdb, tmp_path, monkeypatch)
    links = [{"u": f"https://www.tiktok.com/@vid/{i}", "t": f"Vidéo {i}"} for i in range(70)]
    page = FakeCDPPage(read_value(links))
    monkeypatch.setattr("browser_agents.cdp.CDP", lambda *a, **k: page)
    cli.cmd_page(SimpleNamespace(id=tid, field=None, text_chars=4000, fields=False, text=True, links="", scroll=0))
    out = json.loads(capsys.readouterr().out)
    assert len(out["links"]) == 60 and out["links"][0] == {"u": links[0]["u"], "t": links[0]["t"]}
    # the regex is passed to the page's own extraction, unchanged
    cli.cmd_page(SimpleNamespace(id=tid, field=None, text_chars=4000, fields=False, text=True, links="/@vid/", scroll=0))


def test_an_invalid_links_regex_is_refused(tmpdb, tmp_path, monkeypatch):
    tid, port = kept_task(tmpdb, tmp_path, monkeypatch)
    monkeypatch.setattr("browser_agents.cdp.CDP", lambda *a, **k: FakeCDPPage(read_value()))
    with pytest.raises(SystemExit, match="invalid regex"):
        cli.cmd_page(SimpleNamespace(id=tid, field=None, text_chars=4000, fields=False, text=True, links="([", scroll=0))


def test_scroll_scrolls_the_window_and_the_inner_frame_before_reading(tmpdb, tmp_path, monkeypatch, capsys):
    """`--scroll K` scrolls K times (window and largest inner scroller alike, #17) before reading, then reads once."""
    tid, port = kept_task(tmpdb, tmp_path, monkeypatch)
    page = FakeCDPPage(read_value())
    monkeypatch.setattr("browser_agents.cdp.CDP", lambda *a, **k: page)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)
    cli.cmd_page(SimpleNamespace(id=tid, field=None, text_chars=4000, fields=False, text=True, links=None, scroll=2))
    json.loads(capsys.readouterr().out)
    scroll_js = media.attach_js().SCROLL_JS
    assert page.expressions.count(scroll_js) == 2
    assert page.expressions[-1].startswith(media.attach_js().PAGE_READ)


def test_the_page_command_without_text_still_reads_only_the_field_and_the_dialog(tmpdb, tmp_path, monkeypatch, capsys):
    """No --text: unchanged behaviour (URL, field, dialog) — the composer check of `a_valider` stays as it was."""
    tid, port = kept_task(tmpdb, tmp_path, monkeypatch)
    page = FakeCDPPage(read_value())   # its answer is ignored: no --fields, no --text
    monkeypatch.setattr("browser_agents.cdp.CDP", lambda *a, **k: page)
    cli.cmd_page(SimpleNamespace(id=tid, field=None, text_chars=4000, fields=False, text=False, links=None, scroll=0))
    out = json.loads(capsys.readouterr().out)
    assert set(out) <= {"url", "title", "field", "dialog", "typed_present"}