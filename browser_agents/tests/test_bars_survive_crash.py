"""Issue #106: hidden scrollbars survive the closed CDP connection (phone.py, measured 2026-11-22), so a reconciler that
dies during a take-over leaves the agent's tab without its scrollbars (its page 15 px wider than usual, its captures bar-less).
The fix: a task whose take-over hid the bars is noted in data/handoff/ (`<tid>.bars`), and a restart (serve → restore_bars)
shows the bars again on the tabs of the tasks still waiting for a human, without opening any tab. These tests replay the crash
(the session cleared without close) and the restart; they fail on the code before the fix (no marker, no restore)."""
from browser_agents import remote
from test_remote import call, wide_page   # noqa: F401  (the take-over page fixture and the wide-page measure)
from test_remote import page   # noqa: F401  (fixture: a task in "login", a fake CDP, TOKENS in a temp dir)


def test_a_take_over_hiding_the_bars_notes_it_and_a_restart_shows_them(page, tmpdb):
    tid, base, fake = page
    wide_page(fake)
    assert call(base + "/shot?w=448&h=874&dpr=3")[0] == 200
    assert ("Emulation.setScrollbarsHidden", {"hidden": True}) in fake.calls
    marker = remote.TOKENS / f"{tid}.bars"
    assert marker.exists()   # the note a restart reads (#106)

    # the reconciler crashes mid take-over: no close(), no clear() — the hidden scrollbars stay on the tab
    remote.SESSIONS.clear()
    fake.calls.clear()
    fake.closed = False
    remote.restore_bars()   # what serve() does at startup
    assert ("Emulation.setScrollbarsHidden", {"hidden": False}) in fake.calls and fake.closed
    assert not marker.exists()


def test_the_restart_does_not_touch_the_tab_of_a_task_no_longer_waiting(page, tmpdb):
    tid, base, fake = page
    wide_page(fake)
    assert call(base + "/shot?w=448&h=874&dpr=3")[0] == 200
    marker = remote.TOKENS / f"{tid}.bars"
    assert marker.exists()
    tmpdb.execute("update tasks set status='termine' where id=?", (tid,))
    tmpdb.commit()
    remote.SESSIONS.clear()
    fake.calls.clear()
    remote.restore_bars()
    assert not [m for m, _ in fake.calls if m == "Emulation.setScrollbarsHidden"]   # no tab opened, nothing touched
    assert not marker.exists()


def test_an_ended_take_over_removes_the_note(page):
    tid, base, fake = page
    wide_page(fake)
    assert call(base + "/shot?w=448&h=874&dpr=3")[0] == 200
    assert (remote.TOKENS / f"{tid}.bars").exists()
    remote.drop(tid)   # « Ignorer », done, idle: the session closes, the bars go back with it
    assert not (remote.TOKENS / f"{tid}.bars").exists()
    fake.calls.clear()
    remote.restore_bars()
    assert not [m for m, _ in fake.calls if m == "Emulation.setScrollbarsHidden"]


def test_a_restart_without_any_note_does_nothing(tmpdb):
    remote.restore_bars()   # no data/handoff/ at all: nothing to restore, no error
    remote.restore_bars()   # the directory exists but is empty