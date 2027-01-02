"""The AI included (plus.py): offered only with a server, one code per computer, what is left, the payment pages."""
import contextlib
import hashlib
import io
import json
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi import HTTPException

from browsie import app, db, decision, engines, launcher, orchestrator, plus, runtime, settings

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


def test_offered_by_default_and_nothing_leaves_before_the_button(monkeypatch, tmpdb, tmp_path):
    monkeypatch.delenv("BROWSIE_PLUS_URL", raising=False)
    monkeypatch.delenv("BROWSIE_PLUS_KEY", raising=False)
    monkeypatch.setattr(runtime, "load_env", lambda *a, **k: None)
    monkeypatch.setattr(plus.urllib.request, "urlopen", lambda *a, **k: pytest.fail("asked before the button"))
    assert plus.url() == plus.SERVER and plus.entry() is None
    plus.work("look", tmp_path)
    assert said()["offered"] is True and said()["account"] is None and said()["error"] == ""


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
    assert CODE in _wishes(tmp_path) and '"run": "plus"' in _wishes(tmp_path)


def test_paying_at_once_gets_the_code_first_then_the_page(monkeypatch, server, tmp_path):
    server.answers["/v1/trial"] = (201, {"key": CODE, **ACCOUNT})
    server.answers["/v1/checkout"] = (200, {"url": "https://pay.example/c/1"})
    plus.work("plus", tmp_path)
    assert server.asked == [("POST", "/v1/trial", None, {"buy": True})] and not said().get("link")
    assert CODE in _wishes(tmp_path) and '"run"' not in _wishes(tmp_path)   # not paid yet: the AI they have stays
    assert json.loads((tmp_path / plus.WISH).read_text())["action"] == "plus" and CODE not in json.dumps(said())
    monkeypatch.setattr(plus, "_worker", None)
    plus.tick(tmp_path)   # the code is not in .env yet: no second code, and the wish waits
    assert (tmp_path / plus.WISH).exists() and len(server.asked) == 1
    (tmp_path / settings.WISH).unlink()
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)   # the host started again on it
    plus.tick(tmp_path)
    plus._worker.join(5)
    assert said()["link"]["url"] == "https://pay.example/c/1" and said()["busy"] == "" and not (tmp_path / plus.WISH).exists()
    assert server.asked[1:] == [("POST", "/v1/checkout", f"Bearer {CODE}", {"product": "plus"})]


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


def _wishes(d):
    return "".join(p.read_text() for p in d.glob("*.json"))


def test_the_code_of_another_computer_is_checked_then_kept(server, tmp_path):
    server.answers["/v1/me"] = (200, {**ACCOUNT, "plan": "plus"})
    plus.work("recover", tmp_path, CODE)
    assert server.asked == [("GET", "/v1/me", f"Bearer {CODE}", {})]
    assert said()["account"]["plan"] == "plus" and CODE in _wishes(tmp_path) and CODE not in json.dumps(said())


def test_a_lost_code_comes_back_from_the_recovery_key(monkeypatch, server, tmp_path):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", "brw_" + "0" * 32)   # the one of a free try made in between: replaced
    server.answers["/v1/recover"] = (200, {"key": CODE, **ACCOUNT, "plan": "plus"})
    plus.work("recover", tmp_path, "BROWSIE-0A1B2-C3D4E-F5061-72839")
    assert server.asked[0][1] == "/v1/recover" and server.asked[0][3] == {"key": "BROWSIE-0A1B2-C3D4E-F5061-72839"}
    assert CODE in _wishes(tmp_path) and said()["purchases"].endswith("/purchases")


def test_a_wrong_key_keeps_the_code_in_place(server, tmp_path):
    server.answers["/v1/recover"] = (404, {"error": {"message": "This recovery key is not known."}})
    plus.work("recover", tmp_path, "BROWSIE-00000-00000-00000-00000")
    assert said()["error"] == "This recovery key is not known." and not list(tmp_path.glob("*.json"))


def test_a_key_copied_from_an_invoice_keeps_working(tmp_path):
    plus.add_wish(tmp_path, "recover", " browsie-0A1B2-C3D4E-\n F5061-72839 ")
    assert json.loads(_wishes(tmp_path))["value"] == "browsie-0A1B2-C3D4E-F5061-72839"


@pytest.mark.parametrize("value", ["", "abc", "a b c d e f g h", "abcdefgh", "BROWSIE-0A1B2", "x" * 101, '"; rm -rf /'])
def test_something_else_than_a_code_is_refused_at_once(tmp_path, value):
    with pytest.raises(ValueError):
        plus.add_wish(tmp_path, "recover", value)


def test_the_code_is_shown_once_and_only_when_asked(monkeypatch, server, tmp_path):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    monkeypatch.setattr(app, "DATA", tmp_path)
    assert app.take_plus_code() == {"code": ""}
    plus.work("code", tmp_path)
    assert (tmp_path / plus.SHOWN).stat().st_mode & 0o077 == 0   # nobody else on this computer
    assert app.take_plus_code() == {"code": CODE} and app.take_plus_code() == {"code": ""}
    assert CODE not in json.dumps(said()) and CODE not in json.dumps(app.get_settings())


def test_the_buttons_of_the_card_are_not_the_plus_of_the_box():
    """`data-plus` is the « + » of the request box: the card once had the same name, and « + » sent an empty wish."""
    ui = (Path(app.__file__).parent / "static" / "ui.js").read_text()
    assert 'data-plus="' not in ui and "b.dataset.plus " not in ui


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
    assert engines.openai_for("type")["model"] == "browsie"
    assert decision.default_label().endswith("included")   # what the settings say under « Clicks with »
    assert not engines.openai_for("image")
    assert orchestrator._runner() == ("plus@engine", "api")


def test_the_person_s_own_choice_for_small_jobs_wins(monkeypatch, server, tmp_path):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    conf = tmp_path / "config.toml"
    conf.write_text('[engines.mine]\ntype = "openai"\nbase_url = "http://127.0.0.1:9/v1"\nmodel = "small"\n\n[use]\nrun = "plus"\nclick = "mine"\n')
    monkeypatch.setenv("BROWSIE_CONFIG", str(conf))
    assert engines.openai_for("click")["model"] == "small"
    assert decision.default_label() == "small ([engines.mine])"
    conf.write_text('[engine]\ntype = "openai"\nbase_url = "http://127.0.0.1:9/v1"\nmodel = "small"\n\n[use]\nrun = "plus"\n')
    assert decision.default_label() == "small ([engine])"


@pytest.fixture
def no_key(monkeypatch, tmp_path):
    """Someone without a TypeSafe key, in the environment or in ~/.bashrc."""
    for k in ("TYPESAFE_API_KEY", "DECISION_PROVIDER", "TYPESAFE_MODEL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    conf = tmp_path / "config.toml"
    monkeypatch.setenv("BROWSIE_CONFIG", str(conf))
    return conf.write_text


@pytest.mark.parametrize("toml,task", [('[use]\nrun = "plus"\n', ""), ('[use]\nrun = "plus"\nclick = "jev"\n', ""), ("", "jev")])
def test_jev_comes_with_it_and_no_key_is_asked(monkeypatch, server, no_key, toml, task):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    no_key(toml)
    env = decision.env(task)
    assert env["DECISION_PROVIDER"] == "plus" and env["DECISION_PLUS_URL"] == f"{plus.url()}/v1" and "TYPESAFE_MODEL" not in env
    if not task:
        assert decision.default_label() == "Jev, included"
        assert engines.resolved("click") == (engines.use("click") or "Jev, included")


def test_everything_is_included_or_everything_is_theirs(monkeypatch, server, no_key, tmp_path):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    (tmp_path / ".bashrc").write_text("export TYPESAFE_API_KEY=mine\n")
    for run, said in (("plus", "Jev, included"), ("haiku", "Jev (TypeSafe)")):   # their key waits while the AI included works
        no_key(f'[use]\nrun = "{run}"\nclick = "jev"\n')
        assert ("DECISION_PROVIDER" in decision.env("")) == (run == "plus") and decision.default_label() == said


def test_with_another_ai_no_click_goes_to_the_server(monkeypatch, server, no_key):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    no_key('[use]\nrun = "haiku"\n')
    with pytest.raises(decision.NotConfigured):
        decision.env("")
    monkeypatch.delenv("BROWSIE_PLUS_KEY")
    no_key('[use]\nrun = "plus"\nclick = "jev"\n')
    assert "DECISION_PROVIDER" not in decision.env("")


def test_the_agent_gets_the_address_but_never_the_code_in_clear(monkeypatch, server, tmp_path):
    monkeypatch.setenv("BROWSIE_PLUS_KEY", CODE)
    env = plus.opencode_env({"OPENCODE_CONFIG_CONTENT": json.dumps({"permission": {"edit": "deny"}, "providers": {"x": {}}})})
    conf = json.loads(env["OPENCODE_CONFIG_CONTENT"])
    assert conf["permission"] == {"edit": "deny"} and set(conf["providers"]) == {"x", "browsie"}   # the guard stays
    assert CODE not in env["OPENCODE_CONFIG_CONTENT"]
    assert env["OPENCODE_CONFIG_DIR"].startswith(str(tmp_path))


def test_a_run_that_used_up_the_rest_says_so():
    out = 'Opening it.\n$ bin/admin read 3 https://example.com\n{"text": "Error: not this one"}\n\x1b[91mError: \x1b[0mThe AI included is used up. Subscribe.\n'
    assert plus.why(out) == "The AI included is used up. Subscribe." and plus.why("all good") == ""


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
