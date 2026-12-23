"""#109: who created each task. The key is deduced from what a process can show (a pure function: these tests give it their own
environment and cgroup text, never this machine's), written by every creator, and shown (and filtered) by the back-office."""
import re
import sqlite3
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from browser_agents import app, cli, db, orchestrator, provenance, schedule, service

PKG = Path(__file__).resolve().parents[1] / "browser_agents"
SID = "2b9f1c3a-0d4e-4f55-9a77-1c2d3e4f5a6b"
USER_SHELL = "0::/user.slice/user-1000.slice/user@1000.service/app.slice/tmux-spawn-f202307f.scope\n"


def unit(name):
    return f"0::/user.slice/user-1000.slice/user@1000.service/app.slice/{name}.service\n"


def test_normalize():
    assert provenance.normalize("  Routine:IA-Stats ") == "routine:ia-stats"
    assert provenance.normalize("unit:perf prod") == "unit:perf-prod"
    assert len(provenance.normalize("x" * 200)) == provenance.MAX
    for bad in ("", "   ", "!!!", None):
        with pytest.raises(provenance.BadValue):
            provenance.normalize(bad)


def test_family_and_detail():
    assert (provenance.family("unit:ia-stats"), provenance.detail("unit:ia-stats")) == ("unit", "ia-stats")
    assert (provenance.family("terminal"), provenance.detail("terminal")) == ("terminal", "")
    assert provenance.family("") == provenance.detail("") == ""


def test_the_unit_a_process_runs_in():
    assert provenance.unit_of(unit("perf-prod")) == "perf-prod"
    assert provenance.unit_of("0::/system.slice/routines.service\n") == "routines"
    assert provenance.unit_of(USER_SHELL) == ""                                   # a shell's scope is no unit
    assert provenance.unit_of("0::/user.slice/user-1000.slice/user@1000.service\n") == ""   # the user's own manager
    assert provenance.unit_of("0::/user.slice/user-1000.slice/session-3.scope\n") == ""
    assert provenance.unit_of("") == ""
    assert provenance.unit_of("12:cpu:/foo\n0::/app.slice/a:b.service\n") == "a:b"   # a colon in the path


def test_deduction_order():
    sess = {"CLAUDE_CODE_SESSION_ID": SID}
    assert provenance.deduce({"BROWSER_AGENTS_LAUNCHED": "874"}, unit("browser-agents-reconciler")) == "run:874"   # the reconciler's unit started the run: not a timer
    assert provenance.deduce({}, "") == "terminal"
    assert provenance.deduce(sess, USER_SHELL) == "session:2b9f1c3a"
    assert provenance.deduce(sess, unit("ia-contenu-stats-jour")) == "unit:ia-contenu-stats-jour"   # a unit beats the session it runs a Claude in
    assert provenance.deduce({**sess, provenance.ENV: "routine:ia-stats"}, unit("x")) == "routine:ia-stats"   # a caller that names itself wins
    assert provenance.deduce({provenance.ENV: "???"}, unit("x")) == "unit:x"      # punctuation only says nothing
    assert provenance.deduce({**sess, "BROWSER_AGENTS_LAUNCHED": "12"}, USER_SHELL) == "run:12"   # a launched run is not a session at a terminal
    assert provenance.deduce({"BROWSER_AGENTS_LAUNCHED": "x"}, USER_SHELL) == "terminal"
    assert provenance.deduce({"CLAUDE_CODE_SESSION_ID": "not-a-uuid"}, USER_SHELL) == "terminal"
    assert provenance.deduce({"ANTIGRAVITY_ROOT_CONVERSATION_ID": SID}, USER_SHELL) == "session:2b9f1c3a"
    assert provenance.deduce({"ANTIGRAVITY_CONVERSATION_ID": SID}, USER_SHELL) == "session:2b9f1c3a"


def test_note_terminal_session_agy(tmpdb, monkeypatch):
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('acme', 9400, 6400, 0)")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "acme", "g", created_by="session:2b9f1c3a")
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.delenv("BROWSER_AGENTS_LAUNCHED", raising=False)
    monkeypatch.setenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", SID)
    cli.note_terminal_session(tmpdb, tid)
    msgs = [r[0] for r in tmpdb.execute("select message from events where task_id=? and kind='session'", (tid,))]
    assert len(msgs) == 1 and f"agy --conversation {SID}" in msgs[0]
    cli.note_terminal_session(tmpdb, tid)
    assert tmpdb.execute("select count(*) from events where task_id=? and kind='session'", (tid,)).fetchone()[0] == 1


def test_of_source(monkeypatch):
    monkeypatch.setattr(provenance, "from_environment", lambda: "session:abcd1234")
    assert provenance.of_source("the back-office") == provenance.of_source("le back-office") == "backoffice"
    assert provenance.of_source("Telegram") == "telegram"
    assert provenance.of_source("the terminal") == provenance.of_source("le terminal") == "session:abcd1234"


def test_sql_filter(tmpdb):
    for i, by in enumerate(["unit:ia-a", "unit:ia-b", "routine:x", "terminal", "", "unitx"]):
        tmpdb.execute("insert into tasks (identity, goal, created_at, updated_at, created_by) values ('p', ?, 0, 0, ?)", (str(i), by))

    def goals(by):
        where, args = provenance.sql_filter(by)
        return [r[0] for r in tmpdb.execute(f"select goal from tasks where {where} order by id", args)]
    assert goals("unit") == ["0", "1"]            # the family; `unitx` is no family member
    assert goals("unit:ia-b") == ["1"]
    assert goals("terminal") == ["3"]
    assert goals("unknown") == ["4"]


def test_a_task_records_who_created_it(tmpdb):
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('acme', 9400, 6400, 0)")
    tmpdb.commit()
    t = service.add_task(tmpdb, "acme", "g", created_by=" Routine:IA-Stats ")
    assert tmpdb.execute("select created_by from tasks where id=?", (t,)).fetchone()[0] == "routine:ia-stats"
    assert tmpdb.execute("select created_by from tasks where id=?", (service.add_task(tmpdb, "acme", "g"),)).fetchone()[0] == ""
    with pytest.raises(service.Refused, match="not a valid source"):
        service.add_task(tmpdb, "acme", "g", created_by="???")


def test_every_creator_says_who_it_is():
    """A new place that makes tasks fails here until it says who it is: an unknown task cannot be cut at its source."""
    sites = []
    for f in sorted(PKG.glob("*.py")):
        src = f.read_text()
        for m in re.finditer(r"\badd_task\b(?=[(,])", src):
            if src[max(0, m.start() - 4):m.start()] == "def ":
                continue
            depth = 0 if src[m.end()] == "(" else 1   # `add_task(...)` or `refused(service.add_task, ...)`: scan to the call's close
            end = m.end()
            for i in range(m.end(), len(src)):
                depth += src[i] == "("
                depth -= src[i] == ")"
                if depth <= 0 and src[i] == ")":
                    end = i
                    break
            sites.append((f.name, src[:m.start()].count("\n") + 1, "created_by" in src[m.start():end] or "body.created_by" in src[m.start():end]))
    assert len(sites) >= 7, sites   # cli, app, schedule, telegram, orchestrator, reconciler, service.reconnect_profile
    missing = [f"{n}:{line}" for n, line, ok in sites if not ok]
    assert not missing, f"add_task without created_by: {missing}"


def test_a_schedule_names_itself(tmpdb):
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('acme', 9400, 6400, 0)")
    tmpdb.commit()
    sid = service.add_schedule(tmpdb, "acme", "Prix", "*/10 * * * *")
    row = tmpdb.execute("select * from schedules").fetchone()
    tmpdb.execute("update schedules set next_run=? where id=?", (time.time() - 5, sid))
    tmpdb.commit()
    assert schedule.tick(tmpdb, time.time()) == [1]
    assert tmpdb.execute("select created_by from tasks").fetchone()[0] == f"schedule:{sid}"


def test_the_api_says_api_unless_told_otherwise(tmpdb):
    from fastapi import HTTPException
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('acme', 9400, 6400, 0)")
    tmpdb.commit()
    a = app.create_task(app.NewTask(identity="acme", goal="x", quiet=True))["id"]
    b = app.create_task(app.NewTask(identity="acme", goal="x", quiet=True, created_by="routine:ia-stats"))["id"]
    c = app.create_task(app.NewTask(identity="acme", goal="x", quiet=True, created_by="backoffice"))["id"]   # what the page sends
    by = {t["id"]: t["created_by"] for t in app.tasks()}
    assert (by[a], by[b], by[c]) == ("api", "routine:ia-stats", "backoffice")
    with pytest.raises(HTTPException) as e:
        app.create_task(app.NewTask(identity="acme", goal="x", created_by="???"))
    assert e.value.status_code == 422


def test_the_cli_says_who(tmpdb, monkeypatch, capsys):
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('acme', 9400, 6400, 0)")
    tmpdb.commit()
    base = dict(action="add", identity="acme", goal="x", shared=False, sites=None, quiet=True)
    monkeypatch.setattr(provenance, "from_environment", lambda: "session:2b9f1c3a")
    cli.cmd_task(SimpleNamespace(**base))
    cli.cmd_task(SimpleNamespace(**base, by="Unit:Perf-Prod"))
    with pytest.raises(SystemExit, match="not a valid source"):
        cli.cmd_task(SimpleNamespace(**base, by="???"))
    capsys.readouterr()
    assert [r[0] for r in tmpdb.execute("select created_by from tasks order by id")] == ["session:2b9f1c3a", "unit:perf-prod"]
    cli.cmd_task(SimpleNamespace(action="list", limit=10, by="unit"))
    out = capsys.readouterr().out
    assert "unit:perf-prod" in out and "session:2b9f1c3a" not in out
    cli.cmd_task(SimpleNamespace(action="sources", days=7))
    rows = capsys.readouterr().out
    assert re.search(r"unit:perf-prod\s+1\s", rows) and re.search(r"session:2b9f1c3a\s+1\s", rows)


def test_a_plain_words_request_keeps_where_it_came_from(tmpdb):
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('acme', 9400, 6400, 0)")
    tmpdb.commit()
    item = {"identity": "acme", "goal": "g", "quiet": True}
    a = orchestrator.create_item(tmpdb, dict(item), "the back-office")["id"]
    b = orchestrator.create_item(tmpdb, dict(item), "Telegram")["id"]
    assert [tmpdb.execute("select created_by from tasks where id=?", (i,)).fetchone()[0] for i in (a, b)] == ["backoffice", "telegram"]


def test_a_reconnect_from_the_back_office(tmpdb):
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('acme', 9400, 6400, 0)")
    tmpdb.commit()
    r = service.reconnect_profile(tmpdb, "acme", "example.com", "the back-office")
    assert tmpdb.execute("select created_by from tasks where id=?", (r["id"],)).fetchone()[0] == "backoffice"


def test_an_old_db_gets_the_column_and_what_a_schedule_made(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript("""
      create table identities (name text primary key, cdp_port integer not null, novnc_port integer not null,
        notes text not null default '', created_at real not null);
      create table tasks (id integer primary key autoincrement, identity text not null, goal text not null,
        status text not null default 'en_attente', detail text not null default '', result text not null default '',
        created_at real not null, updated_at real not null, schedule integer);
      create table events (id integer primary key autoincrement, task_id integer not null, ts real not null,
        kind text not null, message text not null);
      insert into tasks (identity, goal, created_at, updated_at, schedule) values ('p', 'by hand', 0, 0, NULL), ('p', 'by 7', 0, 0, 7);""")
    old.commit()
    old.close()
    monkeypatch.setenv("BROWSER_AGENTS_DB", str(path))
    con = db.connect()
    assert [r[0] for r in con.execute("select created_by from tasks order by id")] == ["", "schedule:7"]   # the rest stays unknown
    db.connect().close()   # idempotent
    assert [r[0] for r in con.execute("select created_by from tasks order by id")] == ["", "schedule:7"]


def test_the_page_and_the_docs_know_the_column():
    ui = (PKG / "static" / "ui.js").read_text()
    docs = (Path(__file__).resolve().parents[2] / "docs" / "index.html").read_text()
    for family in provenance.FAMILIES:   # every family the code writes has its words in the page
        assert re.search(rf"\b{family}:\s*\"", ui.split("const BY_FAMILY=")[1].split("};")[0]), f"{family}: no label in ui.js"
    assert "created_by" in docs and "--by" in docs
    assert 'created_by:"backoffice"' in ui   # the page says who it is: an API client that does not is `api`
