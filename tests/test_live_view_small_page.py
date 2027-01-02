"""#47: jev lays its tab out at 1120 x 780 in a 1920 px window, so a picture of the tab is the whole window with the page in its
top-left corner and blank around it. The live view and the take-over of a draft are told which part of the picture is the page."""
import base64
import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "browsie"))

from browsie import remote, watch

WINDOW, PAGE = (1920, 993), (1120, 780)
PART = [0.5833, 0.7855]   # PAGE over WINDOW


def jpeg(w, h):
    """A JPEG's first frame header: all that is read of it here."""
    return b"\xff\xd8\xff\xc0\x00\x0b\x08" + h.to_bytes(2, "big") + w.to_bytes(2, "big") + b"\x01\x01\x11\x00"


class Tab:
    """A tab jev holds, seen from another connection: laid out at PAGE, pictured with its whole window."""
    def __init__(self, *a, **k):
        self.sock, self._timeout = SimpleNamespace(settimeout=lambda t: None), 20

    def call(self, method, **params):
        if method == "Runtime.evaluate":
            if params["expression"] == "location.href":
                return {"result": {"value": "https://shop.example/"}}
            return {"result": {"value": [*PAGE, 1]}}
        if method == "Page.captureScreenshot":
            return {"data": base64.b64encode(jpeg(*WINDOW)).decode()}
        return {}

    def close(self):
        pass


class Cast(remote.ScreenCast):
    """Chrome's pushed frames without Chrome: one picture of the window, scaled to the live view's largest."""
    def __init__(self, port, target, *a):
        self.port, self.target, self.stopped, self.cond = port, target, False, threading.Condition()
        self.frame, self.seq, self.size = jpeg(1280, 662), 1, WINDOW

    def stop(self):
        self.stopped = True


class LiveViewOfASmallPage(unittest.TestCase):
    def test_a_frame_of_a_tab_smaller_than_its_window_says_where_the_page_is(self):
        row = {"id": 1, "status": "en_cours", "egress_used": "", "final_click": None, "cdp_port": 1}
        con = SimpleNamespace(execute=lambda *a: SimpleNamespace(fetchone=lambda: row), close=lambda: None)
        frames, looks = [], []

        def write(raw):
            if raw.startswith(b"event: frame"):
                frames.append(json.loads(raw.split(b"data: ")[1]))
                row["status"] = "termine"

        def nap(_):
            looks.append(1)
            if len(looks) > 50:
                row["status"] = "termine"

        h = SimpleNamespace(send_response=lambda c: None, send_header=lambda *a: None, end_headers=lambda: None,
                            connection=SimpleNamespace(settimeout=lambda s: None), wfile=SimpleNamespace(write=write, flush=lambda: None))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(watch, "DATA", Path(tmp)), \
                mock.patch.object(watch, "own_tabs", lambda *a: ["A"]), mock.patch.object(watch, "_worker", lambda t: "w"), \
                mock.patch.object(watch.db, "connect", lambda **k: con), mock.patch.object(watch, "TABS_S", 0), \
                mock.patch.object(watch.time, "sleep", nap), mock.patch.object(remote, "ScreenCast", Cast), \
                mock.patch.object(remote, "CDP", Tab):
            watch.stream(h, row)
        self.assertEqual(len(frames), 1)
        self.assertEqual((frames[0]["w"], frames[0]["h"]), PAGE)   # the gestures' pixels are the page's
        self.assertEqual(frames[0].get("part"), PART)

    def test_a_photographed_tab_says_where_the_page_is(self):
        with mock.patch.object(watch, "CDP", Tab):
            snaps = watch.Snaps(1, "A", 0.01, 50)
            end = time.time() + 5
            while not snaps.seq and time.time() < end:
                time.sleep(0.01)
            snaps.stop()
        self.assertEqual(snaps.area, (*PAGE, tuple(PART)))

    def test_the_take_over_of_a_draft_says_where_the_page_is(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(remote, "TOKENS", Path(tmp)), \
                mock.patch.object(remote, "CDP", Tab), mock.patch.object(remote.hands, "mark", lambda tid: None), \
                mock.patch.object(remote, "_task", lambda tid: {"status": "a_valider", "detail": ""}), \
                mock.patch.dict(remote.SESSIONS, clear=True), mock.patch.dict(remote.HOLDERS, clear=True):
            remote.SESSIONS[1] = remote.Session(1, 1, "A", keep=True, status="a_valider")
            server = remote.ThreadingHTTPServer(("127.0.0.1", 0), remote.Handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                url = f"http://127.0.0.1:{server.server_address[1]}/h/1/{remote.token(1)}/shot?w=390&h=700&dpr=2"
                with urllib.request.urlopen(url, timeout=5) as r:
                    part = r.headers.get("X-Part")
            finally:
                server.shutdown()
                server.server_close()
        self.assertEqual(json.loads(part or "null"), PART)


class ThePageOfAWindow(unittest.TestCase):
    def test_a_page_that_fills_its_window_is_not_cropped(self):
        self.assertEqual(remote.page_area([1920, 993, 1], WINDOW), (1920, 993, (1.0, 1.0)))

    def test_a_page_taller_than_its_window_keeps_the_height_seen(self):
        self.assertEqual(remote.page_area([1120, 780, 1], (1366, 681)), (1120, 681, (0.8199, 1.0)))


if __name__ == "__main__":
    unittest.main()
