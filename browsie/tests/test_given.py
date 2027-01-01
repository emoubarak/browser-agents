"""Files a person hands to a task: kept with it, told to the run, open to it and nothing else of this machine."""
import asyncio
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from browsie import app, cli, given, human, launcher, media, orchestrator, outputs, runtime, schedule, service

FOLLOW = "sonnet"


@pytest.fixture
def box(tmpdb, tmp_path, monkeypatch):
    from browsie import db
    data = db.db_path().parent
    for m in (app, cli, launcher):
        monkeypatch.setattr(m, "DATA", data)
    monkeypatch.setattr(runtime, "RELAY_DIR", tmp_path / "run" / "rabc")
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,1)")
    tmpdb.commit()
    return data


def send(name, *chunks):
    async def stream():
        for c in chunks:
            yield c
    return asyncio.run(app.upload(SimpleNamespace(stream=stream), name))


def test_a_sent_file_waits_then_joins_its_task(tmpdb, box):
    a, b = send("Photo été (1).JPG", b"ab", b"cd"), send("photo-été-1.jpg", b"other")
    assert (a["name"], a["size"]) == ("Photo-été-1.jpg", 4)
    tid = service.add_task(tmpdb, "p", "Post it", created_by="test", files=[a["id"], b["id"], a["id"]])
    row = tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    names = [g["name"] for g in given.of(row)]
    assert names == ["Photo-été-1.jpg", "photo-été-1.jpg", "Photo-été-1-2.jpg"] and {g["event"] for g in given.of(row)} == {0}
    assert (outputs.files_dir(box, tid) / names[0]).read_bytes() == b"abcd"
    t = app._enrich_tasks(tmpdb, [row])[0]
    assert [g["name"] for g in t["given"]] == names and t["files"] == []   # never shown as what the task brought back


def test_what_is_refused_leaves_nothing(tmpdb, box, monkeypatch):
    for name in ("run.exe", "noext", "", "../../etc/passwd", ".env"):
        with pytest.raises(app.HTTPException) as e:
            send(name, b"x")
        assert ".zip" in e.value.detail
    monkeypatch.setattr(given, "MAX_BYTES", 5)
    for chunks, code in (((b"abc", b"def"), 413), ((), 422)):
        with pytest.raises(app.HTTPException) as e:
            send("a.png", *chunks)
        assert e.value.status_code == code
    assert list(given.staging(box).iterdir()) == []
    for bad in ("0" * 32, "../files", "x"):
        with pytest.raises(service.Refused, match="add it again"):
            service.add_task(tmpdb, "p", "Post it", created_by="test", files=[bad])
    f = send("a.png", b"abc")["id"]
    with pytest.raises(service.Refused, match="already open"):
        service.add_task(tmpdb, "p", "Post it", created_by="test", shared=True, files=[f])
    with pytest.raises(service.Refused, match="at most"):
        service.add_task(tmpdb, "p", "Post it", created_by="test", files=[f] * 21)
    assert tmpdb.execute("select count(*) from tasks").fetchone()[0] == 0
    app.drop_upload(f)
    app.drop_upload("../files")
    assert list(given.staging(box).iterdir()) == []


def test_an_instruction_brings_its_own(tmpdb, box):
    tid = service.add_task(tmpdb, "p", "Post it", created_by="test", files=[send("a.png", b"1")["id"]])
    service.request_followup(tmpdb, tid, "this one instead", FOLLOW, files=[send("b.pdf", b"2")["id"]])
    row = tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    ev = tmpdb.execute("select id from events where kind='consigne'").fetchone()[0]
    assert [(g["name"], g["event"]) for g in given.of(row)] == [("a.png", 0), ("b.pdf", ev)]
    assert ev in [e.get("id") for e in app.events(tid)]   # the page puts them under the message they came with
    said = given.told(tid, given.of(row), given.show(box, tid, given.of(row)))
    assert "b.pdf, 1 KB (came with the last instruction): look at it with the Read tool" in said and "a.png, 1 KB: look" in said
    tmpdb.execute("update tasks set status='login', launch='finie' where id=?", (tid,))
    human.send_back(tmpdb, tid, "here", "the back-office", FOLLOW, files=[send("c.txt", b"3")["id"]])
    assert [g["name"] for g in given.of(tmpdb.execute("select * from tasks").fetchone())] == ["a.png", "b.pdf", "c.txt"]


def test_yes_with_a_file_is_an_instruction(tmpdb, box, monkeypatch):
    tid = service.add_task(tmpdb, "p", "Post it", created_by="test")
    assert app.send_back_task(tid, app.Followup(text="yes, post it", seen="x"))["approve"] == "x"
    got = []
    monkeypatch.setattr(human, "send_back", lambda *a, **k: got.append(k["files"]) or "ok")
    app.send_back_task(tid, app.Followup(text="yes, post it", seen="x", files=["f"]))
    assert got == [["f"]]


def test_a_schedule_hands_them_to_each_task_then_goes_with_them(tmpdb, box):
    sid = service.add_schedule(tmpdb, "p", "Post it", cron="0 9 * * *", files=[send("a.png", b"1")["id"]])
    row = tmpdb.execute("select * from schedules").fetchone()
    for _ in range(2):
        tid = schedule.fire(tmpdb, tmpdb.execute("select * from schedules").fetchone())
        assert (outputs.files_dir(box, tid) / "a.png").read_bytes() == b"1"
        tmpdb.execute("update tasks set status='termine'")
    assert given.of(row)[0]["name"] == "a.png"
    service.delete_schedule(tmpdb, sid)
    assert not given.schedule_dir(box, sid).exists() and (outputs.files_dir(box, tid) / "a.png").exists()


def test_plain_words_carry_them_and_the_reader_knows(tmpdb, box):
    f = send("bike.jpg", b"1")["id"]
    asked = []
    def reader(h, m, user):
        asked.append(user)
        return json.dumps({"tasks": [{"profile": "p", "goal": "sell it", "shared": True}]}), {}
    d = {"files": [f]}
    aid = orchestrator.add(tmpdb, "sell it", "the back-office", d)
    plan = orchestrator.read(tmpdb, "sell it", orchestrator.get(tmpdb, aid)["defaults"], completer=reader)
    assert "bike.jpg" in asked[0] and plan["items"][0]["files"] == [f] and not plan["items"][0]["shared"]
    made = orchestrator.create_item(tmpdb, {**plan["items"][0], "missing": []}, "the back-office")
    assert given.of(tmpdb.execute("select * from tasks where id=?", (made["id"],)).fetchone())[0]["name"] == "bike.jpg"
    assert "files" not in orchestrator.normalize(tmpdb, {"tasks": [{"profile": "p", "goal": "x"}]}, {})["items"][0]
    with pytest.raises(service.Refused, match="add it again"):
        orchestrator.add(tmpdb, "sell it", "the back-office", {"files": ["0" * 32]})


def test_the_run_reads_their_folder_and_nothing_of_this_one(box):
    look = given.view_dir(7)
    (look.parent.parent / "other").mkdir(parents=True)
    look.mkdir(parents=True)
    cmd = launcher.command(7, "sonnet", "", look)
    denied, allowed = cmd[cmd.index("--disallowedTools"):cmd.index("--allowedTools")], cmd[cmd.index("--allowedTools"):]
    assert cmd[cmd.index("--tools") + 1] == "Bash,Write,Read"
    shut = [d[6:-4] for d in denied if d.startswith("Read(/") and d.endswith("/**)")]
    for p in (runtime.HOME / ".env", Path.home() / ".claude/projects/x/y.jsonl", Path("/etc/passwd"), look.parent.parent / "other/a.txt"):
        assert any(str(p).startswith(f"{d}/") or str(p).startswith(f"{Path(d).resolve()}/") for d in shut), p   # its own conversations and scratch files too
    assert not [d for d in shut if str(look).startswith(f"{d}/")]   # a deny above it would close it too
    assert {f"Read(/{runtime.HOME}/**)"} <= set(denied) and not look.is_relative_to(runtime.HOME)
    assert allowed == ["--allowedTools", "Bash(bin/admin:*)", f"Read(/{look}/**)", f"Edit(/{look}/notes/**)"]
    plain = launcher.command(7, "sonnet")
    assert plain[plain.index("--tools") + 1] == "Bash,Write" and not [c for c in plain if c.startswith("Read(")]
    assert str(look) in json.loads(launcher.guard_env(7, "", look)["BROWSIE_READ_ROOTS"])
    rules = json.loads(launcher.opencode_guard_env(7, {}, "", look)["OPENCODE_CONFIG_CONTENT"])["permissions"]
    assert {"action": "read", "resource": f"{look}/*", "effect": "allow"} in rules
    assert not [r for r in json.loads(launcher.opencode_guard_env(7, {})["OPENCODE_CONFIG_CONTENT"])["permissions"] if r["action"] == "read"]


def test_what_it_sees(tmpdb, box, monkeypatch):
    monkeypatch.setattr(given, "LOOK_MAX", 10)
    tid = service.add_task(tmpdb, "p", "Post it", created_by="test", files=[send(n, b)["id"] for n, b in (("a.png", b"1"), ("clip.mp4", b"1"), ("big.pdf", b"1" * 11))])
    files = given.of(tmpdb.execute("select * from tasks").fetchone())
    look = given.show(box, tid, files)
    assert sorted(p.name for p in look.iterdir()) == ["a.png", "notes"] and oct(look.stat().st_mode)[-3:] == "700"
    assert given.told(tid, files, look).count("Read tool") == 1
    # its long texts go beside them, and only there
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    monkeypatch.setenv("BROWSIE_LAUNCHED", str(tid))
    (look / "notes" / "result-1.md").write_text("the answer")
    assert cli.arg_text(f"@{look}/notes/result-1.md") == "the answer"
    assert cli.arg_text(f"@{look}/a.png") == f"@{look}/a.png"
    with pytest.raises(SystemExit):
        cli._own_files(["/etc/passwd"])


def test_swept(tmpdb, box):
    old, new = send("a.png", b"1")["id"], send("b.png", b"1")["id"]
    (given.staging(box) / "schedule-99").mkdir()
    long_ago = time.time() - given.KEEP - 60
    os.utime(given.staging(box) / old, (long_ago, long_ago))
    given.show(box, 5, [])
    os.utime(given.view_dir(5), (long_ago, long_ago))
    os.utime(given.staging(box) / "schedule-99", (long_ago, long_ago))
    assert sorted(given.sweep(tmpdb, box)) == sorted([old, "schedule-99", "view 5"])
    assert given.staged(box, new) and not given.staged(box, old)


def test_names_a_site_takes():
    for raw, want in (("CV  Jean Dupont.PDF", "CV-Jean-Dupont.pdf"), ("été.jpg".encode().decode(), "été.jpg"), ("C:\\x\\a b.docx", "a-b.docx"), ("....png", "file.png"),
                      ("x" * 200 + ".mov", "x" * 60 + ".mov"), ("a;rm -rf $(x).csv", "a-rm--rf-x.csv"), ("<img src=x>.png", "img-src-x.png")):
        assert given.safe_name(raw) == want and media.NAME.match(want)


def test_each_has_its_own_copy_and_nothing_waits_after(tmpdb, box):
    f = send("list.csv", b"1")["id"]
    sid = app.create_schedule(app.NewSchedule(identity="p", goal="x", cron="0 9 * * *", files=[f]))["id"]
    assert list(given.staging(box).glob("?" * 32)) == []   # deleting the task or the schedule deletes the last copy
    a = schedule.fire(tmpdb, tmpdb.execute("select * from schedules").fetchone())
    tmpdb.execute("update tasks set status='termine'")
    b = schedule.fire(tmpdb, tmpdb.execute("select * from schedules").fetchone())
    (outputs.files_dir(box, a) / "list.csv").write_bytes(b"edited by the run")
    assert (outputs.files_dir(box, b) / "list.csv").read_bytes() == b"1" == (given.schedule_dir(box, sid) / "list.csv").read_bytes()
    tid = app.create_task(app.NewTask(identity="p", goal="x", files=[send("a.png", b"1")["id"]]))["id"]
    app.followup_task(tid, app.Followup(text="and this", engine=FOLLOW, files=[send("b.png", b"1")["id"]]))
    assert list(given.staging(box).glob("?" * 32)) == []


def test_the_users_file_is_never_written_over(tmpdb, box, tmp_path, monkeypatch):
    monkeypatch.setattr(media, "files_dir", lambda w: tmp_path / "relay")
    tid = service.add_task(tmpdb, "p", "x", created_by="test", files=[send("a.csv", b"mine")["id"]])
    tmpdb.execute("update tasks set worker='w' where id=?", (tid,))
    tmpdb.commit()
    (tmp_path / "relay").mkdir()
    (tmp_path / "relay" / "a.csv").write_bytes(b"made before")
    os.utime(tmp_path / "relay" / "a.csv", (1, 1))
    assert media.place("w", "a.csv", outputs.files_dir(box, tid)).read_bytes() == b"mine"   # the user's, newer
    (tmp_path / "relay" / "a.csv").write_bytes(b"cropped since")
    assert media.place("w", "a.csv", outputs.files_dir(box, tid)).read_bytes() == b"cropped since"
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    monkeypatch.setattr(media, "share_files", lambda *a: None)
    with pytest.raises(SystemExit, match="another name"):
        cli.cmd_task(SimpleNamespace(action="result", id=tid, text="done", data="", attach=["a.csv"]))
    assert (outputs.files_dir(box, tid) / "a.csv").read_bytes() == b"mine"


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_opencodes_guard_opens_their_folder_only(box, tmp_path):
    look = given.view_dir(7)
    look.mkdir(parents=True)
    (look / "a.txt").write_text("x")
    (look / "trap.txt").symlink_to("/etc/passwd")
    shutil.copy(launcher.GUARD_DIR / "opencode" / "index.js", tmp_path / "guard.mjs")
    js = f"""import g from "./guard.mjs"
let hook; await g.setup({{ shell: {{ hook: async () => {{}} }}, tool: {{ hook: async (n, f) => {{ hook = f }} }} }})
for (const p of {json.dumps([str(look / 'a.txt'), str(look / 'trap.txt'), '/etc/passwd', str(look / '../8/b.txt')])}) {{
  try {{ hook({{ tool: "read", input: {{ path: p }} }}); console.log("open") }} catch {{ console.log("refused") }} }}"""
    (tmp_path / "t.mjs").write_text(js)
    env = {**os.environ, **{k: v for k, v in launcher.guard_env(7, "", look).items() if v is not None}, "BROWSIE_GUARD_MARKER": ""}
    out = subprocess.run(["node", str(tmp_path / "t.mjs")], capture_output=True, text=True, env=env)
    assert out.stdout.split() == ["open", "refused", "refused", "refused"], out.stderr


def test_a_file_that_did_not_follow_the_others_is_said(tmpdb, box, monkeypatch):
    monkeypatch.setattr(cli, "kept_page_open", lambda *a: True)
    tid = service.add_task(tmpdb, "p", "Sell this desk", created_by="test", files=[send(n, b"1")["id"] for n in ("desk.jpg", "drawer.jpg", "top.jpg")])
    row = lambda: tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    put = lambda *n: (cli.db.add_event(tmpdb, tid, "note", f"File dropped into the page: {', '.join(n)} (the page's file input)"), tmpdb.commit())
    assert given.left_out(tmpdb, row()) == []   # none on the page: they may be there to be read
    put("desk.jpg")
    assert given.left_out(tmpdb, row()) == ["drawer.jpg", "top.jpg"]
    def ready(detail):
        monkeypatch.setattr("sys.argv", ["admin", "task", "set", str(tid), "a_valider", "--click", "Publish", "--detail", detail])
        cli.main()
    with pytest.raises(SystemExit, match="drawer.jpg, top.jpg"):
        ready("ready: the listing")
    put("top.jpg")
    ready("ready: the listing. drawer.jpg left out: another desk")
    assert row()["status"] == "a_valider"
