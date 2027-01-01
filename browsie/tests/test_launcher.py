"""« Lancer avec Claude »: the back-office records the wish, the host's launcher claims it and runs `claude -p`."""
import json
import os
import time
from pathlib import Path

import pytest

from browsie import app, db, launcher, service


@pytest.fixture
def prof(tmpdb):
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (time.time(),))
    tmpdb.commit()
    return tmpdb


@pytest.fixture
def no_spawn(monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(launcher, "_start", started.append)
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "claude")
    launcher._children.clear()
    return started


def test_the_backoffice_only_records_the_wish(prof):
    tid = app.create_task(app.NewTask(identity="p", goal="g", launch="haiku"))["id"]
    assert tuple(prof.execute("select launch, launch_engine from tasks where id=?", (tid,)).fetchone()) == ("demandee", "haiku")
    with pytest.raises(Exception) as e:   # asked twice: refused with a message
        app.launch_task(tid)
    assert e.value.status_code == 422
    plain = app.create_task(app.NewTask(identity="p", goal="g"))["id"]
    assert prof.execute("select launch from tasks where id=?", (plain,)).fetchone()[0] == ""
    assert app.launch_task(plain, app.Launch(engine="local")) == {"id": plain, "launch": "demandee", "engine": "local"}
    prof.execute("update tasks set status='termine' where id=?", (plain,))
    prof.execute("update tasks set launch='finie' where id=?", (plain,))
    prof.commit()
    with pytest.raises(service.Refused):   # an ended task is never relaunched
        service.request_launch(prof, plain)


def test_tick_claims_once_and_keeps_one_site_at_a_time(prof, no_spawn):
    a = service.add_task(prof, "p", "a", ["leboncoin.fr"])
    b = service.add_task(prof, "p", "b", ["leboncoin.fr"])
    c = service.add_task(prof, "p", "c", ["fiverr.com"])
    for t in (a, b, c):
        service.request_launch(prof, t)
    assert launcher.tick(prof) == [a, c]   # b waits: a already runs on leboncoin.fr
    assert launcher.tick(prof) == []       # nothing claimed twice
    assert [r[0] for r in prof.execute("select launch from tasks order by id")] == ["en_cours", "demandee", "en_cours"]


def test_tick_respects_the_parallel_cap(prof, no_spawn, monkeypatch):
    monkeypatch.setenv("CLAUDE_MAX_PARALLEL", "1")
    for g in ("a", "b"):
        service.request_launch(prof, service.add_task(prof, "p", g))
    assert len(launcher.tick(prof)) == 1


def test_a_run_that_died_silently_is_marked(prof, no_spawn):
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set launch='en_cours', launch_at=? where id=?", (time.time() - 120, tid))
    prof.commit()
    launcher.tick(prof)
    assert prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == "erreur"
    assert "stopped without reporting" in prof.execute("select message from events where kind='launch'").fetchone()[0]


def test_run_records_claude_s_answer(prof, tmp_path, monkeypatch):
    """A fake `claude`: gets the prompt on stdin, answers like `claude -p --output-format json`."""
    fake = tmp_path / "claude"
    fake.write_text('#!/bin/sh\ncat > "$(dirname "$0")/prompt.txt"\n'
                    'echo \'{"type":"result","is_error":false,"result":"tâche à vérifier","num_turns":4,"session_id":"abc-123"}\'\n')
    fake.chmod(0o755)
    monkeypatch.setenv("CLAUDE_BIN", str(fake))
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "logs")
    sent = []
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: sent.append(a))
    tid = service.add_task(prof, "p", "Prix des Golf 6 sur leboncoin.fr")
    prof.execute("update tasks set launch_engine='sonnet' where id=?", (tid,))
    prof.commit()
    assert launcher.run(tid) == 0
    assert "Prix des Golf 6" in (tmp_path / "prompt.txt").read_text()
    row = prof.execute("select launch from tasks where id=?", (tid,)).fetchone()
    assert row[0] == "finie"
    last = prof.execute("select message from events where kind='launch' order by id desc").fetchone()[0]
    assert "4 turns" in last and "cost" not in last.splitlines()[0] and "claude --resume abc-123" in last and "tâche à vérifier" in last
    assert sent and "Claude Sonnet 5.5 finished" in sent[0][0]   # still en_attente: the phone hears about it
    assert not (tmp_path / "logs" / f"{tid}.pid").exists()


def test_opencode_and_pi_runs_answer_in_plain_text(prof, tmp_path, monkeypatch):
    """Fake `opencode` and `pi` harnesses: the prompt goes as message args (no stdin), stdout is the answer."""
    from browsie import brain
    monkeypatch.setattr(brain, "api_key", lambda: "k")
    monkeypatch.setattr(launcher, "local_models", lambda: {"qwen-x": {"label": "Qwen X"}})
    monkeypatch.setenv("LOCAL_MODEL_URL", "http://127.0.0.1:9/")
    monkeypatch.setenv("LOCAL_MODEL", "qwen-x")
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(tmp_path / "pi-conf"))
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "logs")
    monkeypatch.setattr(launcher, "_has_node", lambda path: True)   # the fake pi is a shell script: no node needed, whatever PATH the test runs with
    sent = []
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: sent.append(a))
    for harness_bin, engine, tag in (("opencode", "deepseek", "vu par opencode"),
                                     ("pi", "qwen-x", "vu par pi")):
        fake = tmp_path / f"fake-{harness_bin}"
        fake.write_text('#!/bin/sh\necho "$@" > "$(dirname "$0")/args-%s.txt"\necho "%s"\n' % (harness_bin, tag))
        fake.chmod(0o755)
        monkeypatch.setenv("OPENCODE_BIN" if harness_bin == "opencode" else "PI_BIN", str(fake))
        tid = service.add_task(prof, "p", f"Relève les prix {harness_bin}")
        prof.execute("update tasks set launch_engine=? where id=?", (engine, tid))
        prof.commit()
        assert launcher.run(tid) == 0
        args = (tmp_path / f"args-{harness_bin}.txt").read_text()
        assert f"Relève les prix {harness_bin}" in args and "browsie" in args
        row = prof.execute("select launch from tasks where id=?", (tid,)).fetchone()
        assert row[0] == "finie"
        last = prof.execute("select message from events where kind='launch' and task_id=? order by id desc",
                            (tid,)).fetchone()[0]
        assert tag in last
    assert (tmp_path / "pi-conf" / "models.json").exists()   # pi's local-llm provider was pointed at llama-swap


def test_the_command_allows_only_bin_admin():
    """Bash for bin/admin only, Write in the task's inbox only, without the user's settings (their allow rules and
    hooks): no file reads."""
    cmd = launcher.command(7, "sonnet")
    assert cmd[1] == "-p" and "dontAsk" in cmd and "--strict-mcp-config" in cmd
    assert cmd[cmd.index("--tools") + 1] == "Bash,Write" and cmd[cmd.index("--setting-sources") + 1] == "project"
    assert cmd[cmd.index("--allowedTools") + 1:] == ["Bash(bin/admin:*)", f"Edit(/{launcher.inbox(7)}/**)"]
    assert "Bash(bin/admin claude:*)" in cmd[cmd.index("--disallowedTools"):cmd.index("--allowedTools")]
    assert launcher.SKILL.is_file() and cmd[cmd.index("--append-system-prompt-file") + 1] == str(launcher.SKILL)


def test_antigravity_is_sandboxed(prof, tmp_path, monkeypatch):
    """Default engine is agy-carbon on Antigravity, with bin/admin allowlist and dangerous commands denied."""
    assert launcher.default_engine() == "sonnet"   # [use] run of the config: none is built in
    cmd = launcher.command(7)
    assert cmd[cmd.index("--model") + 1] == "gemini-4-carbon-medium"
    assert "--dangerously-skip-permissions" not in cmd
    settings = json.loads(cmd[cmd.index("--settings") + 1])
    assert "command(bin/admin)" in settings["permissions"]["allow"]
    assert "command(bin/admin task followup)" in settings["permissions"]["deny"]
    assert "mcp(*)" in settings["permissions"]["deny"]
    fake = tmp_path / "agy"
    fake.write_text('#!/bin/sh\ncat > "$(dirname "$0")/prompt.jsonl"\n'
                    'echo \'{"event":"result","result":{"conversation_id":"11111111-2222-3333-4444-555555555555","status":"SUCCESS","response":"fait par agy","num_turns":2}}\'\n')
    fake.chmod(0o755)
    monkeypatch.setenv("AGY_BIN", str(fake))
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "logs")
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: None)
    tid = service.add_task(prof, "p", "Prix des Golf 6")
    assert launcher.run(tid) == 0
    ev = prof.execute("select message from events where task_id=? and kind='launch' order by id desc", (tid,)).fetchone()[0]
    assert "Antigravity · Gemini 4 Carbon: finished" in ev and "fait par agy" in ev
    assert "agy --conversation 11111111-2222-3333-4444-555555555555" in ev
    text, _ = launcher.one_shot("agy", "agy-hydrogen", "sys", "hello")
    assert text == "fait par agy"


def test_my_claude_runs_with_the_users_setup_but_never_claude_again():
    """« Mon Claude »: his settings, skills and MCP, none of the sandbox; still no Claude, daemon or credentials,
    in both spellings (his rtk hook rewrites `bin/admin claude` into `rtk bin/admin claude`)."""
    cmd = launcher.command(7, "sonnet-moi")
    assert cmd[1] == "-p" and cmd[cmd.index("--setting-sources") + 1] == "user,project,local"
    for flag in ("--tools", "--strict-mcp-config", "--permission-mode", "--allowedTools", "--settings"):
        assert flag not in cmd
    assert cmd[cmd.index("--model") + 1] == "claude-sonnet-5-5" and "local-moi" not in launcher.ENGINES
    denied = cmd[cmd.index("--disallowedTools") + 1:]
    for d in ("Bash(bin/admin claude:*)", "Bash(rtk bin/admin claude:*)", "Bash(rtk bin/admin daemon:*)",
              "Bash(claude:*)", "Read(~/.claude/.credentials.json)"):
        assert d in denied
    assert cmd[cmd.index("--append-system-prompt-file") + 1] == str(launcher.SKILL)
    assert launcher.command(7) == launcher.command(7, "agy-carbon")   # the sandboxed default engine is Antigravity


def test_my_claude_gets_its_own_rules_and_no_agent_mode(prof, monkeypatch):
    seen = {}

    class P:
        pid, returncode = 424242, 0   # pid inventé, jamais 1 (killpg(1) = kill(-1))
        def __init__(self, cmd, env, **kw):
            seen["env"] = env
        def communicate(self, prompt, timeout=None):
            seen["prompt"] = prompt
            return '{"result": "ok"}', None
    monkeypatch.setattr(launcher.subprocess, "Popen", P)
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: None)
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    tid = service.add_task(prof, "p", "g", quiet=True)
    t = prof.execute("select * from tasks where id=?", (tid,)).fetchone()
    prof.execute("update tasks set launch_engine='sonnet-moi' where id=?", (tid,))
    prof.commit()
    import signal
    handler_before = signal.getsignal(signal.SIGTERM)
    launcher._run(prof.execute("select * from tasks where id=?", (tid,)).fetchone())
    assert signal.getsignal(signal.SIGTERM) is handler_before   # _run gives the caller's SIGTERM handler back
    assert "BROWSIE_AGENT" not in seen["env"] and "your whole environment" in seen["prompt"]
    assert "only `bin/admin` commands" not in seen["prompt"]
    launcher._run(t)   # the default engine: the sandbox rules and agent mode
    assert seen["env"]["BROWSIE_AGENT"] == "1" and "only `bin/admin` commands" in seen["prompt"]


def test_a_task_ended_before_its_turn_is_not_launched(prof, no_spawn):
    tid = service.add_task(prof, "p", "g")
    service.request_launch(prof, tid)
    prof.execute("update tasks set status='annulee' where id=?", (tid,))
    prof.commit()
    assert launcher.tick(prof) == [] and no_spawn == []
    assert prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == ""


def test_a_start_that_fails_says_why_at_once(prof, monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "claude")
    def boom(tid):
        raise FileNotFoundError("bin/admin introuvable")
    monkeypatch.setattr(launcher, "_start", boom)
    tid = service.add_task(prof, "p", "g")
    service.request_launch(prof, tid)
    assert launcher.tick(prof) == []
    assert prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == "erreur"
    assert "introuvable" in prof.execute("select message from events where kind='launch' order by id desc").fetchone()[0]


def test_only_our_own_process_counts_as_the_run(monkeypatch, tmp_path):
    import os
    monkeypatch.setattr(launcher, "LOGS", tmp_path)
    (tmp_path / "5.pid").write_text(str(os.getpid()))   # pytest's pid: a live process, but not `admin claude 5`
    assert not launcher._alive(5)
    (tmp_path / "5.pid").write_text("999999999")
    assert not launcher._alive(5)


def test_a_proxied_task_neither_waits_for_nor_holds_a_site(prof, no_spawn):
    a = service.add_task(prof, "p", "a", ["leboncoin.fr"])
    b = service.add_task(prof, "p", "b", ["leboncoin.fr"])
    c = service.add_task(prof, "p", "c", ["leboncoin.fr"])
    prof.execute("update tasks set egress_used='proxy' where id=?", (b,))
    prof.commit()
    for t in (a, b, c):
        service.request_launch(prof, t)
    assert launcher.tick(prof) == [a, b]   # c waits for a (both home); b is on its own IP



def test_an_unknown_engine_is_refused(prof):
    tid = service.add_task(prof, "p", "g")
    with pytest.raises(service.Refused):
        service.request_launch(prof, tid, "gpt")


def test_each_engine_gives_its_model(monkeypatch):
    cmd = launcher.command(1, "haiku")
    assert cmd[cmd.index("--model") + 1] == "claude-haiku-5-5" and cmd[cmd.index("--effort") + 1] == "low"
    assert launcher.command(1, "sonnet")[launcher.command(1, "sonnet").index("--model") + 1] == "claude-sonnet-5-5"
    assert launcher.harness("sonnet") == "claude" and launcher.harness("haiku") == "claude"
    monkeypatch.delenv("LOCAL_MODEL_URL", raising=False)
    with pytest.raises(ValueError):   # no local server configured: refused with the reason, never the subscription
        launcher.engine_args("local")
    monkeypatch.setenv("LOCAL_MODEL_URL", "http://127.0.0.1:9/")
    monkeypatch.setenv("LOCAL_MODEL", "qwen-x")
    args, env = launcher.engine_args("local")
    assert args == ["--model", "local-llm/qwen-x"] and env == {}
    assert launcher.harness("local") == "pi"
    for old in ("local-igpu", "local-rtx", "qwen3.8-flash-next", "qwen3.8-27b-ablit"):   # keys tasks recorded before
        assert launcher.engine_args(old)[0] == ["--model", "local-llm/qwen-x"] and launcher.harness(old) == "pi"


_SEL = {"qwen3.8": ["qwen3.8-27b-ablit", "qwen3.8-flash-next"], "qwen3.8-flash-next-ablit": ["qwen3.8-flash-next"],
        "qwen3.6-35b-ablit": ["qwen3.6-35b-ablit-rtx", "qwen3.6-35b-ablit-igpu"],
        "clef-flash": ["clef-flash-igpu", "clef-flash-rtx"]}


@pytest.mark.parametrize("loaded, default, asked", [
    ({"qwen3.8-27b-ablit": "27B"}, "qwen3.8", "qwen3.8"),                    # the 27B loaded: kept
    ({"qwen3.8-flash-next": "Strata"}, "qwen3.8", "qwen3.8"),                # Strata loaded: kept
    ({"qwen3.8-27b-ablit": "27B"}, "qwen3.8-flash-next-ablit", "qwen3.8"),   # a stale Strata-only default: still the 27B
    ({"qwen3.8-flash-next": "Strata"}, "qwen3.8-flash-next-ablit", "qwen3.8"),  # narrow default covering Strata: widened,
    ({"qwen3.8-flash-next": "Strata"}, "qwen3.8-flash-next", "qwen3.8"),        # so a switch to the 27B mid-run is kept
    ({"qwen3.6-35b-ablit-rtx": "3.6"}, "qwen3.8", "qwen3.6-35b-ablit"),     # a Qwen3.6 loaded: used, not unloaded
    ({"qwen-z": "Z"}, "qwen3.8", "qwen-z"),                                   # no selector covers it: its own id
    ({}, "qwen3.8", "qwen3.8"),                                               # nothing loaded: the default loads
])
def test_the_local_model_is_the_one_loaded_never_one_that_unloads_it(monkeypatch, loaded, default, asked):
    """Plug & play (2026-11-19): whatever the user loads in Services answers, under a name that never unloads it."""
    monkeypatch.setenv("LOCAL_MODEL_URL", "http://127.0.0.1:9/")
    monkeypatch.setenv("LOCAL_MODEL", default)
    monkeypatch.setattr(launcher, "local_models", lambda: {k: {"label": v} for k, v in loaded.items()})
    monkeypatch.setattr(launcher, "_selectors", lambda: _SEL)
    monkeypatch.setattr(launcher, "_running", lambda: [])
    assert launcher.engine_args("local")[0] == ["--model", f"local-llm/{asked}"]
    assert launcher.engine_args("qwen3.8-flash-next")[0] == ["--model", f"local-llm/{asked}"]   # an old task's key
    offered = launcher.engines()
    assert [k for k, e in offered.items() if e.get("local")] == ["local"]   # one local choice, whatever is loaded
    assert offered["local"]["gpu"] == "rtx" and offered["local"]["pool"] == "qwen"
    assert (next(iter(loaded.values())) in offered["local"]["label"]) if loaded else ("nothing loaded" in offered["local"]["label"])


def test_pi_lists_only_names_that_never_unload_the_loaded_model(monkeypatch, tmp_path):
    """local-llm in pi's models.json: selectors and the default only, the user's other providers and fields kept."""
    import json as _json
    monkeypatch.setenv("LOCAL_MODEL_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("LOCAL_MODEL", "qwen3.8")
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(tmp_path))
    monkeypatch.setattr(launcher, "local_models", lambda: {"qwen3.8-27b-ablit": {"label": "27B"}})
    monkeypatch.setattr(launcher, "_selectors", lambda: _SEL)
    (tmp_path / "models.json").write_text(_json.dumps({"providers": {
        "llama-swap": {"models": [{"id": "qwen3.8"}]},
        "local-llm": {"models": [{"id": "qwen3.8", "contextWindow": 98304}, {"id": "qwen3.8-flash-next"}]}}}))
    launcher.ensure_pi_provider()
    conf = _json.loads((tmp_path / "models.json").read_text())["providers"]
    assert [m["id"] for m in conf["local-llm"]["models"]] == ["qwen3.8"]   # nothing in pi's menu unloads the 27B
    assert conf["local-llm"]["models"][0]["contextWindow"] == 98304
    assert conf["local-llm"]["baseUrl"] == "http://127.0.0.1:9/v1"
    assert conf["llama-swap"] == {"models": [{"id": "qwen3.8"}]}


def test_only_ready_conversational_models_are_offered(monkeypatch):
    """The menu shows loaded conversational models under their real names: a model still starting,
    an embedding model and the jev helper are never offered."""
    import io
    import json as _json
    running = {"running": [
        {"model": "qwen3.8-flash-next", "state": "ready", "cmd": "strata server",
         "name": "Qwen3.8-Flash-Next 180B ablitéré (Strata, RTX + CPU)"},
        {"model": "qwen-y", "state": "starting", "cmd": "llama-server", "name": "Qwen Y"},
        {"model": "embeddinggemma-2", "state": "ready", "cmd": "llama-server --embedding", "name": "Emb"},
        {"model": "qwen3.5-4b-llm", "state": "ready", "cmd": "llama-server", "name": "Helper"},
    ]}
    class _Resp:
        def __init__(self, payload):
            self._io = io.BytesIO(_json.dumps(payload).encode())
        def __enter__(self):
            return self._io
        def __exit__(self, *a):
            return False
    monkeypatch.setenv("LOCAL_MODEL_URL", "http://127.0.0.1:9/")
    monkeypatch.setenv("LOCAL_MODEL", "qwen3.8")
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: _Resp(running))
    assert launcher.local_models() == {
        "qwen3.8-flash-next": {"label": "Qwen3.8-Flash-Next 180B ablitéré (Strata, RTX + CPU)"}}
    offered = launcher.engines()
    assert offered["local"]["label"] == "Local model · Qwen3.8-Flash-Next 180B ablitéré (Strata, RTX + CPU)"
    assert offered["local"]["harness"] == "pi"
    for missing in ("qwen3.8-flash-next", "qwen-y", "embeddinggemma-2", "qwen3.5-4b-llm"):
        assert missing not in offered


def test_openrouter_engines_use_opencode(monkeypatch):
    from browsie import brain
    assert "deepseek-moi" not in launcher.ENGINES and "luna-moi" not in launcher.ENGINES   # « Mon Claude »: Anthropic only
    assert launcher.harness("deepseek") == "opencode" and launcher.harness("luna") == "opencode"
    monkeypatch.setattr(brain, "api_key", lambda: "")
    with pytest.raises(ValueError):   # no OpenRouter key: refused with the reason
        launcher.engine_args("luna")
    monkeypatch.setattr(brain, "api_key", lambda: "k")
    args, env = launcher.engine_args("luna")
    assert args == ["-m", "openrouter/openai/gpt-6-luna"] and env == {}
    assert launcher.engine_args("deepseek")[0] == ["-m", "openrouter/deepseek/deepseek-v4.1-flash"]
    cmd = launcher.command(1, "luna")
    assert cmd[0].endswith("opencode") and "run" in cmd and "openrouter/openai/gpt-6-luna" in cmd


def test_any_openrouter_or_opencode_model_is_an_opencode_engine(monkeypatch):
    """The pickers offer every model of each API; a typed key runs too (the provider refuses
    an unknown one itself). The favorite keys keep working."""
    from browsie import brain
    monkeypatch.setattr(brain, "api_key", lambda: "k")
    for key, flag in (("openrouter/google/gemini-3.8-flash", "openrouter/google/gemini-3.8-flash"),
                      ("opencode/gpt-6-luna", "opencode/gpt-6-luna")):
        e = launcher.engine_entry(key)
        assert e and e["harness"] == "opencode"
        assert launcher.harness(key) == "opencode"
        args, _ = launcher.engine_args(key)
        assert args == ["-m", flag]
        cmd = launcher.command(3, key)
        assert cmd[0].endswith("opencode") and flag in cmd
    assert launcher.engine_entry("gpt") is None   # not a provider key: still refused
    with pytest.raises(ValueError, match="unknown engine"):
        launcher.engine_args("gpt")


def test_a_launch_with_a_catalog_model_is_accepted(prof):
    tid = service.add_task(prof, "p", "g")
    service.request_launch(prof, tid, "openrouter/deepseek/deepseek-v4.1-flash")
    assert prof.execute("select launch_engine from tasks where id=?", (tid,)).fetchone()[0] == \
        "openrouter/deepseek/deepseek-v4.1-flash"
    other = service.add_task(prof, "p", "h")
    service.request_launch(prof, other, "opencode/gpt-6-luna")
    assert service.request_followup(prof, other, "encore", "openrouter/google/gemini-3.8-flash") == \
        "openrouter/google/gemini-3.8-flash"


def test_openrouter_catalog_lists_the_api_models(monkeypatch, tmp_path):
    import io
    import json as _json
    payload = {"data": [{"id": "deepseek/x", "name": "X"},
                        {"id": "openai/y"},
                        {"id": ""}]}
    class _Resp:
        def __init__(self, p):
            self._io = io.BytesIO(_json.dumps(p).encode())
        def __enter__(self):
            return self._io
        def __exit__(self, *a):
            return False
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: _Resp(payload))
    monkeypatch.setattr(launcher, "DATA", tmp_path)
    launcher._catalog_cache.clear()
    assert launcher.openrouter_models(refresh=True) == {"deepseek/x": {"label": "X"}, "openai/y": {"label": "openai/y"}}
    # cached on disk: an offline host still offers the last list, never an exception
    def _boom(*a, **k):
        raise OSError("offline")
    monkeypatch.setattr("urllib.request.urlopen", _boom)
    launcher._catalog_cache.clear()
    assert launcher.openrouter_models() == {"deepseek/x": {"label": "X"}, "openai/y": {"label": "openai/y"}}


def test_opencode_catalog_lists_opencode_models_only(monkeypatch, tmp_path):
    seen = {}

    class _P:
        returncode = 0
        stdout = "opencode/gpt-6-luna\nopenrouter/deepseek/x\n  opencode/kimi-k3  \nnope\n"

    def _run(cmd, *a, **k):
        seen["cmd"] = list(cmd)
        return _P()

    monkeypatch.setattr(launcher, "run_group", _run)   # its own process group, killed whole (#23)
    monkeypatch.setattr(launcher, "opencode_bin", lambda: "opencode")
    monkeypatch.setattr(launcher, "DATA", tmp_path)
    launcher._catalog_cache.clear()
    assert launcher.opencode_models(refresh=True) == {"opencode/gpt-6-luna": {"label": "gpt-6-luna"},
                                                      "opencode/kimi-k3": {"label": "kimi-k3"}}
    # --standalone: never start (or borrow) the shared background service with this daemon's environment,
    # where no provider key exists (measured 2026-10-28: the desktop lost the whole OpenRouter provider)
    assert seen["cmd"] == ["opencode", "models", "--standalone"]


def test_a_local_only_instance_refuses_catalog_picks_too(monkeypatch, prof):
    """LAUNCH_ENGINES=local: a typed `openrouter/...` / `opencode/...` key is unknown there too
    (a confidential goal must never leave for OpenRouter/Opencode from the private instance)."""
    monkeypatch.setenv("LAUNCH_ENGINES", "local")
    assert launcher.engine_entry("openrouter/google/gemini-3.8-flash") is None
    assert launcher.engine_entry("opencode/gpt-6-luna") is None
    tid = service.add_task(prof, "p", "g")
    with pytest.raises(service.Refused):
        service.request_launch(prof, tid, "openrouter/google/gemini-3.8-flash")
    monkeypatch.delenv("LAUNCH_ENGINES")
    assert launcher.engine_entry("openrouter/google/gemini-3.8-flash")["harness"] == "opencode"


def test_the_backoffice_serves_both_catalogs(prof):
    from browsie import db as _db
    _db.set_meta(prof, "openrouter_models", {"openai/y": {"label": "Why"}})
    _db.set_meta(prof, "opencode_models", {"opencode/gpt-6-luna": {"label": "Luna"}})
    assert app.models_openrouter() == [{"id": "openrouter/openai/y", "label": "Why"}]
    assert app.models_opencode() == [{"id": "opencode/gpt-6-luna", "label": "Luna"}]


def test_every_harness_gets_the_jev_admin_skill(monkeypatch):
    """Claude Code, opencode and pi all drive the task with the browsie skill."""
    monkeypatch.setenv("LOCAL_MODEL_URL", "http://127.0.0.1:9/")
    monkeypatch.setenv("LOCAL_MODEL", "qwen-x")
    from browsie import brain
    monkeypatch.setattr(brain, "api_key", lambda: "k")
    assert launcher.SKILL.is_file()
    claude = launcher.command(1, "sonnet")
    assert claude[claude.index("--append-system-prompt-file") + 1] == str(launcher.SKILL)
    pi = launcher.command(1, "local")
    assert pi[pi.index("--skill") + 1] == str(launcher.SKILL)
    # opencode discovers .claude/skills from cwd=HOME (project compatibility): the prompt carries the skill rules
    opencode = launcher.command(1, "deepseek")
    assert opencode[0].endswith("opencode")
    # its own server: the background service ignores the run's OPENCODE_CONFIG_CONTENT (the profile's skills)
    assert opencode[1:3] == ["run", "--standalone"]


def test_pi_and_opencode_inherit_the_profile_skills(prof, monkeypatch, tmp_path):
    """The profile borrows skills as symlinks in its Claude space (runtime.workspace): the local (pi) and opencode
    harnesses must load them too, next to the browsie skill, without « Mon Claude »."""
    from browsie import runtime
    ws = tmp_path / "workspaces"
    monkeypatch.setattr(runtime, "WORKSPACES", ws)
    monkeypatch.setenv("LOCAL_MODEL_URL", "http://127.0.0.1:9/")
    monkeypatch.setenv("LOCAL_MODEL", "qwen-x")
    skills = ws / "p" / ".claude" / "skills"
    (skills / "recherche").mkdir(parents=True)
    (skills / "recherche" / "SKILL.md").write_text("---\nname: recherche\ndescription: x\n---\n")
    (skills / "sans-skill").mkdir()   # a folder with no SKILL.md is not a skill
    pi = launcher.command(1, "local", "p")
    assert [pi[i + 1] for i, a in enumerate(pi) if a == "--skill"] == [str(launcher.SKILL), str(skills / "recherche")]
    env = launcher.opencode_skills_env("p")
    assert json.loads(env["OPENCODE_CONFIG_CONTENT"])["skills"]["paths"] == [str(skills)]
    assert launcher.opencode_skills_env("") == {}   # no profile: nothing added
    assert launcher.profile_skill_args("p") == ["--skill", str(skills / "recherche")]


def test_pi_gets_a_node_on_its_path(monkeypatch, tmp_path):
    """pi's launcher execs a Node file (`#!/usr/bin/env node`): with a PATH that has none (the reconciler's systemd
    unit) the launcher puts one back (PI_NODE_BIN, pi's managed dir, nvm); a PATH that already has one is untouched."""
    monkeypatch.delenv("PI_NODE_BIN", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    bare = str(tmp_path / "sbin")   # a PATH with no node, whatever this machine has in /usr/bin
    assert launcher.pi_path(bare) == bare   # nothing installed: unchanged (the run then says why)
    managed = tmp_path / ".local" / "share" / "pi-node" / "current" / "bin"
    managed.mkdir(parents=True)
    (managed / "node").write_text("#!/bin/sh\n"), (managed / "node").chmod(0o755)
    assert launcher.pi_path(bare) == f"{managed}:{bare}"
    other = tmp_path / "nodejs"; other.mkdir()
    (other / "node").write_text("#!/bin/sh\n"), (other / "node").chmod(0o755)
    monkeypatch.setenv("PI_NODE_BIN", str(other))
    assert launcher.pi_path(bare) == f"{other}:{bare}"
    assert launcher.pi_path(f"{other}:{bare}") == f"{other}:{bare}"   # already has one: untouched


def test_a_pi_run_without_node_says_so(prof, tmp_path, monkeypatch):
    """No node anywhere (the reconciler's PATH, no PI_NODE_BIN, no managed node): the run fails with a clear reason,
    never a bare `erreur (code 127)`."""
    monkeypatch.setattr(launcher, "local_models", lambda: {"qwen-x": {"label": "Qwen X"}})
    monkeypatch.setenv("LOCAL_MODEL_URL", "http://127.0.0.1:9/")
    monkeypatch.setenv("LOCAL_MODEL", "qwen-x")
    monkeypatch.setenv("PI_BIN", str(tmp_path / "pi"))   # never reached: node is missing first
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("PI_NODE_BIN", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "sbin"))   # no node, whatever this machine has in /usr/bin
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "logs")
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: None)
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set launch_engine='qwen-x' where id=?", (tid,))
    prof.commit()
    with pytest.raises(RuntimeError, match="node not found"):
        launcher.run(tid)
    last = prof.execute("select message from events where kind='launch' order by id desc").fetchone()[0]
    assert "node not found" in last and prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == "erreur"


def test_mon_claude_is_anthropic_only():
    assert set(k for k in launcher.ENGINES if k.endswith("-moi")) == {"sonnet-moi", "haiku-moi"}
    for k in ("deepseek", "luna", "local", "local-rtx", "local-igpu"):
        assert f"{k}-moi" not in launcher.ENGINES
    for k in ("sonnet-moi", "haiku-moi"):
        assert launcher.harness(k) == "claude" and launcher.full(k)


def test_the_local_model_runs_one_task_at_a_time(prof, no_spawn):
    a, b = (service.add_task(prof, "p", g, [s]) for g, s in (("a", "a.fr"), ("b", "b.fr")))
    for t in (a, b):
        service.request_launch(prof, t, "local")
    assert launcher.tick(prof) == [a]   # one llama-server slot: b waits
    c = service.add_task(prof, "p", "c", ["c.fr"])
    service.request_launch(prof, c, "haiku")
    assert launcher.tick(prof) == [c]   # another engine is not held back
    d = service.add_task(prof, "p", "d", ["d.fr"])
    service.request_launch(prof, d, "local-igpu")
    assert launcher.tick(prof) == []    # one Qwen 35B at a time in llama-swap, whichever GPU


def test_tasks_with_no_known_site_run_one_per_profile(prof, no_spawn):
    """Audit M6: two back-office tasks on one profile, no --sites, could both drive x.com from this IP. The sites are read
    from the goal; a task that names none holds its profile; a task on the proxy holds nothing."""
    prof.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('q',9302,6302,?)", (time.time(),))
    a = service.add_task(prof, "p", "poster sur x.com")
    b = service.add_task(prof, "p", "lire x.com et répondre", ["linkedin.com"])   # x.com is in the goal: it counts
    c = service.add_task(prof, "p", "sans site")
    d = service.add_task(prof, "p", "sans site non plus")
    e = service.add_task(prof, "q", "autre profil, sans site")
    f = service.add_task(prof, "p", "sur le proxy", ["x.com"])
    prof.execute("update tasks set egress='proxy' where id=?", (f,))
    for t in (a, b, c, d, e, f):
        service.request_launch(prof, t)
    assert launcher.tick(prof) == [a, c, e]   # b waits for x.com, d for its profile; f would run (own IP) but the cap is 3
    assert set(launcher._holds(prof.execute("select * from tasks where id=?", (f,)).fetchone())) == set()
    assert launcher._holds(prof.execute("select * from tasks where id=?", (b,)).fetchone()) == {"linkedin.com", "x.com"}


def test_a_quiet_task_never_reaches_the_phone(prof, monkeypatch):
    from browsie import cli
    sent = []
    monkeypatch.setattr(cli, "notify", lambda *a, **k: sent.append(a))
    tid = service.add_task(prof, "p", "g", quiet=True)
    cli.set_status(prof, tid, "a_verifier")
    loud = service.add_task(prof, "p", "g")
    cli.set_status(prof, loud, "a_verifier")
    assert [s[0] for s in sent] == ["👀 p wants you to check this"]


def test_a_task_someone_drives_is_never_launched(prof):
    """en_cours: the autopilot, a terminal or another run holds its worker; a second driver would fight it."""
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set status='en_cours' where id=?", (tid,))
    prof.commit()
    with pytest.raises(service.Refused):
        service.request_launch(prof, tid, "haiku")
    for status in ("login", "a_verifier"):   # a human step done, a result to check: Claude may take it up
        prof.execute("update tasks set status=?, launch='' where id=?", (status, tid))
        prof.commit()
        service.request_launch(prof, tid, "haiku")


def test_the_backoffice_shows_the_engines_the_host_published(prof):
    """The container cannot see llama-swap: /api/engines shows what the host reconciler published in meta."""
    from browsie import db as _db
    _db.set_meta(prof, "engines", {"zz": {"label": "Zed", "harness": "pi"}})
    assert [(e["key"], e["harness"]) for e in app.engines()] == [("zz", "pi")]


def test_a_local_model_the_host_published_can_be_launched_from_the_container(prof, monkeypatch):
    """The container cannot see llama-swap, so the « Lancer avec » list it shows is the one the host published
    (meta `engines`). Picking one of its Qwens must be accepted: only the host resolves the model id, at tick()."""
    from browsie import db as _db
    monkeypatch.setattr(launcher, "local_models", lambda: {})   # the container: no llama-swap, no route to it
    entry = {"label": "Local model · Qwen3.8-Flash-Next 180B ablitéré (Strata, RTX + CPU)", "harness": "pi",
             "local": True, "max": 1, "pool": "qwen", "gpu": "rtx"}
    _db.set_meta(prof, "engines", {**launcher.engines(), "local": entry})
    tid = service.add_task(prof, "p", "g")
    service.request_launch(prof, tid, "local")
    row = prof.execute("select launch, launch_engine from tasks where id=?", (tid,)).fetchone()
    assert (row["launch"], row["launch_engine"]) == ("demandee", "local")
    tid = service.add_task(prof, "p", "g")
    service.request_launch(prof, tid, "qwen3.8-flash-next")   # an older physical id: recorded as `local`, never pinned
    assert prof.execute("select launch_engine from tasks where id=?", (tid,)).fetchone()[0] == "local"


def test_an_instance_can_offer_only_the_local_engine(prof, monkeypatch):
    """LAUNCH_ENGINES=local (the private instance): Claude/opencode are never offered, and pi stays the default."""
    import importlib
    monkeypatch.setenv("LAUNCH_ENGINES", "local")
    Path(os.environ["BROWSIE_CONFIG"]).write_text('[use]\nrun = "local"\n')
    try:
        mod = importlib.reload(launcher)
        monkeypatch.setattr(mod, "local_models", lambda: {"qwen-x": {"label": "Qwen X"}})
        monkeypatch.setenv("LOCAL_MODEL_URL", "http://127.0.0.1:9/")
        monkeypatch.setenv("LOCAL_MODEL", "qwen-x")
        assert mod.default_engine() == "local"
        offered = mod.engines()
        assert offered == {"local": offered["local"]}
        assert offered["local"]["harness"] == "pi"
        assert "sonnet" not in offered and "deepseek" not in offered
        assert [e["key"] for e in app.engines()] == ["local"]
        assert all(e["harness"] == "pi" for e in app.engines())
    finally:
        monkeypatch.delenv("LAUNCH_ENGINES")
        importlib.reload(launcher)


def _host(monkeypatch, tmp_path):
    """The host side of a stop/delete, without a reconciler pass or real processes."""
    from browsie import cli, reconciler
    monkeypatch.setattr(reconciler, "reconcile_once", lambda: None)
    monkeypatch.setattr(launcher, "DATA", tmp_path)
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "claude")
    killed = []
    monkeypatch.setattr(launcher, "task_processes", lambda tid: [])
    monkeypatch.setattr(launcher.os, "kill", lambda pid, sig: killed.append(pid))
    return killed


def test_stop_ends_the_task_annulee_and_kills_its_runs(prof, monkeypatch, tmp_path):
    killed = _host(monkeypatch, tmp_path)
    monkeypatch.setattr(launcher, "task_processes", lambda tid: [4242])
    tid = app.create_task(app.NewTask(identity="p", goal="g"))["id"]
    prof.execute("update tasks set status='en_cours' where id=?", (tid,))
    prof.commit()
    assert app.stop_task(tid) == {"id": tid, "wish": "stop"}   # the back-office only records the wish
    assert prof.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "en_cours"
    with pytest.raises(Exception) as e:   # asked twice
        app.stop_task(tid)
    assert e.value.status_code == 422
    assert launcher.wishes(prof) == [f"task {tid} stopped"]
    assert killed == [4242]
    assert tuple(prof.execute("select status, wish from tasks where id=?", (tid,)).fetchone()) == ("annulee", "")
    with pytest.raises(service.Refused):   # an ended task has nothing to stop
        service.request_stop(prof, tid)


def test_delete_waits_for_its_runs_then_removes_everything(prof, monkeypatch, tmp_path):
    _host(monkeypatch, tmp_path)
    tid = app.create_task(app.NewTask(identity="p", goal="g"))["id"]
    other = app.create_task(app.NewTask(identity="p", goal="h"))["id"]
    for d in (tmp_path / "shots" / str(tid), tmp_path / "files" / str(tid)):
        d.mkdir(parents=True)
        (d / "x.jpg").write_text("x")
    (tmp_path / "pages").mkdir()
    (tmp_path / "pages" / f"{tid}.jsonl.gz").write_text("x")
    with pytest.raises(Exception) as e:   # a task still going is stopped first, never deleted
        app.delete_task(tid)
    assert e.value.status_code == 422
    prof.execute("update tasks set status='termine' where id=?", (tid,))
    prof.commit()
    alive = [777]   # a run killed by « Arrêter » still writes its last event: the delete waits for it
    monkeypatch.setattr(launcher, "task_processes", lambda t: list(alive) if t == tid else [])
    app.delete_task(tid)
    assert launcher.wishes(prof) == []
    alive.clear()
    assert launcher.wishes(prof) == [f"task {tid} deleted"]
    assert not prof.execute("select 1 from tasks where id=?", (tid,)).fetchone()
    assert not prof.execute("select 1 from events where task_id=?", (tid,)).fetchone()
    assert not any((tmp_path / p).exists() for p in (f"shots/{tid}", f"files/{tid}", f"pages/{tid}.jsonl.gz"))
    assert prof.execute("select status from tasks where id=?", (other,)).fetchone()[0] == "en_attente"   # untouched


def test_task_processes_finds_only_this_tasks_admin_commands():
    import subprocess, sys
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "x/admin", "read", "987654"])
    q = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "x/admin", "read", "9876540"])
    try:
        time.sleep(0.2)
        assert launcher.task_processes(987654) == [p.pid]
    finally:
        p.kill(); q.kill()


# ---- a consigne added to a task (service.request_followup) ----------------------------------------------------------

def _fake_claude(tmp_path, monkeypatch, sid="11111111-2222-3333-4444-555555555555"):
    """A fake `claude` that keeps its prompt and its arguments, and answers with session `sid`."""
    fake = tmp_path / "claude"
    fake.write_text('#!/bin/sh\necho "$@" > "$(dirname "$0")/args.txt"\ncat > "$(dirname "$0")/prompt.txt"\n'
                    f'echo \'{{"type":"result","is_error":false,"result":"ok","num_turns":2,"session_id":"{sid}"}}\'\n')
    fake.chmod(0o755)
    monkeypatch.setenv("CLAUDE_BIN", str(fake))
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "logs")
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: None)
    return sid


def test_a_consigne_on_an_ended_task_resumes_its_session(prof, no_spawn, tmp_path, monkeypatch):
    from browsie import reconciler
    monkeypatch.setattr(reconciler, "reconcile_once", lambda: None)
    sid = _fake_claude(tmp_path, monkeypatch)
    monkeypatch.setattr(launcher.Path, "home", staticmethod(lambda: tmp_path))
    (tmp_path / ".claude" / "projects" / "x").mkdir(parents=True)
    (tmp_path / ".claude" / "projects" / "x" / f"{sid}.jsonl").write_text("{}")
    tid = service.add_task(prof, "p", "Prépare un post reddit")
    db.add_event(prof, tid, "launch", f"Claude Sonnet 5.5: finished in 9 s · resume in the terminal: cd /h && claude --resume {sid}")
    prof.execute("update tasks set status='termine', launch='finie', launch_engine='sonnet' where id=?", (tid,))
    prof.commit()
    assert app.followup_task(tid, app.Followup(text="Change le titre"))["engine"] == "sonnet"
    assert launcher.tick(prof) == [tid]   # an ended task with a consigne is launched, not cancelled
    assert launcher.run(tid) == 0
    args, prompt = (tmp_path / "args.txt").read_text(), (tmp_path / "prompt.txt").read_text()
    assert f"--resume {sid}" in args and "Change le titre" in prompt and "browsie" in prompt
    t = prof.execute("select status, followup, launch from tasks where id=?", (tid,)).fetchone()
    assert (t["status"], t["followup"], t["launch"]) == ("en_cours", "", "finie")
    assert prof.execute("select count(*) from events where task_id=? and kind='consigne'", (tid,)).fetchone()[0] == 1


def test_without_its_session_a_consigne_starts_fresh_with_the_goal(prof, tmp_path, monkeypatch):
    _fake_claude(tmp_path, monkeypatch)
    monkeypatch.setattr(launcher.Path, "home", staticmethod(lambda: tmp_path))   # no session file on this machine
    tid = service.add_task(prof, "p", "Relève les prix")
    prof.execute("update tasks set launch_engine='sonnet' where id=?", (tid,))
    prof.commit()
    db.add_event(prof, tid, "launch", "fini · claude --resume 99999999-2222-3333-4444-555555555555")
    service.request_followup(prof, tid, "Ajoute les kilométrages")
    assert launcher.run(tid) == 0
    args, prompt = (tmp_path / "args.txt").read_text(), (tmp_path / "prompt.txt").read_text()
    assert "--resume" not in args and "Relève les prix" in prompt and "Ajoute les kilométrages" in prompt


def test_a_consigne_during_a_run_waits_for_its_end(prof, no_spawn):
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set launch='en_cours', launch_at=? where id=?", (time.time(), tid))
    prof.commit()
    service.request_followup(prof, tid, "une")
    service.request_followup(prof, tid, "deux")
    assert prof.execute("select launch, followup from tasks where id=?", (tid,)).fetchone()[:] == ("en_cours", "une\n\ndeux")
    assert launcher.tick(prof) == []   # the run in progress keeps going
    prof.execute("update tasks set launch='finie' where id=?", (tid,))
    prof.commit()
    assert launcher.tick(prof) == [tid]


def test_a_consigne_is_refused_empty_or_on_a_task_being_stopped(prof):
    tid = service.add_task(prof, "p", "g")
    with pytest.raises(service.Refused):
        service.request_followup(prof, tid, "  ")
    prof.execute("update tasks set wish='stop' where id=?", (tid,))
    prof.commit()
    with pytest.raises(service.Refused):
        service.request_followup(prof, tid, "go")
    assert "Bash(bin/admin task followup:*)" in launcher.command(tid, "sonnet")   # a run never re-asks itself
    assert "command(bin/admin task followup)" in json.loads(launcher.command(tid)[launcher.command(tid).index("--settings") + 1])["permissions"]["deny"]


def test_a_stop_drops_the_waiting_consigne(prof, monkeypatch, tmp_path):
    _host(monkeypatch, tmp_path)
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set launch='en_cours', launch_at=? where id=?", (time.time(), tid))
    prof.commit()
    service.request_followup(prof, tid, "encore")
    service.request_stop(prof, tid)
    launcher.wishes(prof)
    prof.execute("update tasks set launch='finie' where id=?", (tid,))
    prof.commit()
    assert prof.execute("select followup from tasks where id=?", (tid,)).fetchone()[0] == ""
    launcher._children.clear()
    monkeypatch.setattr(launcher, "_start", lambda tid: None)
    assert launcher.tick(prof) == []   # the stopped task does not start again


def test_a_consigne_claude_never_got_waits_again_and_is_not_retried_in_a_loop(prof, no_spawn, monkeypatch):
    tid = service.add_task(prof, "p", "g")
    service.request_followup(prof, tid, "encore")
    monkeypatch.setattr(launcher, "_run", lambda *a: (_ for _ in ()).throw(ValueError("LOCAL_MODEL_URL manque")))
    with pytest.raises(ValueError):
        launcher.run(tid)
    assert tuple(prof.execute("select launch, followup from tasks where id=?", (tid,)).fetchone()) == ("erreur", "encore")
    assert launcher.tick(prof) == [tid]   # retried ONCE (audit M3: a consigne after a failed run was never taken)
    assert "retried" in prof.execute("select message from events where task_id=? and kind='launch' order by id desc limit 1",
                                      (tid,)).fetchone()[0]
    with pytest.raises(ValueError):
        launcher.run(tid)
    assert launcher.tick(prof) == []   # the second error is not retried on every pass; a new consigne asks again
    service.request_followup(prof, tid, "une autre")
    prof.execute("update tasks set launch='erreur' where id=?", (tid,))   # as if its run failed again
    prof.commit()
    assert launcher.tick(prof) == [tid]   # a new consigne gets its one retry


def test_a_human_step_during_a_run_relaunches_when_the_run_ends(prof, no_spawn, monkeypatch):
    """Audit M5: « C'est fait » while Claude finishes its turn saw the run, did not relaunch, and the run's end wrote
    « fini »: a task en_cours with nobody on it. human.resume_pilot leaves a follow-up; tick asks Claude again after
    the run ends, whether it ended finie or erreur."""
    from browsie import human
    for end in ("finie", "erreur"):
        tid = service.add_task(prof, "p", f"g {end}", [f"{end}.fr"])
        prof.execute("update tasks set status='login', detail='connexion requise sur https://a.fr/login', launch='en_cours', "
                     "launch_engine='haiku', launch_at=? where id=?", (time.time(), tid))
        prof.commit()
        assert "end of its turn" in human.step_done(prof, tid, "le test")
        t = prof.execute("select status, launch, followup from tasks where id=?", (tid,)).fetchone()
        assert t["status"] == "en_cours" and t["launch"] == "en_cours" and "done by hand" in t["followup"]
        assert launcher.tick(prof) == []   # the run still goes
        prof.execute("update tasks set launch=?, launch_at=? where id=?", (end, time.time(), tid))   # its end
        prof.commit()
        assert launcher.tick(prof) == [tid], end
        assert prof.execute("select launch, launch_engine from tasks where id=?", (tid,)).fetchone()[1] == "haiku"


def test_an_en_cours_task_without_a_pilot_can_be_resumed(prof):
    """Audit M3: `en_cours` with no live pilot had no button. db.can_resume is the one rule: no Claude asked or running,
    nothing written on the task for RESUME_AFTER seconds."""
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set status='en_cours', updated_at=? where id=?", (time.time(), tid))
    prof.commit()
    with pytest.raises(service.Refused, match="already driving"):
        service.request_launch(prof, tid)
    prof.execute("update tasks set updated_at=? where id=?", (time.time() - db.RESUME_AFTER - 1, tid))
    prof.commit()
    t = prof.execute("select * from tasks where id=?", (tid,)).fetchone()
    assert db.can_resume(t)
    service.request_launch(prof, tid, "haiku")
    assert prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == "demandee"
    assert not db.can_resume(prof.execute("select * from tasks where id=?", (tid,)).fetchone())   # asked: not twice


def test_the_engine_of_a_running_task_is_not_changed_under_it(prof):
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set launch='en_cours', launch_engine='sonnet' where id=?", (tid,))
    prof.commit()
    with pytest.raises(service.Refused):
        service.request_followup(prof, tid, "go", "local")
    assert service.request_followup(prof, tid, "go", "sonnet") == "sonnet"


def test_my_claude_loads_the_profiles_space_and_the_sandbox_never(tmp_path, monkeypatch):
    from browsie import runtime
    monkeypatch.setattr(runtime, "WORKSPACES", tmp_path / "workspaces")
    assert launcher.command(7, "sonnet-moi", "p") == launcher.command(7, "sonnet-moi")   # no space yet: nothing added
    d = runtime.workspace("p")
    assert (d / "CLAUDE.md").read_text().startswith("# Profile p") and (d / ".claude" / "skills").is_dir()
    cmd = launcher.command(7, "sonnet-moi", "p")
    assert f"--add-dir={d}" in cmd and not any(x.startswith("--mcp-config") for x in cmd)
    (d / ".mcp.json").write_text("{}")
    assert f"--mcp-config={d / '.mcp.json'}" in launcher.command(7, "sonnet-moi", "p")
    assert launcher.command(7, "sonnet", "p") == launcher.command(7, "sonnet")   # the sandbox: never the space
    (d / "CLAUDE.md").write_text("mine")
    runtime.workspace("p")
    assert (d / "CLAUDE.md").read_text() == "mine"   # never rewritten


def test_a_terminal_session_is_noted_once_and_never_for_a_launched_run(prof, tmp_path, monkeypatch):
    from browsie import cli
    tid = prof.execute("insert into tasks (identity,goal,created_at,updated_at) values ('p','g',0,0)").lastrowid
    sid = "abcdef01-2222-3333-4444-555555555555"
    monkeypatch.setattr(launcher.Path, "home", lambda: tmp_path)
    (tmp_path / ".claude" / "projects" / "-srv").mkdir(parents=True)
    (tmp_path / ".claude" / "projects" / "-srv" / f"{sid}.jsonl").write_text('{"type":"x"}\n{"cwd":"/srv"}\n')
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", sid)
    monkeypatch.setenv("BROWSIE_LAUNCHED", "3")
    cli.note_terminal_session(prof, tid)
    monkeypatch.delenv("BROWSIE_LAUNCHED")
    cli.note_terminal_session(prof, tid)
    cli.note_terminal_session(prof, tid)
    msgs = [r[0] for r in prof.execute("select message from events where task_id=? and kind='session'", (tid,))]
    assert msgs == [f"Claude session from the terminal · resume: cd /srv && claude --resume {sid}"]


def test_a_profile_borrows_only_the_skills_it_picked(tmp_path, monkeypatch):
    from browsie import runtime
    main = tmp_path / "main"
    for n, d in (("alpha", "Does A"), ("beta", "Does B")):
        (main / n).mkdir(parents=True)
        (main / n / "SKILL.md").write_text(f"---\nname: {n}\ndescription: {d}\n---\nbody")
    (main / "not-a-skill").mkdir()
    monkeypatch.setattr(runtime, "MAIN_SKILLS", main)
    monkeypatch.setattr(runtime, "WORKSPACES", tmp_path / "workspaces")
    assert runtime.main_skills() == [{"name": "alpha", "description": "Does A", "source": "à toi"},
                                     {"name": "beta", "description": "Does B", "source": "à toi"}]
    dest = runtime.workspace("p") / ".claude" / "skills"
    (dest / "mine").mkdir()   # written by hand: never touched
    runtime.sync_skills("p", ["alpha", "beta", "ghost"])
    assert sorted(x.name for x in dest.iterdir()) == ["alpha", "beta", "mine"] and (dest / "alpha" / "SKILL.md").is_file()
    runtime.sync_skills("p", ["beta"])
    assert sorted(x.name for x in dest.iterdir()) == ["beta", "mine"]
    runtime.sync_skills("p", [])
    assert [x.name for x in dest.iterdir()] == ["mine"] and (main / "beta" / "SKILL.md").is_file()   # originals kept


def test_skills_of_the_account_and_enabled_plugins_are_offered_too(tmp_path, monkeypatch):
    import json
    from browsie import runtime
    claude = tmp_path / ".claude"
    def skill(d, desc):
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"---\ndescription: {desc}\n---\n")
    skill(claude / "skills" / "mine", "Own")
    skill(claude / "skills" / "synced" / "acct" / "docx", "Word")
    skill(claude / "skills" / "synced" / "acct" / "mine", "Shadowed")   # same name as an own skill: the own one wins
    for plugin, on in (("stripe", True), ("off", False)):
        skill(claude / "plugins" / "cache" / plugin / "1.0" / "skills" / f"{plugin}-docs", plugin)
    (claude / "settings.json").write_text(json.dumps({"enabledPlugins": {"stripe@x": True, "off@x": False}}))
    (claude / "plugins" / "installed_plugins.json").write_text(json.dumps({"plugins": {
        p: [{"scope": "user", "installPath": str(claude / "plugins" / "cache" / p.split("@")[0] / "1.0")}] for p in ("stripe@x", "off@x")}}))
    monkeypatch.setattr(runtime, "MAIN_SKILLS", claude / "skills")
    monkeypatch.setattr(runtime, "WORKSPACES", tmp_path / "workspaces")
    assert [(s["name"], s["source"], s["description"]) for s in runtime.main_skills()] == [
        ("docx", "claude.ai account", "Word"), ("mine", "à toi", "Own"), ("stripe-docs", "plugin stripe", "stripe")]
    runtime.sync_skills("p", ["docx", "stripe-docs"])
    dest = runtime.workspace("p") / ".claude" / "skills"
    assert (dest / "docx" / "SKILL.md").is_file() and (dest / "stripe-docs" / "SKILL.md").is_file()
    # the plugin moves to a new version folder: the link follows
    skill(claude / "plugins" / "cache" / "stripe" / "2.0" / "skills" / "stripe-docs", "v2")
    (claude / "plugins" / "installed_plugins.json").write_text(json.dumps({"plugins": {
        "stripe@x": [{"scope": "user", "installPath": str(claude / "plugins" / "cache" / "stripe" / "2.0")}]}}))
    runtime.sync_skills("p", ["docx", "stripe-docs"])
    assert "v2" in (dest / "stripe-docs" / "SKILL.md").read_text()


def test_skills_wish_is_stored_and_listed(prof):
    assert service.set_skills(prof, "p", ["b", "a", "b"]) == ["a", "b"]
    assert service.list_profiles(prof)[0]["skills"] == ["a", "b"]
    with pytest.raises(service.Refused):
        service.set_skills(prof, "p", ["../x"])


def test_reconciler_nap_wakes_on_a_new_wish_only(tmpdb):
    """« Envoyer » / « Lancer » no longer wait out the 3 s sleep; a wish already waiting (profile busy) never spins it."""
    import threading
    import time
    from browsie import db, reconciler
    tmpdb.execute("insert into tasks(identity, goal, status, launch, launch_at, created_at, updated_at) "
                  "values ('a', 'g', 'en_attente', 'demandee', 1, 0, 0)")
    tmpdb.commit()
    t = time.monotonic()
    reconciler._nap(0.6)
    assert time.monotonic() - t >= 0.55

    def wish():
        time.sleep(0.3)
        c = db.connect()
        c.execute("update tasks set wish='stop' where id=1")
        c.commit()
        c.close()
    threading.Thread(target=wish).start()
    t = time.monotonic()
    reconciler._nap(5.0)
    assert time.monotonic() - t < 1.5


def test_every_local_caller_goes_through_the_resolver(monkeypatch, prof):
    """The orchestrator under pi (« local » suggested in Réglages), the autopilot's local brain on the same llama-swap,
    an entry offered without LOCAL_MODEL, and old keys rewritten in the database: none names a model that unloads."""
    from browsie import brain, db as _db
    monkeypatch.setenv("LOCAL_MODEL_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("LOCAL_MODEL", "qwen3.8")
    monkeypatch.setattr(launcher, "local_models", lambda: {"qwen3.8-27b-ablit": {"label": "27B"}})
    monkeypatch.setattr(launcher, "_selectors", lambda: _SEL)
    monkeypatch.setattr(launcher, "_running", lambda: [])
    sent = {}
    class _Resp:
        def __enter__(self):
            import io, json as _json
            return io.BytesIO(_json.dumps({"choices": [{"message": {"content": "{}"}}], "usage": {}}).encode())
        def __exit__(self, *a):
            return False
    def _urlopen(req, timeout=0):
        import json as _json
        sent.update(_json.loads(req.data))
        return _Resp()
    monkeypatch.setattr(brain.urllib.request, "urlopen", _urlopen)
    monkeypatch.setenv("BRAIN_LOCAL_URL", "http://127.0.0.1:9/v1")
    brain.complete(brain.Spec("qwen3.8-flash-next-ablit", brain.LOCAL, "off"), [{"role": "user", "content": "x"}], "")
    assert sent["model"] == "qwen3.8"
    monkeypatch.setenv("BRAIN_LOCAL_URL", "http://127.0.0.1:1234/v1")   # another server (LM Studio): its own names
    brain.complete(brain.Spec("qwen3.6-35b-a3b", brain.LOCAL, "off"), [{"role": "user", "content": "x"}], "")
    assert sent["model"] == "qwen3.6-35b-a3b"
    monkeypatch.delenv("LOCAL_MODEL")
    assert launcher.engines()["local"]["label"] == "Local model · 27B"   # a loaded model is offered without a default
    tids = [service.add_task(prof, "p", "g") for _ in range(3)]
    for tid, key in zip(tids, ("local-rtx", "qwen3.8-flash-next", "sonnet")):
        prof.execute("update tasks set launch_engine=? where id=?", (key, tid))
    prof.commit()
    _db.migrate(prof)
    assert [r[0] for r in prof.execute(f"select launch_engine from tasks where id in ({','.join('?' * 3)}) order by id",
                                         tids)] == ["local", "local", "sonnet"]


def test_the_container_checks_the_gpu_of_the_local_model_the_host_published(prof, monkeypatch):
    """The back-office cannot see llama-swap: the GPU check uses the `local` entry the host published (a Qwen on the
    iGPU with Jev clicks is fine), not the generic fallback."""
    from browsie import db as _db
    monkeypatch.delenv("LOCAL_MODEL_URL", raising=False)   # the container: no route to llama-swap
    _db.set_meta(prof, "engines", {"local": {"label": "Local model · 3.6 iGPU", "harness": "pi", "local": True,
                                             "max": 1, "pool": "qwen", "gpu": "igpu"}})
    tid = service.add_task(prof, "p", "a")
    service.request_launch(prof, tid, "local")
    assert service.engine_lookup(prof, "local-rtx")["label"] == "Local model · 3.6 iGPU"


def test_the_reader_under_pi_asks_for_the_loaded_model(monkeypatch, tmp_path):
    """« Modèle qui lit les demandes » under pi: « local » (suggested by the field), an old id or nothing all give the
    name that answers with the loaded model."""
    from browsie import orchestrator, runtime
    monkeypatch.undo()   # the real config(), not the tests' « no reader »
    monkeypatch.setattr(runtime, "ENV_FILE", tmp_path / "no.env")
    monkeypatch.setenv("LOCAL_MODEL_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("LOCAL_MODEL", "qwen3.8")
    monkeypatch.setattr(launcher, "local_models", lambda: {"qwen3.8-flash-next": {"label": "Strata"}})
    monkeypatch.setattr(launcher, "_selectors", lambda: _SEL)
    monkeypatch.setenv("ORCHESTRATOR_HARNESS", "pi")
    for asked in ("local", "qwen3.8-flash-next", "qwen3.8-27b-ablit", ""):
        monkeypatch.setenv("ORCHESTRATOR_MODEL", asked)
        assert orchestrator.config() == ("pi", "qwen3.8")


# ---- the subscription's usage limit (limite-claude): a wait, not an error --------------------------------------------

LIMITE = launcher._limite()
needs_limite = pytest.mark.skipif(LIMITE is None, reason="bin/limite-claude absent on this machine")


def _fake_limit_claude(tmp_path, monkeypatch, result: str, *, is_error=True, code=1, status=429):
    fake = tmp_path / "claude"
    line = json.dumps({"type": "result", "subtype": "success", "is_error": is_error, "api_error_status": status,
                       "result": result, "session_id": "abc-123"})
    (tmp_path / "answer.json").write_text(line + "\n")   # a file: the message has an apostrophe
    fake.write_text(f'#!/bin/sh\ncat > /dev/null\ncat "$(dirname "$0")/answer.json"\nexit {code}\n')
    fake.chmod(0o755)
    monkeypatch.setenv("CLAUDE_BIN", str(fake))
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "logs")


@needs_limite
@pytest.mark.parametrize("message, label", [
    ("You've hit your 5-hour limit · resets 9:50pm (Europe/Paris)", "5-hour limit"),
    ("You've hit your session limit · resets 8:50pm (Europe/Paris)", "session limit"),
    ("You've hit your weekly limit · resets Nov 25", "weekly limit"),
    ("You've hit your weekly limit · resets Nov 25, 6pm (Europe/Paris)", "weekly limit"),
])
def test_a_usage_limit_is_a_wait_not_an_error(prof, tmp_path, monkeypatch, no_spawn, message, label):
    _fake_limit_claude(tmp_path, monkeypatch, message)
    sent = []
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: sent.append(a))
    tid = service.add_task(prof, "p", "Prix des Golf 6")
    prof.execute("update tasks set launch_engine='sonnet' where id=?", (tid,))
    prof.commit()
    before = time.time()
    assert launcher.run(tid) == 0
    row = prof.execute("select launch, launch_at, followup from tasks where id=?", (tid,)).fetchone()
    assert row["launch"] == "demandee" and row["launch_at"] > before + 60   # asked again, for after the reset
    assert "usage limit stopped your previous run" in row["followup"]
    ev = [r[0] for r in prof.execute("select message from events where task_id=? and kind='launch' order by id", (tid,))]
    assert ev[-1].startswith(f"Claude usage limit ({label}): resumes at "), ev[-1]
    assert "error" not in ev[-1] and not sent   # nothing on the phone
    assert launcher.tick(prof) == []   # not before the reset...
    prof.execute("update tasks set launch_at=? where id=?", (time.time() - 1, tid))
    prof.commit()
    assert launcher.tick(prof) == [tid]   # ...then it starts by itself
    assert no_spawn == [tid]


@needs_limite
def test_the_followup_note_is_not_stacked_when_the_limit_hits_again(prof, tmp_path, monkeypatch):
    _fake_limit_claude(tmp_path, monkeypatch, "You've hit your 5-hour limit · resets 9:50pm (Europe/Paris)")
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set launch_engine='sonnet' where id=?", (tid,))
    prof.commit()
    launcher.run(tid)
    prof.execute("update tasks set launch='demandee' where id=?", (tid,))
    prof.commit()
    launcher.run(tid)
    row = prof.execute("select followup from tasks where id=?", (tid,)).fetchone()
    assert row[0].count("usage limit stopped") == 1


@needs_limite
def test_an_unknown_error_stays_an_ordinary_error(prof, tmp_path, monkeypatch):
    _fake_limit_claude(tmp_path, monkeypatch, "Something else broke", status=500)
    sent = []
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: sent.append(a))
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set launch_engine='sonnet' where id=?", (tid,))
    prof.commit()
    assert launcher.run(tid) == 1
    assert prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == "erreur"
    assert "error (code 1)" in prof.execute("select message from events where kind='launch' order by id desc").fetchone()[0]
    assert sent   # the phone hears about a real failure


@needs_limite
def test_a_text_that_quotes_the_limit_message_is_not_a_limit(prof, tmp_path, monkeypatch):
    _fake_limit_claude(tmp_path, monkeypatch, "Done. The page said: You've hit your 5-hour limit · resets 9:50pm", is_error=False, code=0, status=200)
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set launch_engine='sonnet' where id=?", (tid,))
    prof.commit()
    assert launcher.run(tid) == 0
    assert prof.execute("select launch, launch_at from tasks where id=?", (tid,)).fetchone()[0] == "finie"
    assert "finished" in prof.execute("select message from events where kind='launch' order by id desc").fetchone()[0]


def test_without_limite_claude_a_limit_is_the_old_error(prof, tmp_path, monkeypatch):
    monkeypatch.setenv("LIMITE_CLAUDE_BIN", str(tmp_path / "absent"))
    _fake_limit_claude(tmp_path, monkeypatch, "You've hit your 5-hour limit · resets 9:50pm (Europe/Paris)")
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: None)
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set launch_engine='sonnet' where id=?", (tid,))
    prof.commit()
    assert launcher.run(tid) == 1
    assert prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == "erreur"


def test_a_launch_asked_for_later_is_not_started_before_its_time(prof, no_spawn):
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set launch='demandee', launch_at=? where id=?", (time.time() + 3600, tid))
    prof.commit()
    assert launcher.tick(prof) == []
    assert prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == "demandee"


@needs_limite
def test_one_shot_raises_a_typed_error_with_the_reset_time(tmp_path, monkeypatch):
    _fake_limit_claude(tmp_path, monkeypatch, "You've hit your 5-hour limit · resets 9:50pm (Europe/Paris)")
    with pytest.raises(launcher.ClaudeLimitReached) as e:
        launcher.one_shot("claude", "haiku", "sys", "hello")
    assert isinstance(e.value, RuntimeError) and e.value.reprise > time.time()
    assert str(e.value).startswith("Claude usage limit (5-hour limit): resumes at ")


@needs_limite
def test_one_shot_success_and_ordinary_error(tmp_path, monkeypatch):
    _fake_limit_claude(tmp_path, monkeypatch, "hello", is_error=False, code=0, status=200)
    assert launcher.one_shot("claude", "haiku", "sys", "hi")[0] == "hello"
    _fake_limit_claude(tmp_path, monkeypatch, "Boom", status=500)
    with pytest.raises(RuntimeError) as e:
        launcher.one_shot("claude", "haiku", "sys", "hi")
    assert not isinstance(e.value, launcher.ClaudeLimitReached) and "Boom" in str(e.value)


def _waiting_for_reset(prof, hours=3):
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set launch='demandee', launch_engine='sonnet', launch_at=?, followup='(automatic message) limit' "
                 "where id=?", (time.time() + hours * 3600, tid))
    prof.commit()
    return tid


def test_a_manual_run_during_the_wait_starts_now_with_the_engine_chosen(prof, no_spawn):
    tid = _waiting_for_reset(prof)
    service.request_launch(prof, tid, "haiku")
    row = prof.execute("select launch, launch_engine, launch_at from tasks where id=?", (tid,)).fetchone()
    assert row["launch_engine"] == "haiku" and row["launch_at"] <= time.time()
    assert launcher.tick(prof) == [tid]


def test_a_followup_during_the_wait_starts_now(prof, no_spawn):
    tid = _waiting_for_reset(prof)
    service.request_followup(prof, tid, "regarde aussi sur autoscout24.de")
    assert prof.execute("select launch_at from tasks where id=?", (tid,)).fetchone()[0] <= time.time()
    assert launcher.tick(prof) == [tid]


def test_an_ordinary_demandee_is_still_refused_twice(prof, no_spawn):
    tid = service.add_task(prof, "p", "g")
    service.request_launch(prof, tid, "sonnet")
    with pytest.raises(service.Refused, match="already requested"):
        service.request_launch(prof, tid, "sonnet")


def test_a_human_step_during_the_wait_says_when_the_run_starts(prof):
    from browsie import human
    tid = _waiting_for_reset(prof)
    t = prof.execute("select * from tasks where id=?", (tid,)).fetchone()
    said = human.resume_pilot(prof, t, "login done", "the test")
    assert "usage limit resets, at" in said and "end of its turn" not in said
    assert prof.execute("select launch_at from tasks where id=?", (tid,)).fetchone()[0] > time.time() + 3600


@needs_limite
def test_the_limit_is_written_in_one_step_never_through_finie(prof, tmp_path, monkeypatch):
    _fake_limit_claude(tmp_path, monkeypatch, "You've hit your 5-hour limit · resets 9:50pm (Europe/Paris)")
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set launch_engine='sonnet' where id=?", (tid,))
    prof.commit()
    seen = []
    orig = launcher._wait_for_limit
    monkeypatch.setattr(launcher, "_wait_for_limit",
                        lambda con, t, lim: (seen.append(con.execute("select launch from tasks where id=?", (t,)).fetchone()[0]),
                                             orig(con, t, lim)))
    launcher.run(tid)
    assert seen == ["en_cours"]   # still taken by the run when the wait is written: tick had nothing to grab
    assert prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == "demandee"


@needs_limite
def test_the_limit_message_alone_with_no_error_is_not_a_limit(prof, tmp_path, monkeypatch):
    """The guard is is_error / the exit code, not only the « Done. » prefix: a success whose whole result is the message."""
    _fake_limit_claude(tmp_path, monkeypatch, "You've hit your 5-hour limit · resets 9:50pm (Europe/Paris)",
                       is_error=False, code=0, status=200)
    tid = service.add_task(prof, "p", "g")
    prof.execute("update tasks set launch_engine='sonnet' where id=?", (tid,))
    prof.commit()
    assert launcher.run(tid) == 0
    assert prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == "finie"
    assert "finished" in prof.execute("select message from events where kind='launch' order by id desc").fetchone()[0]
    # one_shot too: a success is an answer
    assert launcher.one_shot("claude", "haiku", "s", "p")[0].startswith("You've hit")


def test_your_own_command_runs_a_task(prof, tmp_path, monkeypatch):
    """« Run with » an [engines.NAME] of config.toml: the skill and the task on stdin, stdout is the answer."""
    fake = tmp_path / "agent"
    fake.write_text('#!/bin/sh\ncat > "$(dirname "$0")/prompt.txt"\necho "seen by my agent"\n')
    fake.chmod(0o755)
    config = tmp_path / "config.toml"
    config.write_text(f'[engines.mine]\ntype = "command"\ncommand = ["{fake}"]\nunguarded = true\n')
    monkeypatch.setenv("BROWSIE_CONFIG", str(config))
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "logs")
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: None)
    tid = service.add_task(prof, "p", "Read the prices")
    service.request_launch(prof, tid, "mine")
    assert launcher.run(tid) == 0
    prompt = (tmp_path / "prompt.txt").read_text()
    assert "Read the prices" in prompt and "browsie" in prompt
    last = prof.execute("select message from events where kind='launch' order by id desc").fetchone()[0]
    assert "seen by my agent" in last


def test_a_run_does_not_take_its_own_launch_for_another_one(prof, monkeypatch, capsys):
    """3 runs out of 22 stopped at once (2027-01-01): `task show` said `launch: en_cours`, and the rule is never to run a task twice."""
    from browsie import cli
    mine, other = (prof.execute("insert into tasks (identity,goal,launch,created_at,updated_at) values ('p','g','en_cours',0,0)").lastrowid for _ in "ab")
    prof.commit()

    def shown(tid, run):
        monkeypatch.setenv("BROWSIE_LAUNCHED", run) if run else monkeypatch.delenv("BROWSIE_LAUNCHED", raising=False)
        monkeypatch.setattr("sys.argv", ["admin", "task", "show", str(tid)])
        cli.main()
        return json.loads(capsys.readouterr().out)["launch"]
    assert shown(mine, str(mine)).startswith("you are this run")
    assert shown(other, str(mine)) == shown(mine, "") == "en_cours"   # another task's run, or a person at the terminal: still a warning
