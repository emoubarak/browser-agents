"""Offline tests: no browser, no network, a throw-away state DB per test (BROWSIE_DB)."""
import importlib.machinery
import importlib.util
import os
import tempfile
from pathlib import Path

import pytest

# Pin the instance for the whole suite (#112): any clone folder name must give the same result, whatever the
# folder the repo lives in. Hard assignment, not setdefault: a stray BROWSIE_INSTANCE in the environment
# must not change the suite either.
os.environ["BROWSIE_INSTANCE"] = "browsie"

ROOT = Path(__file__).resolve().parents[2]


def _migrated() -> str:
    """The config of an instance migrated from the former built-in models (test_engines covers the unconfigured case)."""
    from browsie import migrate_engines as m
    return m.block({"autopilot": m.BRAIN, "read": m.READ["api"], "translate": ",".join([m.LOCAL_TRANSLATE, m.TRANSLATE,
                    m.TRANSLATE_FALLBACK]), "click": m.CLICK, "image": m.IMAGE, "run": m.RUN, "resume": m.RESUME}, {})


MIGRATED = _migrated()
# also for the tests that undo their fixtures: never this machine's config.toml
_session_config = Path(tempfile.mkdtemp(prefix="browsie-test-config-")) / "config.toml"
_session_config.write_text(MIGRATED)
os.environ["BROWSIE_CONFIG"] = str(_session_config)


@pytest.fixture(autouse=True)
def never_signal_the_session(monkeypatch):
    """Filet de sécurité de toute la suite : un faux processus (pid 0 ou 1) ne doit jamais atteindre un vrai signal.
    os.killpg(1) = kill(-1) et os.kill(-n) visent toute la session ; la nuit du 17/11/2026, un test au pid factice 1
    a tué trois fois tous les processus de the user. Ici ces appels lèvent une erreur au lieu de partir."""
    real_kill, real_killpg = os.kill, os.killpg

    def kill(pid, sig):
        if pid <= 0:
            raise AssertionError(f"os.kill({pid}, {sig}) viserait un groupe ou toute la session : refusé dans les tests")
        return real_kill(pid, sig)

    def killpg(pgid, sig):
        if pgid <= 1:
            raise AssertionError(f"os.killpg({pgid}, {sig}) viserait toute la session : refusé dans les tests")
        return real_killpg(pgid, sig)

    monkeypatch.setattr(os, "kill", kill)
    monkeypatch.setattr(os, "killpg", killpg)


@pytest.fixture(autouse=True)
def online_machine(monkeypatch, tmp_path):
    """The connectivity probe (net.py) never touches the network: online, unless a test says otherwise; its outages
    go to the test's own file, never to the instance's data/net.json (a launcher test once wrote a fake outage there)."""
    from browsie import net
    monkeypatch.setattr(net, "probe", lambda timeout=2.5: True)
    monkeypatch.setattr(net, "_state_file", lambda: tmp_path / "net.json")
    net._cache.update(at=0.0, up=True)


@pytest.fixture(autouse=True)
def screen_passwords_of_the_test(monkeypatch, tmp_path_factory):
    """`regenerate` deletes the screen password of every browser that is not in its database. On a test's empty database that was every
    real one of this machine (data/neko): each run of the suite cut the take-over links from their browsers (2027-01-02)."""
    from browsie import runtime
    monkeypatch.setattr(runtime, "DATA", tmp_path_factory.mktemp("data"))


@pytest.fixture(autouse=True)
def no_browser_warmed(monkeypatch):
    """A run starts its browser in a process of its own (launcher.warm): never a real one in a test."""
    from browsie import launcher
    monkeypatch.setattr(launcher, "warm", lambda t: None)


@pytest.fixture(autouse=True)
def no_translation_by_default(monkeypatch):
    """The take-over page's translator (translate.py) never starts in a test unless the test asks for it: no CDP connection,
    no OpenRouter key read, no model call."""
    from browsie import translate
    monkeypatch.setattr(translate, "available", lambda: "tests: translation off")


@pytest.fixture(autouse=True)
def isolated_shared(tmp_path, monkeypatch):
    """Never the real machine-wide pauses and pacing (~/.local/share/browsie): every test gets its own."""
    monkeypatch.setenv("BROWSIE_SHARED_DB", str(tmp_path / "shared.db"))
    # nor the real passwords file: test_mail_code.py left made-up x.com passwords in it at every run (seen 12/12/2026)
    monkeypatch.setenv("BROWSIE_CREDENTIALS", str(tmp_path / "credentials.json"))
    monkeypatch.setenv("BROWSER_LANG", "fr-FR")   # never this machine's locale: the translator and the browsers speak French in the suite
    from browsie import egress
    monkeypatch.setattr(egress, "provider_refuses", lambda: "")   # never probe the real proxy provider
    for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "NTFY_URL"):   # set empty: load_env() never fills them from .env
        monkeypatch.setenv(k, "")
    # never this machine's .env either: a test that passes here must pass on a fresh copy (the private instance tests
    # every engine commit on one before adopting it, tools/private-instance/update-engine)
    from browsie import runtime
    monkeypatch.setattr(runtime, "ENV_FILE", tmp_path / "no.env")
    monkeypatch.setattr(runtime, "_bypass_ours", None)
    config = tmp_path / "instance-config.toml"
    config.write_text(MIGRATED)
    monkeypatch.setenv("BROWSIE_CONFIG", str(config))
    # nor this machine's RTX arbiter (bin/egpu, launcher.egpu_usage): its state folder is EGPU_RUN, and a test that
    # launches the « local » engine with a fake harness must not fail because a real LoRA run holds the GPU on the
    # host (browsie#81). Every test gets its own, empty folder: local_dispo() answers as if nothing were reserved.
    monkeypatch.setenv("EGPU_RUN", str(tmp_path / "egpu"))
    # nor this machine's free memory at this very moment: lanes.wanted() caps a proxy read by it, so a test that
    # asks for 12 lanes went red when the host was busy (same trap as #81); a test wanting less says so itself.
    from browsie import lanes
    monkeypatch.setattr(lanes, "_free_mb", lambda: 100_000)
    # nor this machine's remembered exit zone and Chrome versions (SHARED): a test that passes here must pass on a fresh copy
    from browsie import worker_chrome, launcher as _launcher
    monkeypatch.setattr(runtime, "EXIT_TZ_FILE", tmp_path / "exit-tz.json")
    monkeypatch.setattr(worker_chrome, "STABLE_FILE", tmp_path / "chrome-stable.json")
    monkeypatch.setattr(worker_chrome, "IMAGE_FILE", tmp_path / "worker-chrome.json")
    monkeypatch.setattr(_launcher, "_probe_cli_models", lambda *a, **k: "")
    _launcher._catalog_cache.clear()
    # no reader of plain-words tasks (orchestrator.py) unless a test sets one: a key found in ~/.bashrc would send a
    # test's typed text to OpenRouter, and a fresh copy without it would behave differently
    from browsie import orchestrator
    from browsie.service import Refused

    def no_reader():
        raise Refused("pas de lecteur dans les tests")
    monkeypatch.setattr(orchestrator, "config", no_reader)
    # nor the Claude session running the tests: `admin` would note it on every task it drives (cli.note_terminal_session)
    for k in ("PROXY_HOST", "PROXY_USER", "PROXY_PASS", "PROXY_AUTO", "WORKER_TZ", "PROXY_TZ", "LAUNCH_ENGINES", "LOCAL_ONLY", "BRAIN_MODELS",
              "CLAUDE_CODE_SESSION_ID", "BROWSIE_LAUNCHED", "STEALTH", "SIGNUP", "HUMAN_INPUT", "BYPASS_APPROVALS"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture(autouse=True)
def no_real_browser(monkeypatch):
    """A test's profile rows take the CDP ports 9301... : the ports of this machine's real workers (and a test runs in
    a PID namespace, not a network one). Reading or writing cookies there would touch a real browser: refused unless a
    test replaces these two with its own."""
    from browsie import service

    def refused(*a, **k):
        raise OSError("no browser in tests")
    monkeypatch.setattr(service, "_site_cookies", refused)
    monkeypatch.setattr(service, "_set_cookies", refused)


@pytest.fixture(autouse=True)
def never_the_real_instance(monkeypatch, tmp_path):
    """BROWSIE_DB alone isolates the DB, not the folders nor the containers: on 2026-12-11 at 20:58 a test
    (test_media #172, cmd_click past its guard) made a task copy with the throw-away DB's ids, so it copied the real
    profiles/pro to profiles/pro-t1 (239 MB of logins), wrote the real compose.workers.yaml and started real workers
    pro, acme and pro-t1 with podman. Every test gets its own profiles folder and workers file, and the container
    engine is refused: a test wanting either replaces them itself (its monkeypatch comes after this one)."""
    import subprocess
    from browsie import cli, doctor, reconciler, runtime, service
    for mod in (runtime, service, reconciler, cli, doctor):
        monkeypatch.setattr(mod, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(runtime, "WORKERS_FILE", tmp_path / "compose.workers.yaml")
    engines = {"podman", "docker", "podman-compose", "docker-compose"}

    def guard(real):
        def call(args, *a, **k):
            argv = args if isinstance(args, (list, tuple)) else str(args).split()
            if argv and os.path.basename(str(argv[0])) in engines:
                raise AssertionError(f"{argv[0]} {' '.join(map(str, argv[1:3]))}…: no container engine in tests")
            return real(args, *a, **k)
        return call
    for name in ("run", "call", "check_call", "check_output", "Popen"):
        monkeypatch.setattr(subprocess, name, guard(getattr(subprocess, name)))


@pytest.fixture
def tmpdb(tmp_path, monkeypatch):
    path = tmp_path / "state.db"
    monkeypatch.setenv("BROWSIE_DB", str(path))
    from browsie import db
    con = db.connect()
    yield con
    con.close()


@pytest.fixture
def attach(tmp_path, monkeypatch):
    """bin/browser-attach as a module (its top level is stdlib only), its DB and tab records in tmp_path."""
    monkeypatch.setenv("BROWSIE_HOME", str(tmp_path))
    loader = importlib.machinery.SourceFileLoader("browser_attach", str(ROOT / "bin" / "browser-attach"))
    spec = importlib.util.spec_from_loader("browser_attach", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    monkeypatch.setattr(mod, "TABS_DIR", tmp_path / "tabs")
    # a page is waited for until it has text (up to 20 s, #117): a test whose stand-in browser does not answer the probe
    # must not sleep that long for each page it reads; the tests of the wait itself (test_empty_pages.py) set it back
    monkeypatch.setattr(mod, "TEXT_WAIT", 0.0)
    monkeypatch.setattr(mod, "MIN_TEXT", 0)   # nor a short text taken for a skeleton (“Bonjour”, “ok”): same tests
    return mod


@pytest.fixture
def same_page_site():
    """A local site that answers every address with the same page, given as `site.body` (bytes) before navigating: an address can then
    carry anything in its path or query string (a login whose redirect_url names a captcha's frame, the captcha's frame itself)."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Site:
        body = b"<!doctype html><p>page</p>"

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(Site.body)))
            self.end_headers()
            self.wfile.write(Site.body)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    Site.base = f"http://127.0.0.1:{srv.server_address[1]}"
    yield Site
    srv.shutdown()
