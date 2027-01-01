"""« Watch live »: the agent's real gestures (bin/livefeed.py) and the page that shows them (watch.py), without a browser."""
import json
import os
import shutil
import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

from browsie import cdp, db, media, remote, watch
from browsie.runtime import livefeed


def lines(path):
    return [json.loads(x) for x in path.read_text().splitlines()]


def test_a_gesture_is_noted_without_what_is_typed_nor_the_address(tmp_path):
    feed = livefeed.Feed(tmp_path / "live" / "7.jsonl")
    sent = []

    def raw(method, session_id=None, **params):
        sent.append(method)
        return {"sessionId": "S1"} if method == "Target.attachToTarget" else {}

    call = livefeed.wrap(raw, feed)
    call("Target.attachToTarget", targetId="T1", flatten=True)
    call("Page.navigate", session_id="S1", url="https://www.shop.example/reset?token=SECRET")
    call("Input.dispatchMouseEvent", session_id="S1", type="mouseMoved", x=1, y=1)
    call("Input.dispatchMouseEvent", session_id="S1", type="mousePressed", x=40, y=60)
    call("Input.insertText", session_id="S1", text="my password")
    call("Target.closeTarget", targetId="T1")
    seen = lines(tmp_path / "live" / "7.jsonl")
    assert [g["k"] for g in seen] == ["go", "read", "press", "type", "close"]
    assert seen[0]["site"] == "shop.example" and (seen[2]["x"], seen[2]["y"]) == (40, 60)
    assert "SECRET" not in str(seen) and "password" not in str(seen)
    assert len(sent) == 6   # every command still goes out, once


def test_a_long_text_is_one_gesture_and_the_file_stays_small(tmp_path, monkeypatch):
    feed = livefeed.Feed(tmp_path / "1.jsonl")
    for _ in range(50):
        feed.saw("Input.dispatchKeyEvent", {"type": "keyDown", "text": "a"}, "T")
    assert len(lines(tmp_path / "1.jsonl")) == 1
    monkeypatch.setattr(livefeed, "MAX", 200)
    for x in range(40):
        feed.say("press", "T", x=x, y=0)
    assert (tmp_path / "1.jsonl").stat().st_size < 400


def test_a_folder_that_cannot_be_written_never_stops_the_agent(tmp_path):
    (tmp_path / "live").write_text("a file, not a folder")
    livefeed.Feed(tmp_path / "live" / "1.jsonl").say("press", "T", x=1, y=1)


def test_browsies_own_address_check_is_not_a_page_of_the_task():
    assert livefeed.site_of("https://api.ipify.org/?format=json") == "" and livefeed.site_of("about:blank") == ""
    assert livefeed.site_of("http://[abc/") == ""   # the browser refuses it; the gesture is only not noted
    assert livefeed.site_of("http://127.0.0.1:5173/") == "127.0.0.1"   # a site being built on this computer is a page


def test_the_proxys_relay_and_address_check_are_never_shown(tmp_path, monkeypatch):
    feed = livefeed.Feed(tmp_path / "1.jsonl", away=True)
    for url in ("http://127.0.0.1:3128/slot?k=1&port=8001", "https://api.ipify.org/?format=json", "https://a.example/"):
        feed.saw("Page.navigate", {"url": url}, "T")
    assert [g["k"] for g in lines(tmp_path / "1.jsonl")] == ["own", "own", "go"]
    assert "8001" not in (tmp_path / "1.jsonl").read_text()


def test_the_count_of_a_read_is_right_whenever_the_page_is_opened(tmp_path, monkeypatch):
    monkeypatch.setattr(watch, "DATA", tmp_path)
    (tmp_path / "live").mkdir()
    old = time.time() - 60
    rows = [{"t": old, "k": "plan", "tab": None, "n": 9}] + [{"t": old + i, "k": "page", "tab": None} for i in range(4)]
    (tmp_path / "live" / "3.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    for _ in range(2):   # a second look (a phone unlocked) counts the same
        assert watch.Gestures(3).new() == [{"k": "plan", "n": 9, "done": 4}]


def test_gestures_of_a_past_run_are_dropped_by_the_next_one(tmp_path):
    path = tmp_path / "1.jsonl"
    feed = livefeed.Feed(path)
    feed.say("press", "T", x=1, y=1)
    os.utime(path, (time.time() - 1000,) * 2)
    feed.say("press", "T", x=2, y=2)
    assert [g["x"] for g in lines(path)] == [2]


@pytest.mark.parametrize("action,kind", [("live", "text/event-stream"), ("watch", "text/html"), ("", "text/html"), ("keys", "json")])
def test_a_link_opened_after_the_end_says_so(action, kind):
    said = []
    h = SimpleNamespace(_send=lambda code, body, ctype, *a: said.append((code, body, ctype)), _json=lambda code, obj: said.append((code, b"", "json")))
    remote.Handler._gone(h, 4, {"id": 4, "status": "annulee", "detail": "stopped on request"}, action)
    assert said[0][2].startswith(kind) and (action != "live" or b"event: over" in said[0][1])


def test_the_proxied_run_says_so(tmp_path):
    livefeed.Feed(tmp_path / "1.jsonl", away=True).saw("Page.navigate", {"url": "https://a.example/"}, "T")
    assert lines(tmp_path / "1.jsonl")[0]["away"] is True


def test_the_agents_own_page_connection_notes_its_presses(tmp_path, monkeypatch):
    monkeypatch.setattr(cdp, "FEED", livefeed.Feed(tmp_path / "1.jsonl"))
    c = cdp.CDP.__new__(cdp.CDP)
    c.target, c._id = "T9", 0
    c.sock = SimpleNamespace(sendall=lambda b: (_ for _ in ()).throw(OSError("sent")))
    with pytest.raises(OSError, match="sent"):
        c.call("Input.dispatchMouseEvent", type="mousePressed", x=3, y=4)
    assert lines(tmp_path / "1.jsonl")[0]["tab"] == "T9"


def test_a_field_used_without_a_press_says_where_it_is(tmp_path, monkeypatch):
    """`admin type`, `admin select` and `admin upload` press nothing: the ball stayed where the last click had left it."""
    page = SimpleNamespace(target="T9", call=lambda method, **p: {"result": {"value": [840.0, 226.0]}})
    media._show_hand(page, "oid")   # nobody watches this process: nothing is asked of the page
    monkeypatch.setattr(cdp, "FEED", livefeed.Feed(tmp_path / "1.jsonl"))
    media._show_hand(page, "oid")
    media._show_hand(SimpleNamespace(target="T9", call=lambda method, **p: {"result": {"value": None}}), "oid")   # nothing of it shows

    def gone(method, **p):
        raise OSError("the page is changing")
    media._show_hand(SimpleNamespace(target="T9", call=gone), "oid")   # never stops the gesture itself
    assert [(g["k"], g["tab"], g["x"], g["y"]) for g in lines(tmp_path / "1.jsonl")] == [("at", "T9", 840.0, 226.0)]
    src = watch.PAGE_FILE.read_text(encoding="utf-8")
    assert 'g.k === "at"' in src


def test_the_gestures_are_read_as_they_come(tmp_path, monkeypatch):
    monkeypatch.setattr(watch, "DATA", tmp_path)
    path = tmp_path / "live" / "3.jsonl"
    path.parent.mkdir()
    now = time.time()
    path.write_text(json.dumps({"t": now - 900, "k": "press", "tab": "old"}) + "\n" + json.dumps({"t": now, "k": "go", "tab": "T"}) + "\n")
    g = watch.Gestures(3)
    assert [x["tab"] for x in g.new()] == ["T"]   # what is long past is not played again
    with open(path, "a") as f:
        f.write('{"t": %f, "k": "pre' % now)
    assert g.new() == []   # a line being written waits
    with open(path, "a") as f:
        f.write('ss", "tab": "T"}\n')
    assert [x["k"] for x in g.new()] == ["press"]
    path.write_text(json.dumps({"t": now, "k": "close", "tab": "T"}) + "\n")   # the file started again
    assert [x["k"] for x in g.new()] == ["close"]


def test_an_empty_tab_is_never_shown(tmp_path, monkeypatch):
    monkeypatch.setattr(watch, "DATA", tmp_path)
    (tmp_path / "tabs").mkdir()
    (tmp_path / "tabs" / "shop.json").write_text(json.dumps({"A": 5, "B": 5, "C": 6, "gone": 5}))
    pages = [{"id": "A", "type": "page", "url": "about:blank"}, {"id": "B", "type": "page", "url": "https://a.example/"},
             {"id": "C", "type": "page", "url": "https://b.example/"}]

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, *a): return json.dumps(pages).encode()

    monkeypatch.setattr(watch.urllib.request, "urlopen", lambda *a, **k: Reply())
    assert watch.own_tabs("shop", 1, 5) == ["B"]   # neither the empty one, nor another task's, nor a closed one
    pages[1]["url"] = "http://127.0.0.1:3128/slot?k=1&port=8001"
    assert watch.own_tabs("shop", 1, 5) == []
    assert watch.own_tabs("shop", 1, 5, known=["B"]) == ["B"]   # already shown: its last picture stays meanwhile


def test_the_link_is_there_only_while_the_agent_works(tmp_path, monkeypatch):
    monkeypatch.setattr(remote, "TOKENS", tmp_path)
    assert remote.watch_link({"id": 4, "status": "en_cours"}).endswith("/watch")
    for status in ("termine", "login", "en_attente"):
        assert remote.watch_link({"id": 4, "status": status}) is None
    assert remote.watch_link(None) is None


def test_the_page_speaks_plain_english_and_adds_nothing_to_the_site():
    page = watch.PAGE_FILE.read_text(encoding="utf-8")
    assert "Undercover: another internet address, not yours" in page and "pages at once" in page
    assert "prefers-reduced-motion" in page
    src = (watch.PAGE_FILE.parent / "watch.py").read_text(encoding="utf-8")
    assert "Input." not in src   # look only: this page never presses anything


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_pages_script_parses(tmp_path):
    (tmp_path / "w.js").write_text(watch.PAGE_FILE.read_text(encoding="utf-8").rsplit("<script>", 1)[1].split("</script>")[0])
    done = subprocess.run(["node", "--check", str(tmp_path / "w.js")], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_a_deleted_task_takes_its_gestures_with_it():
    from browsie import launcher
    assert any(p.parts[-2:] == ("live", "12.jsonl") for p in launcher._task_files(12))


def test_a_tab_browsie_uses_for_itself_sends_no_picture_until_its_page_answers(tmp_path, monkeypatch):
    """A proxied tab loads the relay's slot and its address check first: neither may reach the page that watches."""
    monkeypatch.setattr(watch, "DATA", tmp_path)
    monkeypatch.setattr(watch, "own_tabs", lambda *a: ["A", "B"])
    monkeypatch.setattr(watch, "_worker", lambda t: "w")
    (tmp_path / "live").mkdir()
    path, now, sent, looks = tmp_path / "live" / "1.jsonl", time.time(), [], []

    class Fake:
        def __init__(self, port, tab, *a):
            self.tab, self.stopped, self.cond, self.size = tab, False, threading.Lock(), (10, 10)
        seq = property(lambda self: len(looks))
        at = property(lambda self: time.time())
        frame = property(lambda self: f"{self.tab}{len(looks)}".encode())
        def stop(self): self.stopped = True

    monkeypatch.setattr(watch, "Snaps", Fake)
    row = {"id": 1, "status": "en_cours", "egress_used": "proxy", "final_click": None, "cdp_port": 1}
    con = SimpleNamespace(execute=lambda *a: SimpleNamespace(fetchone=lambda: row), close=lambda: None)
    monkeypatch.setattr(watch.db, "connect", lambda **k: con)
    path.write_text(json.dumps({"t": now, "k": "own", "tab": "A"}) + "\n")

    def nap(_):
        looks.append(1)
        monkeypatch.setattr(watch, "GAP_MANY", 0)
        if len(looks) == 5:
            assert {t for t, _ in sent} == {"B"}   # A still belongs to Browsie
            with open(path, "a") as f:
                f.write(json.dumps({"t": time.time(), "k": "read", "tab": "A"}) + "\n")
            monkeypatch.setattr(watch, "PAINT_S", 0)
        if len(looks) == 9:
            row["status"] = "termine"
            monkeypatch.setattr(watch, "TABS_S", 0)

    monkeypatch.setattr(watch.time, "sleep", nap)

    def write(raw):
        if raw.startswith(b"event: frame"):
            m = json.loads(raw.split(b"data: ")[1])
            sent.append((m["tab"], m["img"]))

    h = SimpleNamespace(send_response=lambda c: None, send_header=lambda *a: None, end_headers=lambda: None, connection=SimpleNamespace(settimeout=lambda s: None),
                        wfile=SimpleNamespace(write=write, flush=lambda: None))
    watch.stream(h, row)
    assert "A" in {t for t, _ in sent}
    assert len(set(sent)) == len(sent)   # the same picture is never sent twice


def test_a_tab_still_on_browsies_own_page_is_not_photographed(monkeypatch):
    """The task's page is asked, the site takes seconds to answer: until then the tab still shows the address check."""
    urls, shots = ["https://api.ipify.org/?format=json", "http://127.0.0.1:3128/slot?k=1", "about:blank", "https://shop.example/"], []

    class Tab:
        def __init__(self, *a, **k): pass
        def close(self): pass
        def call(self, method, **k):
            if method == "Runtime.evaluate":
                self.url = urls.pop(0) if urls else ""
                if not self.url:
                    raise OSError("closed")
                return {"result": {"value": self.url}}
            if method == "Page.captureScreenshot":
                shots.append(self.url)
                return {"data": ""}
            return {}

    monkeypatch.setattr(watch, "CDP", Tab)
    s = watch.Snaps(1, "A", 0, 50)
    for _ in range(200):
        if s.stopped:
            break
        time.sleep(.01)
    assert shots == ["https://shop.example/"]
