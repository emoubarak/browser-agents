"""Parallel reads close their kept contexts at the same time instead of one after another (browsie#19).

Offline: bin/browser-attach runs against a stand-in CDP browser; freeing a relay slot sleeps a little, as the relay's
slot page does on the worker."""
import importlib.machinery
import json
import importlib.util
import sys
import threading
import time
import types
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def load_attach():
    loader = importlib.machinery.SourceFileLoader("browser_attach_parallel_close", str(ROOT / "bin" / "browser-attach"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def run_read(monkeypatch, tmp_path, urls, handoff=False):
    attach = load_attach()
    monkeypatch.setattr(attach, "TABS_DIR", tmp_path / "tabs")
    monkeypatch.setattr(attach, "GESTURES", None)
    monkeypatch.setattr(attach, "INTERRUPTED", False)
    monkeypatch.setattr(attach, "start_daemon", lambda a: None)
    monkeypatch.setattr(attach, "home_ip", lambda: "198.51.100.1")
    monkeypatch.setattr(attach, "photo_stub", lambda a: None)
    monkeypatch.setattr(attach, "human_fingerprint", lambda session: None)
    monkeypatch.setattr(attach, "block_ads", lambda session, reading=False: None)
    monkeypatch.setattr(attach, "frame_urls", lambda session: [])
    monkeypatch.setattr(attach, "note_exit", lambda *a, **k: None)
    monkeypatch.setattr(attach, "free_mb", lambda: 100_000)
    monkeypatch.setattr(attach, "_set_slot", lambda session, k, port: None)
    monkeypatch.setattr(attach, "_ip_in", lambda session: f"203.0.113.{int(session[1:]) + 1}")
    ports = list(range(10000, 10000 + len(urls)))
    monkeypatch.setattr(attach, "lease_ports", lambda n, holder: ports[:n])
    released = []
    monkeypatch.setattr(attach, "release_ports", lambda ports=(), holder=None, keep=None: released.append((list(ports), holder, keep)))

    active = {"now": 0, "max": 0}
    lock = threading.Lock()
    freed, closed, disposed = [], [], []

    def free_slot(session, k):
        with lock:
            active["now"] += 1
            active["max"] = max(active["max"], active["now"])
            freed.append((session, k))
        time.sleep(0.15)
        with lock:
            active["now"] -= 1
    monkeypatch.setattr(attach, "_free_slot", free_slot)

    calls = []

    def cdp(method, **kw):
        calls.append((method, kw))
        if method == "Target.getBrowserContexts":
            return {"browserContextIds": []}
        if method == "Target.getTargets":
            return {"targetInfos": []}
        if method == "Target.createBrowserContext":
            k = int(kw["proxyServer"].rsplit(":", 1)[1]) - attach.POOL_BASE
            return {"browserContextId": f"C{k}"}
        if method == "Target.createTarget":
            k = kw["browserContextId"][1:]
            return {"targetId": f"T{k}"}
        if method == "Target.attachToTarget":
            return {"sessionId": "S" + kw["targetId"][1:]}
        if method == "Target.closeTarget":
            closed.append(kw["targetId"])
            return {}
        if method == "Target.disposeBrowserContext":
            disposed.append(kw["browserContextId"])
            return {}
        return {}
    helpers = types.ModuleType("browser_harness.helpers")
    helpers.cdp = cdp
    pkg = types.ModuleType("browser_harness")
    pkg.helpers = helpers
    monkeypatch.setitem(sys.modules, "browser_harness", pkg)
    monkeypatch.setitem(sys.modules, "browser_harness.helpers", helpers)

    def read_at(a, session, url, n, egress=None, rotate=None):
        rec = {"page": n, "url": url, "final_url": url, "text": "ok", "empty": False}
        needs = "login" if handoff and n == 1 else None
        return rec, needs
    monkeypatch.setattr(attach, "read_at", read_at)

    a = SimpleNamespace(name="w", contexts=len(urls), read=list(urls), shot=None, front=False, task=1)
    attach.run_read_contexts(a)
    return SimpleNamespace(attach=attach, active=active, freed=freed, closed=closed, disposed=disposed,
                           released=released, calls=calls, tmp_path=tmp_path)


def test_kept_contexts_are_closed_in_parallel(monkeypatch, tmp_path):
    urls = [f"https://example.org/p{i}" for i in range(4)]
    done = run_read(monkeypatch, tmp_path, urls)
    assert sorted(done.closed) == [f"T{i}" for i in range(4)]
    assert not done.disposed and len(done.freed) == 4
    assert done.active["max"] >= 2, "kept contexts were not closed in parallel"


def test_a_hand_off_tab_is_still_left_open(monkeypatch, tmp_path):
    done = run_read(monkeypatch, tmp_path, ["https://example.org/login"], handoff=True)
    assert not done.freed and not done.closed and not done.disposed
    owned = json.loads((done.tmp_path / "tabs" / "w.json").read_text())
    assert owned == {"T0": 1}
