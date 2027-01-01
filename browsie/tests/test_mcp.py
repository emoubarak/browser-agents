"""`admin mcp`: Browsie as a tool of the person's own AI (mcp_server.py, mcp_clients.py, connected.py)."""
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import anyio
import pytest
from mcp import Client

from browsie import app, cli, connected, db, human, mcp_clients, mcp_server, own_pages, provenance, runtime, schedule, service


@pytest.fixture
def box(tmpdb, tmp_path, monkeypatch):
    """A Browsie with one account, and the commands a tool would run, recorded instead."""
    service.ensure_default(tmpdb)
    tmpdb.commit()
    ran = []

    async def admin(tid, *args, stdin="", ctx=None, bad_ok=False):
        ran.append((args, stdin))
        con = db.connect()
        if args[:2] == ("task", "set"):
            con.execute("update tasks set status=?, detail=? where id=?", (args[3], args[-1].split("=", 1)[-1], tid))
        elif args[:2] == ("task", "result"):
            con.execute("update tasks set result=? where id=?", (stdin, tid))
        elif args[0] == "read":
            con.execute("update tasks set status='en_cours' where id=?", (tid,))
        con.commit()
        con.close()
        out = {"read": {"page": 1, "url": "https://shop.example/", "text": "A shop"},
               "page": {"url": "https://shop.example/", "text": "A shop", "buttons": [{"label": "Send", "final": True}]}}.get(args[0], {"clicked": args[-1]})
        return 0, json.dumps(out) + "\n", ""
    monkeypatch.setattr(mcp_server, "_admin", admin)
    monkeypatch.setattr(mcp_server, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(mcp_server, "DATA", tmp_path)
    monkeypatch.setattr(service, "_has_ai", lambda con, engine: False)
    mcp_server.told.clear()
    return ran


def talk(steps):
    """Runs `steps(call)` against the server, in memory. `call` gives (answer, refused)."""
    async def run():
        async with Client(mcp_server.build(quiet=True)) as c:
            async def call(name, **args):
                r = await c.call_tool(name, args)
                text = r.content[0].text
                return (text, True) if r.is_error else (json.loads(text), False)
            return await steps(call)
    return anyio.run(run)


def test_a_task_from_start_to_end(box, tmpdb):
    async def steps(call):
        t = (await call("start_task", goal="Find a kettle", sites=["shop.example"]))[0]["task_id"]
        page = (await call("open_page", task_id=t, url="https://shop.example/"))[0]
        assert page["buttons"] == [{"label": "Send", "final": True}]
        await call("type_text", task_id=t, text="-5 € off", field="#1")
        asked = (await call("ask_user", task_id=t, button="Send", message="Sends the offer"))[0]
        assert asked["state"] == "waiting for the user's approval" and asked["link"].endswith(f"#tasks/{t}")
        assert (await call("finish_task", task_id=t, result="Sent"))[1]   # not before the person said so
        return t
    t = talk(steps)
    row = tmpdb.execute("select created_by, quiet, autofinish, launch, status from tasks where id=?", (t,)).fetchone()
    assert (row["quiet"], row["autofinish"], row["launch"], row["status"]) == (1, 0, "", "a_valider") and provenance.family(row["created_by"]) == "mcp"
    assert (("type", "--field=#1", "--", str(t), "-"), "-5 € off") in box   # the text goes by stdin: a dash is no option


def test_the_end_is_left_to_the_host(box, tmpdb):
    async def steps(call):
        t = (await call("start_task", goal="Find a kettle"))[0]["task_id"]
        await call("read_pages", task_id=t, urls=["https://shop.example/"])
        assert (await call("finish_task", task_id=t, result=""))[1]
        assert (await call("finish_task", task_id=t, result="[Here](https://shop.example/)"))[0]["ended"]
        return t
    t = talk(steps)
    assert tuple(tmpdb.execute("select wish, result from tasks where id=?", (t,)).fetchone()) == ("termine", "[Here](https://shop.example/)")
    assert not connected.here(tmpdb, t)


def test_it_sees_its_own_tasks_only(box, tmpdb):
    other = service.add_task(tmpdb, "browsie", "my private search", created_by="backoffice")

    async def steps(call):
        for name, args in (("look", {}), ("wait", {}), ("stop_task", {}), ("click", {"label": "x"}), ("read_pages", {"urls": ["https://a.example"]}),
                           ("finish_task", {"result": "x"}), ("reply", {"text": "x"}), ("upload_files", {"files": []})):
            said, refused = await call(name, task_id=other, **args)
            assert refused and "not one of yours" in said, name
        assert "private" not in json.dumps((await call("list_tasks"))[0])
    talk(steps)
    assert box == [] and tmpdb.execute("select wish from tasks where id=?", (other,)).fetchone()[0] == ""


def test_the_last_click_is_given_by_settings_only(box, tmpdb, tmp_path):
    async def steps(call):
        return await call("start_task", goal="Post it", finish_without_asking=True)
    said, refused = talk(steps)
    assert refused and "only the user" in said and not tmpdb.execute("select 1 from tasks").fetchone()
    (tmp_path / ".env").write_text("MCP_FINISH=1\n")
    t = talk(steps)[0]["task_id"]
    assert tmpdb.execute("select autofinish from tasks where id=?", (t,)).fetchone()[0] == 1


def test_new_tasks_that_finish_alone_do_not_extend_to_it(box, tmpdb, monkeypatch):
    """« Finish without asking » of Settings is for the tasks asked in Browsie: the connected AI needs its own permission."""
    monkeypatch.setattr(service, "autofinish_default", lambda con: True)

    async def steps(call):
        return (await call("start_task", goal="Post it"))[0]["task_id"]
    assert tmpdb.execute("select autofinish from tasks where id=?", (talk(steps),)).fetchone()[0] == 0


def test_it_schedules_for_browsies_own_ai(box, tmpdb, monkeypatch):
    async def add(call, **when):
        return await call("schedule_task", goal="Find new bikes", sites=["shop.example"], **when)

    async def without_ai(call):
        return await add(call, cron="0 9 * * 1")
    assert "no AI of its own" in talk(without_ai)[0]
    monkeypatch.setattr(service, "_has_ai", lambda con, engine: True)
    monkeypatch.setattr(service, "_run_default", lambda con, *a: "haiku")
    monkeypatch.setattr(service, "engine_lookup", lambda con, e: {"label": "Haiku"})
    monkeypatch.setattr(service, "autofinish_default", lambda con: True)   # for what is asked in Browsie, never for it

    async def steps(call):
        for bad in ({}, {"cron": "0 9 * * 1", "at": "2099-01-01 09:00"}, {"at": "next week"}, {"at": "2020-01-01 09:00"}, {"cron": "0 99 * * *"}):
            assert (await add(call, **bad))[1], bad
        assert "only the user" in (await add(call, cron="@daily", finish_without_asking=True))[0]
        assert (await add(call, at="2099-01-31 09:00"))[0]["next"].endswith("2099-01-31 09:00")
        made = (await add(call, cron="0 9 * * 1"))[0]
        assert made["when"] == "every Monday at 09:00" and made["next"].startswith("Monday") and made["next"].endswith("09:00")
        return made["schedule_id"]
    sid = talk(steps)
    row = tmpdb.execute("select * from schedules where id=?", (sid,)).fetchone()
    assert (row["engine"], row["autofinish"], row["quiet"], connected.name_of(row["created_by"]) != "") == ("haiku", 0, 1, True)
    tid = schedule.fire(tmpdb, row)
    t = tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    assert t["launch_engine"] == "haiku" and not t["autofinish"] and not connected.drives(t)   # Browsie's own AI does it
    tmpdb.execute("update tasks set status='termine', result='Two bikes' where id=?", (tid,))
    mine = service.add_schedule(tmpdb, "browsie", "my private search", "@daily")
    tmpdb.commit()

    async def after(call):
        rows = (await call("list_schedules"))[0]["schedules"]
        assert rows[0]["last_run"]["result"] == "Two bikes" and "private" not in json.dumps(rows)
        assert "not one of yours" in (await call("delete_schedule", schedule_id=mine))[0]
        assert (await call("delete_schedule", schedule_id=sid))[0]["state"] == "deleted"
    talk(after)
    assert [r[0] for r in tmpdb.execute("select goal from schedules order by id")] == ["Find new bikes", "my private search"]
    assert [s["by"] != "" for s in sorted(app.list_schedules(), key=lambda s: s["id"])] == [True, False]


def test_only_web_addresses(box):
    async def steps(call):
        t = (await call("start_task", goal="Read"))[0]["task_id"]
        for url in ("file:///etc/passwd", "javascript:alert(1)", "--keep", "/etc/passwd"):
            assert (await call("open_page", task_id=t, url=url))[1] and (await call("read_pages", task_id=t, urls=[url]))[1]
    talk(steps)
    assert box == []


def test_two_accounts_are_never_guessed(box, tmpdb, monkeypatch):
    rows = [{"identity": i, "site": "reddit.com", "handle": h, "client": "", "state": "ok", "watch": False} for i, h in (("browsie", "@lea"), ("two", "@paul"))]
    monkeypatch.setattr(mcp_server.logins, "accounts", lambda con: rows)
    with pytest.raises(mcp_server.ToolError, match="which account.*@lea.*@paul"):
        mcp_server._account(tmpdb, "", "post this on reddit")
    with pytest.raises(mcp_server.ToolError, match="several accounts"):
        mcp_server._account(tmpdb, "reddit.com", "post this")
    with pytest.raises(mcp_server.ToolError, match="no account"):
        mcp_server._account(tmpdb, "x.com @lea", "post this")
    assert mcp_server._account(tmpdb, "reddit.com @paul", "post this") == "two" == mcp_server._account(tmpdb, "paul", "post this")


def test_what_the_person_does_in_the_app_goes_to_their_ai(box, tmpdb):
    """A sign-in done, a text sent back: the connected AI gets it with its next call, and no AI of Browsie is started."""
    async def steps(call):
        t = (await call("start_task", goal="Post it on shop.example"))[0]["task_id"]
        con = db.connect()
        con.execute("update tasks set status='login', detail='on https://shop.example/login' where id=?", (t,))
        con.commit()
        first = (await call("wait", task_id=t, seconds=30))[0]   # at once: it had not heard of this wall
        assert first["user_must"] == "sign in"
        assert "goes on" in human.step_done(con, t, "the back-office")
        again = (await call("wait", task_id=t, seconds=30))[0]
        assert again["state"] == "working" and "login done by hand" in again["message_from_user"]
        await call("ask_user", task_id=t, button="Send", message="Sends it")
        assert "goes on with your instruction" in human.send_back(con, t, "Shorter please", "the back-office")
        back = (await call("click", task_id=t, label="Edit"))[0]
        assert "Shorter please" in back["message_from_user"]
        assert "message_from_user" not in (await call("look", task_id=t))[0]   # given once
        return t
    row = tmpdb.execute("select launch, launch_engine, followup from tasks where id=?", (talk(steps),)).fetchone()
    assert tuple(row) == ("", "", "")


def test_words_for_an_ai_that_is_gone(box, tmpdb, monkeypatch):
    t = service.add_task(tmpdb, "browsie", "g", created_by="mcp:claude-ai", quiet=True)
    tmpdb.execute("update tasks set status='en_cours' where id=?", (t,))
    assert service.request_followup(tmpdb, t, "and the price?") == "mcp:claude-ai"   # Browsie has no AI: kept for it
    shown = next(x for x in app.tasks() if x["id"] == t)
    assert shown["connected"] == {"name": "Claude Desktop", "drives": True, "here": False}
    monkeypatch.setattr(service, "_has_ai", lambda con, engine: True)   # Browsie has one: it takes the task up, as any other
    monkeypatch.setattr(service, "engine_lookup", lambda con, key: {"label": "Haiku", "harness": "claude"})
    assert service.request_followup(tmpdb, t, "go on", engine="haiku") == "haiku"
    row = tmpdb.execute("select * from tasks where id=?", (t,)).fetchone()
    assert row["launch"] == "demandee" and "and the price?" in row["followup"] and not connected.drives(row)


def test_a_task_browsie_took_over_is_no_longer_driven(box, tmpdb):
    async def steps(call):
        t = (await call("start_task", goal="g"))[0]["task_id"]
        con = db.connect()
        con.execute("update tasks set launch_engine='haiku', launch='en_cours', status='en_cours' where id=?", (t,))
        con.commit()
        assert "Browsie's own AI" in (await call("click", task_id=t, label="x"))[0]
        assert (await call("wait", task_id=t, seconds=0))[0]["still_waiting"]
        assert (await call("delegate_task", goal="g"))[1]   # and none can be handed over when there is no AI here
    talk(steps)
    assert box == []


def test_the_end_waits_for_the_person(box, tmpdb):
    """A sign-in that waits, or words just written, and the task does not end over them."""
    async def steps(call):
        t = (await call("start_task", goal="Find a kettle"))[0]["task_id"]
        con = db.connect()
        con.execute("update tasks set status='login' where id=?", (t,))
        con.commit()
        assert (await call("finish_task", task_id=t, result="x"))[1]
        con.execute("update tasks set status='en_cours', followup='blue ones only' where id=?", (t,))
        con.commit()
        first = (await call("finish_task", task_id=t, result="x"))[0]
        assert first["ended"] is False and first["message_from_user"] == "blue ones only"
        assert con.execute("select wish from tasks where id=?", (t,)).fetchone()[0] == ""
        assert (await call("finish_task", task_id=t, result="blue"))[0]["ended"] is True
    talk(steps)


def test_words_are_given_once_to_two_calls(tmpdb):
    service.ensure_default(tmpdb)
    t = service.add_task(tmpdb, "browsie", "g", created_by="mcp:claude-ai", quiet=True)
    for _ in range(20):
        tmpdb.execute("update tasks set followup='hi' where id=?", (t,))
        tmpdb.commit()
        gate, got = threading.Barrier(2), []

        def take():
            con = db.connect()
            gate.wait()
            got.append(connected.take_notes(con, t))
            con.close()
        both = [threading.Thread(target=take) for _ in range(2)]
        [x.start() for x in both]
        [x.join() for x in both]
        assert sorted(got) == ["", "hi"]


def test_browsies_own_pages_are_closed_to_it(tmpdb, tmp_path, monkeypatch):
    """Opened in a task's browser, the app would let the AI approve itself."""
    monkeypatch.setenv("BACKOFFICE_URL", "https://browsie.example.ts.net")
    port = runtime.BACKOFFICE_PORT
    for url in ("https://browsie.example.ts.net/#tasks/3", "https://BROWSIE.example.ts.net.:443/", f"http://127.0.0.1:{port}/", f"http://10.0.2.2:{port}/x",
                f"http://pc.example.ts.net:{runtime.REMOTE_PORT}/"):
        assert own_pages.is_own(url), url
    for url in ("https://example.ts.net/", "https://browsie.example.ts.net:9000/", "https://example.com/?u=https://browsie.example.ts.net", "about:blank", "http://x:bad/"):
        assert not own_pages.is_own(url), url
    assert json.loads(own_pages.policy())["URLBlocklist"] == [f"*:{port}", f"*:{runtime.REMOTE_PORT}", ".browsie.example.ts.net:443"]
    service.ensure_default(tmpdb)
    t = tmpdb.execute("select * from tasks where id=?", (service.add_task(tmpdb, "browsie", "g", quiet=True),)).fetchone()
    cli.agent_sites(t, ["https://browsie.example.ts.net/"])   # a person at a terminal
    for env in ("BROWSIE_AGENT", "BROWSIE_LAUNCHED"):   # the second alone: « My Claude »
        with monkeypatch.context() as m:
            m.setenv(env, "1")
            with pytest.raises(SystemExit, match="Browsie itself"):
                cli.agent_sites(t, ["https://browsie.example.ts.net/"])


def test_every_browser_gets_the_policy(tmpdb, tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "DATA", tmp_path)
    monkeypatch.setattr(runtime, "WORKERS_FILE", tmp_path / "compose.workers.yaml")
    service.ensure_default(tmpdb)
    runtime.ComposeDriver().regenerate(tmpdb)
    assert f"{tmp_path}/worker-policy.json:/etc/opt/chrome/policies/managed/own-pages.json:ro,z" in (tmp_path / "compose.workers.yaml").read_text()
    assert (tmp_path / "worker-policy.json").stat().st_mode & 0o777 == 0o644


@pytest.mark.parametrize("env", [{"BROWSIE_AGENT": "1"}, {"BROWSIE_LAUNCHED": "7"}])
def test_a_launched_run_does_not_get_the_tool(env):
    """An AI started by Browsie loads the person's own MCP servers too: this one would let a page make it create tasks."""
    r = subprocess.run([sys.executable, "-c", "from browsie import mcp_server; mcp_server.serve()"], env={**os.environ, **env}, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode and "refused" in r.stderr


def test_files_come_from_the_persons_folders(tmp_path, monkeypatch):
    home = tmp_path / "home"
    for p in ("Images/lamp.jpg", "Images/.secret.jpg", ".ssh/id_rsa", "Documents/id.pdf", ".config/user-dirs.dirs"):
        (home / p).parent.mkdir(parents=True, exist_ok=True)
        (home / p).write_text("x")
    (home / ".config/user-dirs.dirs").write_text('XDG_PICTURES_DIR="$HOME/Images"\n')
    (home / "Images/link.jpg").symlink_to(home / ".ssh/id_rsa")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(mcp_clients, "in_mac_vm", lambda: False)
    monkeypatch.setattr(mcp_clients, "in_wsl", lambda: False)
    assert mcp_clients.own_file("~/Images/lamp.jpg") == home / "Images/lamp.jpg"
    for bad in ("~/.ssh/id_rsa", "~/Images/.secret.jpg", "~/Images/link.jpg", "~/Images/../.ssh/id_rsa", "~/Documents/id.pdf", "Images/lamp.jpg", "~/Images", "~/Images/no.jpg"):
        with pytest.raises(mcp_server.ToolError):
            mcp_clients.own_file(bad)
    assert mcp_clients.own_file("~/Documents/id.pdf", "~/Documents, ~/Images")
    with pytest.raises(mcp_server.ToolError, match="hidden"):   # a whole home given: still no key
        mcp_clients.own_file("~/.ssh/id_rsa", "~")


def test_the_command_of_each_system(monkeypatch):
    monkeypatch.setattr(mcp_clients, "in_mac_vm", lambda: False)
    monkeypatch.setattr(mcp_clients, "in_wsl", lambda: True)
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    c = mcp_clients.command()
    assert c["command"] == "wsl.exe" and c["args"][:2] == ["-d", "Ubuntu"] and c["args"][-3:] == ["--exec", str(mcp_clients.ADMIN), "mcp"]
    assert mcp_clients._local("C:\\Users\\Lea\\Pictures\\a b.jpg") == Path("/mnt/c/Users/Lea/Pictures/a b.jpg")
    monkeypatch.setattr(mcp_clients, "in_wsl", lambda: False)
    monkeypatch.setattr(mcp_clients, "in_mac_vm", lambda: True)
    assert mcp_clients.command()["command"] == "/bin/sh"
    assert {w["id"] for w in mcp_clients.ways()} == {"claude-desktop", "claude-code", "cursor", "codex", "other"}


def test_install_keeps_the_rest_of_the_file(tmp_path, monkeypatch):
    f = tmp_path / "claude_desktop_config.json"
    f.write_text('{"theme": "dark", "mcpServers": {"other": {"command": "x"}}}')
    f.chmod(0o600)
    assert "added" in mcp_clients._write(f, True) and "already" in mcp_clients._write(f, True)
    got = json.loads(f.read_text())
    assert got["theme"] == "dark" and set(got["mcpServers"]) == {"other", "browsie"} and f.stat().st_mode & 0o777 == 0o600
    assert "removed" in mcp_clients._write(f, False) and json.loads(f.read_text()) == {"theme": "dark", "mcpServers": {"other": {"command": "x"}}}
    f.write_text("{ not json")
    assert "left as it is" in mcp_clients._write(f, True) and f.read_text() == "{ not json"
    assert "added" in mcp_clients._write(tmp_path / "new.json", True)


def test_nothing_of_the_package_in_the_container():
    """The back-office image has no MCP package: what it imports must not need it."""
    code = "import sys; sys.modules['mcp'] = None; import browsie.app, browsie.connected, browsie.human, browsie.mcp_clients, browsie.cli, browsie.reconciler"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60).returncode == 0


def test_a_page_cut_by_max_chars_says_so_in_the_words_of_the_tools():
    read = mcp_server._page({"url": "u", "text": "abc", "cut": "40 more characters: read it again with --cached 30 --text-chars 43"})
    look = mcp_server._page({"url": "u", "text": "abc", "chars": 43})
    assert read["cut"] == look["cut"] and read["cut"].startswith("40 more") and "max_chars" in read["cut"] and "--" not in read["cut"]
    assert "cut" not in mcp_server._page({"url": "u", "text": "abc", "chars": 3})
