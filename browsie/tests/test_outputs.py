"""What a task hands back: the typed output is checked before it is stored, and the back-office serves it."""
import json
import time
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from browsie import app, cli, outputs


@pytest.mark.parametrize("out", [
    {"kind": "value", "value": 12.5, "unit": "€", "label": "prix", "url": "https://books.toscrape.com/"},
    {"kind": "value", "value": 0},
    {"kind": "list", "items": [{"titre": "A", "prix": 3, "url": "https://a.fr/1"}, {"titre": "B", "note": "x"}]},
    {"kind": "record", "fields": {"titre": "A", "année": 2011}, "image": "https://a.fr/a.jpg"},
    {"kind": "files", "items": [{"url": "https://a.fr/a.jpg", "name": "a"}, {"file": "facture.pdf"}]},
    {"kind": "action", "done": "annonce publiée", "url": "https://a.fr/annonce/1", "ref": "A-1"},
    {"kind": "verdict", "answer": "arnaque probable", "confidence": "haute", "reasons": ["prix trop bas"],
     "sources": ["https://a.fr/1"], "missing": "le vendeur n'a pas été contacté"},
])
def test_every_kind_is_accepted(out):
    o = outputs.check(out, attached={"facture.pdf"})
    assert o["kind"] == out["kind"]
    assert json.loads(json.dumps(o)) == o


def test_a_list_keeps_every_field_in_order():
    o = outputs.check({"kind": "list", "items": [{"titre": "A", "prix": 3, "url": "https://a.fr/1"}, {"titre": "B", "note": "x"}]})
    assert o["columns"] == ["titre", "prix", "note"]   # url and image are drawn as a link and a thumbnail, not columns


@pytest.mark.parametrize("out, why", [
    ({"kind": "table"}, "kind"),
    ({"kind": "value"}, "value"),
    ({"kind": "list", "items": [["a", "b"]]}, "objects"),
    ({"kind": "list", "items": [{"x": {"nested": 1}}]}, "text, a number"),
    ({"kind": "record", "fields": {}, "url": "https://a.fr"}, "fields"),
    ({"kind": "files", "items": [{"name": "ni url ni fichier"}]}, "exactly one"),
    ({"kind": "files", "items": [{"file": "../../etc/passwd"}]}, "without a path"),
    ({"kind": "files", "items": [{"file": "pas-joint.png"}]}, "not attached"),
    ({"kind": "action", "done": "x", "url": "javascript:alert(1)"}, "http(s) URL"),
    ({"kind": "verdict", "answer": "x", "sources": ["file:///etc/passwd"]}, "http(s) URL"),
])
def test_bad_outputs_are_refused_with_a_reason(out, why):
    with pytest.raises(outputs.Invalid, match=why.replace("(", r"\(").replace(")", r"\)")):
        outputs.check(out, attached=set())


def task(tmpdb):
    now = time.time()
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (now,))
    tid = tmpdb.execute("insert into tasks (identity,goal,created_at,updated_at) values ('p','g',?,?)", (now, now)).lastrowid
    tmpdb.commit()
    return tid


def test_cli_stores_markdown_typed_data_and_files(tmpdb, tmp_path, monkeypatch):
    tid = task(tmpdb)
    shot = tmp_path / "preuve.png"
    shot.write_bytes(b"\x89PNG")
    report = tmp_path / "rapport.md"
    report.write_text("# Bilan\n\n- un\n- deux\n")
    data = {"kind": "action", "done": "annonce publiée", "url": "https://a.fr/1", "file": "preuve.png"}
    cli.cmd_task(SimpleNamespace(action="result", id=tid, text=f"@{report}", data=json.dumps(data), attach=[str(shot)]))
    t = tmpdb.execute("select result, output from tasks where id=?", (tid,)).fetchone()
    assert t["result"].startswith("# Bilan")
    assert json.loads(t["output"])["file"] == "preuve.png"
    assert (outputs.files_dir(tmp_path, tid) / "preuve.png").read_bytes() == b"\x89PNG"
    ev = tmpdb.execute("select message from events where task_id=? and kind='result'", (tid,)).fetchone()[0]
    assert ev.startswith("[action] 1 file(s) attached")
    # the list shows the kind only; the data comes on demand, the file behind the password
    monkeypatch.setattr(app, "DATA", tmp_path)
    row = next(x for x in app.tasks() if x["id"] == tid)
    assert row["output"] == {"kind": "action", "n": None}   # from SQL, no parse of the data
    assert app.task_output(tid)["done"] == "annonce publiée"
    assert app.task_file(tid, "preuve.png").headers["content-security-policy"] == "sandbox"
    for bad in ("../state.db", ".env", "nope.png"):
        with pytest.raises(HTTPException):
            app.task_file(tid, bad)


def test_cli_refuses_a_bad_output_and_keeps_the_old_result(tmpdb):
    tid = task(tmpdb)
    tmpdb.execute("update tasks set result='avant' where id=?", (tid,))
    tmpdb.commit()
    with pytest.raises(SystemExit, match="output refused"):
        cli.cmd_task(SimpleNamespace(action="result", id=tid, text="après", data='{"kind": "liste"}', attach=None))
    assert tmpdb.execute("select result from tasks where id=?", (tid,)).fetchone()[0] == "avant"


def test_a_plain_text_result_still_works(tmpdb):
    tid = task(tmpdb)
    cli.cmd_task(SimpleNamespace(action="result", id=tid, text="https://a.fr/post/1", data=None, attach=None))
    t = tmpdb.execute("select result, output from tasks where id=?", (tid,)).fetchone()
    assert (t["result"], t["output"]) == ("https://a.fr/post/1", "")


def test_an_empty_list_is_an_answer():
    assert outputs.check({"kind": "list", "items": []}) == {"kind": "list", "items": [], "columns": []}


@pytest.mark.parametrize("out", [{"kind": "value", "value": float("nan")}, {"kind": "value", "value": 1, "url": "http://a.fr\n"}])
def test_values_json_cannot_carry_are_refused(out):
    with pytest.raises(outputs.Invalid):
        outputs.check(out)


def test_a_new_result_replaces_the_typed_output(tmpdb):
    tid = task(tmpdb)
    cli.cmd_task(SimpleNamespace(action="result", id=tid, text="v1", data='{"kind": "value", "value": 1}', attach=None))
    cli.cmd_task(SimpleNamespace(action="result", id=tid, text="v2", data=None, attach=None))
    assert tmpdb.execute("select output from tasks where id=?", (tid,)).fetchone()[0] == ""
    assert next(x for x in app.tasks() if x["id"] == tid)["output"] is None


def test_nothing_is_copied_when_the_output_is_refused(tmpdb, tmp_path):
    tid = task(tmpdb)
    f = tmp_path / "a.png"
    f.write_bytes(b"x")
    with pytest.raises(SystemExit):
        cli.cmd_task(SimpleNamespace(action="result", id=tid, text="t", data='{"kind": "nope"}', attach=[str(f)]))
    assert not outputs.files_dir(tmp_path, tid).exists()
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "a.png").write_bytes(b"y")
    with pytest.raises(outputs.Invalid, match="two files"):
        outputs.plan_attach([f, tmp_path / "b" / "a.png"])


def test_a_mistyped_file_argument_is_not_stored_as_text():
    with pytest.raises(SystemExit, match="no such file"):
        cli.arg_text("@rapport-absent.md")
    assert cli.arg_text("@marc a dit oui") == "@marc a dit oui"


def test_an_action_url_that_was_a_form_post_is_dropped():
    # task 81: the form was sent to httpbin.org/post, which answers 405 to the GET a button makes
    posted = outputs.posted_urls(['<form method="post" action="https://httpbin.org/post">', "ok"])
    o = outputs.check({"kind": "action", "done": "formulaire envoyé", "url": "https://httpbin.org/post", "file": "c.png"},
                      attached={"c.png"}, posted=posted)
    assert "url" not in o and o["file"] == "c.png"
    kept = outputs.check({"kind": "action", "done": "publiée", "url": "https://a.fr/annonce/1"}, posted=posted)
    assert kept["url"] == "https://a.fr/annonce/1"


def test_what_was_not_done_reads_as_a_sentence():
    o = outputs.check({"kind": "value", "value": "ok", "missing": ["no price on two items", "one page did not load"]})
    assert o["missing"] == "no price on two items; one page did not load"
