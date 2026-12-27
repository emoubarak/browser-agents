"""Regression tests for the bound on automatic usage-limit relaunches (browser-agents#2)."""
import json
import time

import pytest

from browser_agents import cli, launcher, service


@pytest.fixture(autouse=True)
def no_reconciler(monkeypatch):
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)


def _limit_task(con, tmp_path, monkeypatch, *, quiet=True):
    con.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)",
                (time.time(),))
    tid = service.add_task(con, "p", "g", quiet=quiet)
    con.execute("insert into identities (name,cdp_port,novnc_port,created_at,parent,desired) "
                "values ('p-t1',9302,6302,?,'p','running')", (time.time(),))
    con.execute("update tasks set status='en_cours', launch='en_cours', launch_engine='sonnet', worker='p-t1' "
                "where id=?", (tid,))
    con.commit()
    fake = tmp_path / "claude"
    line = json.dumps({"type": "result", "subtype": "success", "is_error": True, "api_error_status": 429,
                       "result": "You've hit your 5-hour limit · resets 9:50pm (Europe/Paris)", "session_id": "abc-123"})
    (tmp_path / "answer.json").write_text(line + "\n")
    fake.write_text('#!/bin/sh\ncat > /dev/null\ncat "$(dirname "$0")/answer.json"\nexit 1\n')
    fake.chmod(0o755)
    monkeypatch.setenv("CLAUDE_BIN", str(fake))
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "logs")
    reprise = time.time() + 3600
    monkeypatch.setattr(launcher, "usage_limit", lambda out, code: {
        "libelle": "5-hour limit", "message": "limit", "reprise": reprise, "heure": "17:00", "connue": False})
    sent = []
    monkeypatch.setattr(cli, "notify", lambda *a, **k: sent.append(a))
    return tid, reprise, sent


def test_too_many_limit_relaunches_end_in_echec_and_release_the_copy(tmpdb, tmp_path, monkeypatch):
    tid, reprise, sent = _limit_task(tmpdb, tmp_path, monkeypatch, quiet=False)
    n = getattr(launcher, "LIMIT_RELAUNCHES", 5)
    for _ in range(n):
        assert launcher.run(tid) == 0
        row = tmpdb.execute("select status, launch, launch_at, followup from tasks where id=?", (tid,)).fetchone()
        assert row["status"] == "en_cours"
        assert row["launch"] == "demandee" and abs(row["launch_at"] - reprise) <= 1
        assert "usage limit stopped your previous run" in row["followup"]

    assert launcher.run(tid) == 1
    row = tmpdb.execute("select status, launch, detail from tasks where id=?", (tid,)).fetchone()
    assert row["status"] == "echec"
    assert row["launch"] != "demandee"
    assert "usage limit" in row["detail"]
    assert sent and "failed" in sent[-1][0]   # a real failure tells the phone, as any other echec

    copy = tmpdb.execute("select desired, purge from identities where name='p-t1'").fetchone()
    assert copy["desired"] == "deleted" and copy["purge"] == 1

    events = [(r["kind"], r["message"]) for r in
              tmpdb.execute("select kind, message from events where task_id=? order by id", (tid,))]
    assert any(kind == "status" and msg.startswith("echec") and "usage limit" in msg for kind, msg in events)
    assert sum(kind == "launch" and msg.startswith("Claude usage limit (") for kind, msg in events) == n + 1


def test_one_legitimate_limit_wait_still_relaunches_at_reset(tmpdb, tmp_path, monkeypatch):
    tid, reprise, sent = _limit_task(tmpdb, tmp_path, monkeypatch)
    assert launcher.run(tid) == 0
    row = tmpdb.execute("select status, launch, launch_at, followup from tasks where id=?", (tid,)).fetchone()
    assert row["status"] == "en_cours"
    assert row["launch"] == "demandee" and abs(row["launch_at"] - reprise) <= 1
    assert "usage limit stopped your previous run" in row["followup"]
    assert tmpdb.execute("select desired from identities where name='p-t1'").fetchone()[0] == "running"
    assert not sent
