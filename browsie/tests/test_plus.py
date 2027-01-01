"""The AI included (plus.py): offered only with a server, one code per computer, what is left, the payment pages."""
import contextlib
import hashlib
import io
import json
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi import HTTPException

from browsie import app, db, engines, launcher, orchestrator, plus, runtime, settings

CODE = "brw_" + "a1B2" * 8
ACCOUNT = {"plan": "trial", "left_percent": 100, "extra": False, "renews_at": None, "ends_at": None}


@pytest.fixture
def server(monkeypatch, tmpdb, tmp_path):
    """A server of ours on this machine: `answers` maps a path to (status, body), `asked` keeps what came in."""
    answers, asked = {}, []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _do(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            asked.append((self.command, self.path, self.headers.get("Authorization"), json.loads(body or b"{}")))
            status, said = answers.get(self.path, (404, {"error": {"message": "No such page."}}))
            self.send_response(status)
            self.end_headers()
            self.wfile.write(said if isinstance(said, bytes) else json.dumps(said).encode())
        do_GET = do_POST = _do

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(runtime, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setenv("BROWSIE_PLUS_URL", f"http://127.0.0.1:{srv.server_port}/")
    monkeypatch.delenv("BROWSIE_PLUS_KEY", raising=False)
    monkeypatch.setattr(plus, "DATA", tmp_path)
    monkeypatch.setattr(plus, "ensure_opencode", lambda: False)
    srv.answers, srv.asked = answers, asked
    yield srv
    srv.shutdown()
    srv.server_close()


def said():
    con = db.connect()
    with contextlib.closing(con):
        return (db.get_meta(con).get("plus") or {}).get("value") or {}


def test_nothing_shows_without_a_server(monkeypatch, tmpdb, tmp_path):
    monkeypatch.setenv("BROWSIE_PLUS_URL", "")
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    assert plus.entry() is None and plus.table() == {}
    assert "plus" not in launcher.engines()
    plus.tick(tmp_path)
    assert app.get_plus()["offered"] is False
    assert "BROWSIE_PLUS_KEY" not in json.dumps(app.get_settings())


def test_a_local_only_install_never_uses_it(monkeypatch, server):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    assert plus.entry()
    monkeypatch.setattr(runtime, "local_only", lambda: True)
    assert plus.entry() is None and plus.table() == {} and "plus" not in launcher.engines()


def test_the_button_gives_a_code_and_makes_it_the_default(server, tmp_path):
    server.answers["/v1/trial"] = (200, {"key": CODE, **ACCOUNT})
    plus.work("trial", tmp_path)
    assert said()["account"] == ACCOUNT and said()["busy"] == "" and said()["error"] == ""
    assert CODE not in json.dumps(said())   # the page never gets the code
    wishes = "".join(p.read_text() for p in tmp_path.glob("*.json"))
    assert CODE in wishes and '"run": "plus"' in wishes


def test_a_second_click_keeps_the_code_it_has(monkeypatch, server, tmp_path):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    plus.work("trial", tmp_path)
    assert server.asked == [] and said()["error"] == ""


@pytest.mark.parametrize("answer", [(200, {"key": "x; rm -rf /"}), (200, b"<html>"), (429, {"error": {"message": "Too many free tries today."}}), (500, b"boom")])
def test_a_bad_answer_is_said_in_words_and_changes_nothing(server, tmp_path, answer):
    server.answers["/v1/trial"] = answer
    plus.work("trial", tmp_path)
    assert said()["error"] and said()["busy"] == ""
    assert "Traceback" not in said()["error"]
    assert not list(tmp_path.glob("*wish*"))


def test_the_server_is_down(monkeypatch, tmpdb, tmp_path):
    monkeypatch.setenv("BROWSIE_PLUS_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    plus.work("look", tmp_path)
    assert said()["error"] == "Browsie's server does not answer. Try again in a moment."


@pytest.mark.parametrize("url,opens", [("https://pay.example/c/1", True), ("javascript:alert(1)", False), ("http://pay.example", False), (None, False)])
def test_only_a_secure_address_is_opened(monkeypatch, server, tmp_path, url, opens):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    server.answers["/v1/checkout"] = (200, {"url": url})
    plus.work("topup", tmp_path)
    assert bool(said().get("link")) is opens and bool(said()["error"]) is not opens
    assert server.asked[0] == ("POST", "/v1/checkout", f"Bearer {CODE}", {"product": "topup"})


def test_what_is_left_is_read_again(monkeypatch, server, tmp_path):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    server.answers["/v1/me"] = (200, {**ACCOUNT, "left_percent": 40})
    server.answers["/v1/me?fresh=1"] = (200, {**ACCOUNT, "plan": "plus"})
    plus.work("look", tmp_path)
    assert said()["account"]["left_percent"] == 40
    plus.work("refresh", tmp_path)
    assert said()["account"]["plan"] == "plus" and said()["link"] is None


def test_a_look_never_takes_the_place_of_a_click(tmp_path):
    plus.add_wish(tmp_path, "topup")
    plus.add_wish(tmp_path, "look")
    assert json.loads((tmp_path / plus.WISH).read_text())["action"] == "topup"


def test_the_page_writes_a_wish_and_nothing_else(monkeypatch, server, tmp_path):
    monkeypatch.setattr(app, "DATA", tmp_path)
    assert app.put_plus(app.PlusWish(action="trial")) == {"pending": True}
    assert app.get_plus()["pending"] is True and server.asked == []
    with pytest.raises(HTTPException) as exc:
        app.put_plus(app.PlusWish(action="delete"))
    assert exc.value.status_code == 422


def test_it_runs_the_tasks_and_the_small_jobs(monkeypatch, server, tmp_path):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    assert next(iter(launcher.engines())) == "plus"
    conf = tmp_path / "config.toml"
    conf.write_text('[use]\nrun = "plus"\n')
    monkeypatch.setenv("BROWSIE_CONFIG", str(conf))
    assert engines.openai_for("click")["model"] == "browsie"
    assert not engines.openai_for("image")
    assert orchestrator._runner() == ("plus@engine", "api")


def test_the_person_s_own_choice_for_small_jobs_wins(monkeypatch, server, tmp_path):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    conf = tmp_path / "config.toml"
    conf.write_text('[engines.mine]\ntype = "openai"\nbase_url = "http://127.0.0.1:9/v1"\nmodel = "small"\n\n[use]\nrun = "plus"\nclick = "mine"\n')
    monkeypatch.setenv("BROWSIE_CONFIG", str(conf))
    assert engines.openai_for("click")["model"] == "small"


def test_the_agent_gets_the_address_but_never_the_code_in_clear(monkeypatch, server, tmp_path):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    env = plus.opencode_env({"OPENCODE_CONFIG_CONTENT": json.dumps({"permission": {"edit": "deny"}, "providers": {"x": {}}})})
    conf = json.loads(env["OPENCODE_CONFIG_CONTENT"])
    assert conf["permission"] == {"edit": "deny"} and set(conf["providers"]) == {"x", "browsie"}   # the guard stays
    assert CODE not in env["OPENCODE_CONFIG_CONTENT"]
    assert env["OPENCODE_CONFIG_DIR"].startswith(str(tmp_path))


def test_the_code_is_checked_before_it_is_saved():
    with pytest.raises(settings.Invalid):
        settings.clean({"BROWSIE_PLUS_KEY": "sk-or-something"})
    assert settings.clean({"BROWSIE_PLUS_KEY": CODE}) == {"BROWSIE_PLUS_KEY": CODE}


# --- the program put on a computer that has none ---

def _archive(name="opencode", data=b"#!/bin/sh\n"):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        info = tarfile.TarInfo(name)
        info.size = len(data)
        t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


@pytest.fixture
def empty_home(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(launcher, "opencode_bin", lambda: str(tmp_path / ".opencode" / "bin" / "opencode"))
    return tmp_path


def test_the_program_is_installed_once_and_only_if_it_is_the_expected_one(monkeypatch, empty_home):
    good, target = _archive(), empty_home / ".opencode" / "bin" / "opencode"
    monkeypatch.setattr(plus, "OPENCODE_SHA", {plus._asset(): hashlib.sha256(good).hexdigest()})
    monkeypatch.setattr(plus.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(_archive(data=b"something else")))
    with pytest.raises(plus.Refused):
        plus.ensure_opencode()
    assert not target.exists() and not list(target.parent.iterdir())
    monkeypatch.setattr(plus.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(good))
    assert plus.ensure_opencode() is True
    assert target.stat().st_mode & 0o111 and target.read_bytes() == b"#!/bin/sh\n"
    monkeypatch.setattr(plus.urllib.request, "urlopen", lambda *a, **k: pytest.fail("downloaded twice"))
    assert plus.ensure_opencode() is False
