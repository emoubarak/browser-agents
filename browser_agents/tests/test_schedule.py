"""Scheduled tasks: the cron parser, the reconciler's pass, the service rules."""
import time
from datetime import datetime

import pytest

from browser_agents import db, schedule, service


def ts(y, mo, d, h, mi):
    return datetime(y, mo, d, h, mi).timestamp()


def test_next_after_basic():
    assert schedule.next_after("*/15 * * * *", ts(2026, 10, 12, 10, 7)) == ts(2026, 10, 12, 10, 15)
    assert schedule.next_after("0 9 * * *", ts(2026, 10, 12, 9, 0)) == ts(2026, 10, 13, 9, 0)   # strictly after
    assert schedule.next_after("30 8 1 * *", ts(2026, 10, 12, 0, 0)) == ts(2026, 11, 1, 8, 30)


def test_weekdays_and_either_rule():
    # 2026-10-12 is a Monday: 0 9 * * 1-5 from Friday evening is Monday
    assert schedule.next_after("0 9 * * 1-5", ts(2026, 10, 9, 18, 0)) == ts(2026, 10, 12, 9, 0)
    # day-of-month AND weekday both given: either matches (cron). The 13th or any Sunday, from Mon 12th
    assert schedule.next_after("0 0 13 * 0", ts(2026, 10, 12, 1, 0)) == ts(2026, 10, 13, 0, 0)
    assert schedule.next_after("0 0 * * 7", ts(2026, 10, 12, 1, 0)) == ts(2026, 10, 18, 0, 0)   # 7 = Sunday
    assert schedule.next_after("0 8 * * mon", ts(2026, 10, 12, 9, 0)) == ts(2026, 10, 19, 8, 0)
    assert schedule.next_after("@daily", ts(2026, 10, 12, 9, 0)) == ts(2026, 10, 13, 0, 0)


@pytest.mark.parametrize("bad", ["", "* * * *", "61 * * * *", "* 24 * * *", "a * * * *", "*/0 * * * *", "5-1 * * * *", "0 0 31 2 *"])
def test_bad_expressions(bad):
    with pytest.raises(schedule.BadCron):
        schedule.next_after(bad, time.time())


def mk(con, **kw):
    con.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('acme', 9400, 6400, 0)")
    con.commit()
    args = dict(identity="acme", goal="Relève les prix", cron="*/10 * * * *")
    args.update(kw)
    return service.add_schedule(con, **args)


def test_add_validates(tmpdb):
    with pytest.raises(service.Refused):
        service.add_schedule(tmpdb, "nobody", "x", "* * * * *")
    mk(tmpdb)
    with pytest.raises(service.Refused, match="cron"):
        service.add_schedule(tmpdb, "acme", "x")                       # neither
    with pytest.raises(service.Refused, match="cron"):
        service.add_schedule(tmpdb, "acme", "x", "* * * * *", time.time() + 99)   # both
    with pytest.raises(service.Refused, match="passed"):
        service.add_schedule(tmpdb, "acme", "x", run_at=time.time() - 3600)
    with pytest.raises(service.Refused, match="engine"):
        service.add_schedule(tmpdb, "acme", "x", "* * * * *", engine="nope")
    with pytest.raises(service.Refused, match="goal"):
        service.add_schedule(tmpdb, "acme", " ", "* * * * *")


def test_tick_fires_and_reschedules(tmpdb):
    sid = mk(tmpdb, engine="haiku")
    now = ts(2026, 10, 12, 10, 7)
    assert schedule.tick(tmpdb, now) == []                       # first pass only computes next_run
    row = tmpdb.execute("select * from schedules").fetchone()
    assert row["next_run"] == ts(2026, 10, 12, 10, 10)
    assert schedule.tick(tmpdb, ts(2026, 10, 12, 10, 10) + 5) == [1]
    t = tmpdb.execute("select * from tasks").fetchone()
    assert (t["identity"], t["goal"], t["schedule"], t["launch"], t["launch_engine"]) == ("acme", "Relève les prix", sid, "demandee", "haiku")
    row = tmpdb.execute("select * from schedules").fetchone()
    assert row["next_run"] == ts(2026, 10, 12, 10, 20) and row["runs"] == 1 and row["last_task"] == 1


def test_no_pile_up_while_previous_runs(tmpdb):
    mk(tmpdb)
    schedule.tick(tmpdb, ts(2026, 10, 12, 10, 7))
    assert schedule.tick(tmpdb, ts(2026, 10, 12, 10, 10) + 1) == [1]
    # task 1 still en_attente: the next time passes without creating another
    assert schedule.tick(tmpdb, ts(2026, 10, 12, 10, 20) + 1) == []
    assert "still running" in tmpdb.execute("select message from schedules").fetchone()["message"]
    assert tmpdb.execute("select next_run from schedules").fetchone()[0] == ts(2026, 10, 12, 10, 30)
    tmpdb.execute("update tasks set status='termine'")
    assert schedule.tick(tmpdb, ts(2026, 10, 12, 10, 30) + 1) == [2]


def test_missed_cron_is_skipped_not_run_late(tmpdb):
    mk(tmpdb)
    schedule.tick(tmpdb, ts(2026, 10, 12, 10, 7))
    assert schedule.tick(tmpdb, ts(2026, 10, 12, 14, 0)) == []   # machine was off for hours
    row = tmpdb.execute("select * from schedules").fetchone()
    assert row["message"].startswith("12 Oct 10:10 missed (machine off?)") and row["next_run"] == ts(2026, 10, 12, 14, 10)


def test_one_off_date_fires_once_even_late(tmpdb):
    at = time.time() + 120
    sid = mk(tmpdb, cron="", run_at=at)
    assert schedule.tick(tmpdb, at + 3600) == [1]               # an hour late: still run, it was asked for
    row = tmpdb.execute("select * from schedules").fetchone()
    assert row["enabled"] == 0 and row["next_run"] is None
    assert schedule.tick(tmpdb, at + 7200) == []
    service.schedule_now(tmpdb, sid)                            # « Lancer maintenant » re-enables and fires once
    assert schedule.tick(tmpdb) == [2]


def test_pause_resume_and_delete(tmpdb):
    sid = mk(tmpdb)
    service.update_schedule(tmpdb, sid, enabled=False)
    assert schedule.tick(tmpdb, ts(2026, 10, 12, 10, 10)) == []
    service.update_schedule(tmpdb, sid, enabled=True)
    assert tmpdb.execute("select next_run from schedules").fetchone()[0] is None   # recomputed, nothing made up
    schedule.tick(tmpdb, ts(2026, 10, 12, 10, 10))
    schedule.tick(tmpdb, ts(2026, 10, 12, 10, 20) + 1)
    service.delete_schedule(tmpdb, sid)
    assert tmpdb.execute("select schedule from tasks").fetchone()[0] is None
    assert tmpdb.execute("select count(*) from schedules").fetchone()[0] == 0


def test_deleted_profile_pauses_a_one_off_and_reports(tmpdb):
    mk(tmpdb, cron="0 9 * * *")
    tmpdb.execute("update identities set desired='deleted'")
    schedule.tick(tmpdb, ts(2026, 10, 12, 8, 0))
    schedule.tick(tmpdb, ts(2026, 10, 12, 9, 0))
    assert "unknown profile" in tmpdb.execute("select message from schedules").fetchone()["message"]
    assert tmpdb.execute("select count(*) from tasks").fetchone()[0] == 0


def test_describe():
    assert schedule.describe("0 9 * * 1-5") == "Monday to Friday at 09:00"
    assert schedule.describe("*/15 * * * *") == "every 15 minutes"
    assert schedule.describe("@daily") == "every day at 00:00"
    assert schedule.describe("* * * * *") == "every minute" and schedule.describe("*/1 * * * *") == "every minute"
    assert schedule.describe("5 * * * *") == "every hour at :05" and schedule.describe("30 */2 * * *") == "every 2 h at :30"
    assert schedule.describe("0 8 * * 1") == "every Monday at 08:00" and schedule.describe("0 8 * * 0") == "every Sunday at 08:00"
    assert schedule.describe("0 8 * * 6,0") == "weekends at 08:00"
    assert schedule.describe("0 8 5 * *") == "on day 5 of every month at 08:00"
    assert schedule.describe("5 4 1,15 * *") == "5 4 1,15 * *"


def test_api_roundtrip(tmpdb, monkeypatch):
    from fastapi import HTTPException
    from browser_agents import app
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('acme', 9400, 6400, 0)")
    tmpdb.commit()
    body = app.NewSchedule(identity="acme", goal="Prix", cron="0 9 * * 1-5", launch="haiku", quiet=True)
    sid = app.create_schedule(body)["id"]
    [row] = app.list_schedules()
    assert (row["id"], row["when"], row["engine"], row["quiet"]) == (sid, "Monday to Friday at 09:00", "haiku", 1)
    with pytest.raises(HTTPException) as e:
        app.create_schedule(app.NewSchedule(identity="acme", goal="x", cron="nope"))
    assert e.value.status_code == 422
    app.patch_schedule(sid, app.SchedulePatch(enabled=False))
    assert app.list_schedules()[0]["enabled"] == 0
    assert "schedules" in app.marks(tmpdb)
    app.delete_schedule(sid)
    assert app.list_schedules() == []
