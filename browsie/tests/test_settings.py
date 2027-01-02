"""« Réglages »: the back-office's wish reaches .env on the host, and no secret value ever comes back to the page."""
import json
import os
import stat

import pytest

from browsie import cli, settings


def test_write_env_keeps_comments_and_order_and_is_private(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# phone\n# TELEGRAM_BOT_TOKEN=   # from @BotFather\nPROXY_HOST=old\nPROXY_USER=u\n")
    changed = settings.write_env(env, {"TELEGRAM_BOT_TOKEN": "123:abc", "PROXY_HOST": "proxy.example.com",
                                       "PROXY_USER": None, "NTFY_URL": None, "PROXY_PASS": "p"})
    assert sorted(changed) == ["PROXY_HOST", "PROXY_PASS", "PROXY_USER", "TELEGRAM_BOT_TOKEN"]   # NTFY_URL: nothing to erase
    assert env.read_text().splitlines() == ["# phone", "# TELEGRAM_BOT_TOKEN=   # from @BotFather", "TELEGRAM_BOT_TOKEN=123:abc",
                                            "PROXY_HOST=proxy.example.com", "PROXY_PASS=p"]
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    assert settings.write_env(env, {"PROXY_HOST": "proxy.example.com"}) == []   # same value: the file is not rewritten


def test_a_wish_is_private_merged_then_applied_and_gone(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("X=1\n")
    settings.add_wish(tmp_path, {"TELEGRAM_CHAT_ID": "42"})
    assert settings.add_wish(tmp_path, {"PROXY_PASS": "secret"}) == ["PROXY_PASS", "TELEGRAM_CHAT_ID"]   # nothing lost
    assert stat.S_IMODE(settings.wish_path(tmp_path).stat().st_mode) == 0o600
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    assert sorted(settings.apply_pending(tmp_path, env)) == ["PROXY_PASS", "TELEGRAM_CHAT_ID"]
    assert not settings.wish_path(tmp_path).exists() and os.environ["TELEGRAM_CHAT_ID"] == "42"
    assert settings.read_env(env) == {"X": "1", "TELEGRAM_CHAT_ID": "42", "PROXY_PASS": "secret"}
    monkeypatch.delenv("PROXY_PASS")


def test_unknown_keys_and_multiline_values_are_refused(tmp_path):
    for bad in ({"ANTHROPIC_API_KEY": "x"}, {"BACKOFFICE_PORT": "1"}, {"PROXY_PASS": "a\nEVIL=1"}):
        with pytest.raises(settings.Invalid):
            settings.add_wish(tmp_path, bad)
    assert not settings.wish_path(tmp_path).exists()


def test_the_summary_never_holds_a_secret(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".bashrc").write_text('export OPENROUTER_API_KEY="sk-or-v1-0123456789abcdef"\n')
    env = tmp_path / ".env"
    env.write_text("PROXY_PASS=short\nTELEGRAM_BOT_TOKEN=123456:ABCDEFGHIJKLMNOP\nPROXY_HOST=proxy.example.com\n")
    s = settings.summary(env)
    blob = json.dumps(s)
    assert "short" not in blob and "ABCDEFGHIJKL" not in blob and "0123456789ab" not in blob
    assert s["TELEGRAM_BOT_TOKEN"]["hint"] == "…MNOP" and s["PROXY_PASS"]["hint"] == "set"
    assert s["OPENROUTER_API_KEY"] == {"set": True, "from": "~/.bashrc", "hint": "…cdef"}
    assert s["PROXY_HOST"]["hint"] == "proxy.example.com" and not s["NTFY_URL"]["set"]


def test_a_local_only_instance_offers_no_openrouter_key():
    assert "OPENROUTER_API_KEY" not in settings.keys_for(True) and "OPENROUTER_API_KEY" in settings.keys_for(False)


def test_brief_is_a_short_plain_line():
    md = "# Alternances plombier\n\nDeux fichiers CSV :\n\n1. `offres.csv` : **11 offres**\n| a | b |\n|---|---|\n- [lien](https://x.y/z)"
    assert cli.brief(md, 200) == "Alternances plombier · Deux fichiers CSV : · offres.csv : 11 offres · a | b · lien"
    out = cli.brief("mot " * 100, 50)
    assert len(out) <= 51 and out.endswith("…") and not out.endswith(" …")


def test_api_shows_states_and_takes_a_wish(tmpdb, monkeypatch, tmp_path):
    from fastapi import HTTPException
    from browsie import app, db
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.delenv("LAUNCH_ENGINES", raising=False)
    db.set_meta(tmpdb, "settings", {"TELEGRAM_BOT_TOKEN": {"set": True, "from": ".env", "hint": "…MNOP"}})
    got = app.get_settings()
    tok = next(i for i in got["items"] if i["key"] == "TELEGRAM_BOT_TOKEN")
    assert tok["set"] and tok["secret"] and tok["hint"] == "…MNOP" and got["pending"] == [] and got["known"]
    assert app.put_settings(app.SettingsChange(values={"TELEGRAM_CHAT_ID": "42"})) == {"pending": ["TELEGRAM_CHAT_ID"]}
    assert app.get_settings()["pending"] == ["TELEGRAM_CHAT_ID"]
    with pytest.raises(HTTPException) as e:
        app.put_settings(app.SettingsChange(values={"BACKOFFICE_PASSWORD": "x"}))
    assert e.value.status_code == 422


def test_export_lines_symlinks_and_the_runtime_agree(tmp_path, monkeypatch):
    from browsie import runtime
    real = tmp_path / "secrets" / "jev.env"
    real.parent.mkdir()
    real.write_text("export PROXY_HOST=a.example\n")
    link = tmp_path / ".env"
    link.symlink_to(real)
    assert settings.read_env(link) == {"PROXY_HOST": "a.example"}
    monkeypatch.delenv("PROXY_HOST", raising=False)
    runtime._load_file(link)
    assert os.environ["PROXY_HOST"] == "a.example"   # the runtime reads `export KEY=` too
    settings.write_env(link, {"PROXY_USER": "u"})
    assert link.is_symlink() and settings.read_env(real) == {"PROXY_HOST": "a.example", "PROXY_USER": "u"}


def test_values_are_checked_and_url_credentials_hidden():
    for k, v in (("CLAUDE_MAX_PARALLEL", "abc"), ("TEXT_MODEL_REASONING", "max"), ("PUBLIC_BASE", "machine"),
                 ("PUBLIC_BASE", "http://box"), ("PUBLIC_BASE", "http://box.ts.net:8090"),
                 ("TELEGRAM_CHAT_ID", "@moi"), ("LOCAL_MODEL_URL", "machine:8089")):
        with pytest.raises(settings.Invalid):
            settings.clean({k: v})
    assert settings.clean({"PUBLIC_BASE": "http://box.tail.ts.net"}) == {"PUBLIC_BASE": "http://box.tail.ts.net"}
    assert settings.clean({"PUBLIC_BASE": "http://127.0.0.1"}) and settings.clean({"PUBLIC_BASE": "http://localhost"})
    assert settings.clean({"CLAUDE_MAX_PARALLEL": " 2 ", "TELEGRAM_CHAT_ID": "-100123"}) == {"CLAUDE_MAX_PARALLEL": "2", "TELEGRAM_CHAT_ID": "-100123"}
    assert settings.hint("LOCAL_MODEL_URL", "http://bob:pw@host:8089") == "http://…@host:8089"


def test_instance_env_wins_and_a_save_during_apply_is_kept(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    env, inst = tmp_path / ".env", tmp_path / "instance.env"
    env.write_text("PUBLIC_BASE=http://a\n")
    inst.write_text("PUBLIC_BASE=http://b\n")
    assert settings.summary(env, inst)["PUBLIC_BASE"] == {"set": True, "from": "instance.env", "hint": "http://b"}
    settings.add_wish(tmp_path, {"CLAUDE_MAX_MINUTES": "30"})
    real_write = settings.write_env
    def write_then_save(path, changes):   # the page saves again while the host applies the first wish
        settings.add_wish(tmp_path, {"CLAUDE_MAX_PARALLEL": "2"})
        return real_write(path, changes)
    monkeypatch.setattr(settings, "write_env", write_then_save)
    assert settings.apply_pending(tmp_path, env) == ["CLAUDE_MAX_MINUTES"]
    assert settings.pending_keys(tmp_path) == ["CLAUDE_MAX_PARALLEL"]   # not lost: the next pass takes it
    monkeypatch.setattr(settings, "write_env", real_write)
    assert settings.apply_pending(tmp_path, env) == ["CLAUDE_MAX_PARALLEL"]
    monkeypatch.delenv("CLAUDE_MAX_MINUTES"); monkeypatch.delenv("CLAUDE_MAX_PARALLEL")


def test_a_failed_write_keeps_the_wish_and_says_why(tmpdb, monkeypatch, tmp_path):
    from browsie import db, reconciler, runtime
    monkeypatch.setattr(reconciler, "DATA", tmp_path)
    monkeypatch.setattr(reconciler, "RESTART_FLAG", tmp_path / "settings.restart")
    monkeypatch.setattr(runtime, "ENV_FILE", tmp_path / "nope" / "x" / ".env")
    settings.add_wish(tmp_path, {"CLAUDE_MAX_MINUTES": "30"})
    monkeypatch.setattr(settings, "write_env", lambda p, c: (_ for _ in ()).throw(PermissionError("ro")))
    assert reconciler.apply_settings(tmpdb) is False
    assert settings.pending_keys(tmp_path) == ["CLAUDE_MAX_MINUTES"]
    assert "could not be written" in db.get_meta(tmpdb)["settings_applied"]["value"]["error"]


def test_applied_settings_ask_for_a_restart_and_tell_the_page(tmpdb, monkeypatch, tmp_path):
    from browsie import db, reconciler, runtime
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(reconciler, "DATA", tmp_path)
    monkeypatch.setattr(reconciler, "HOME", tmp_path)
    monkeypatch.setattr(reconciler, "RESTART_FLAG", tmp_path / "settings.restart")
    monkeypatch.setattr(runtime, "ENV_FILE", tmp_path / ".env")
    assert reconciler.apply_settings(tmpdb) is False                     # nothing asked: no restart
    settings.add_wish(tmp_path, {"CLAUDE_MAX_MINUTES": "30"})
    assert reconciler.apply_settings(tmpdb) is True and (tmp_path / "settings.restart").exists()
    meta = db.get_meta(tmpdb)
    assert meta["settings"]["value"]["CLAUDE_MAX_MINUTES"]["set"] and meta["settings_applied"]["value"]["keys"] == ["CLAUDE_MAX_MINUTES"]
    monkeypatch.delenv("CLAUDE_MAX_MINUTES")


def test_the_catalog_is_in_english():
    import re
    texts = [t for c in settings.CATALOG for t in (c[2], c[4])] + list(settings.GROUPS.values()) + [m for _, m in settings.CHECK.values()]
    assert not [t for t in texts if re.search(r"[éèêàçùûôîœ«»—]", t)], texts
    with pytest.raises(settings.Invalid, match="CLAUDE_MAX_MINUTES: one line"):
        settings.clean({"CLAUDE_MAX_MINUTES": "3\n4"})
    with pytest.raises(settings.Invalid, match="Most runs at the same time: expected a whole number"):
        settings.clean({"CLAUDE_MAX_PARALLEL": "many"})


@pytest.mark.parametrize("typed", ["gw.dataimpulse.com", "gw.dataimpulse.com:823", "http://gw.dataimpulse.com:823", "http://gw.dataimpulse.com:823/"])
def test_the_proxy_server_is_kept_without_its_port(typed):
    """The relay picks the port, one per browser: a port copied with the server would break every page."""
    assert settings.clean({"PROXY_HOST": typed}) == {"PROXY_HOST": "gw.dataimpulse.com"}


def test_the_proxy_group_carries_the_affiliate_call_to_action(tmpdb, monkeypatch, tmp_path):
    from browsie import app
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.delenv("LAUNCH_ENGINES", raising=False)
    got = app.get_settings()
    proxy = next(g for g in got["groups"] if g["key"] == "proxy")
    assert "aff" in proxy["cta"]["url"] and "utm_source=browsie-app" in proxy["cta"]["url"]
    assert "affiliate link" in proxy["cta"]["note"].lower() and "commission" in proxy["cta"]["note"]   # said before the link (their terms, 13.9)
    assert "aff=" not in proxy["cta"]["account"]
    assert all("cta" not in g for g in got["groups"] if g["key"] != "proxy")
