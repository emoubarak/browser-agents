"""#165: a back-office recreated again and again without coming back alerts the phone, once per streak."""
from types import SimpleNamespace

from browser_agents import cli, reconciler


def test_alert_after_repeated_recreates(monkeypatch, tmp_path):
    flag = tmp_path / "enabled"
    flag.write_text("")
    up = {"v": False}
    drv = SimpleNamespace(reachable=lambda ports: up["v"], heal_backoffice=lambda: "recreated")
    monkeypatch.setitem(reconciler.DRIVERS, "compose", drv)
    monkeypatch.setattr(reconciler, "ROOT_FLAG", lambda: flag)
    sent = []
    monkeypatch.setattr(cli, "notify", lambda *a, **k: sent.append(a))
    monkeypatch.setattr(reconciler, "_backoffice_fails", 0)
    monkeypatch.setattr(reconciler, "_backoffice_recreated", 0)
    for _ in range(reconciler.FAILS_BEFORE_RECREATE * (reconciler.RECREATES_BEFORE_ALERT + 2)):
        reconciler.heal_backoffice()
    assert len(sent) == 1 and "Back-office" in sent[0][0]   # not on each recreate, not repeated
    up["v"] = True
    reconciler.heal_backoffice()
    assert reconciler._backoffice_recreated == 0   # back: the next streak alerts again
