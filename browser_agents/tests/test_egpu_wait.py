"""« Modèle local » planifié et le retour de la RTX (browser-agents#119) : depuis le 23/11/2026 une réservation de la
RTX (ou un programme étranger) la vide après 2 min ; un run planifié doit attendre son retour
(`egpu.attendre_dispo`) au lieu d'être refusé, un run lancé à la main reste un refus immédiat. Comme #81 : l'arbitre
est une simulation (EGPU_BIN) lisant le dossier EGPU_RUN du test, jamais l'état réel de la machine."""
import textwrap
import time
from pathlib import Path

import pytest

from browser_agents import launcher, service

FAKE_EGPU = textwrap.dedent('''
    import os
    from pathlib import Path

    def dossier():
        d = Path(os.environ["EGPU_RUN"])
        d.mkdir(parents=True, exist_ok=True)
        return d

    def local_dispo():
        for bail in dossier().glob("bail-*"):
            return False, "gpu reservation (bail: %s)" % bail.stem
        return True, ""

    def marquer_occupe():
        (dossier() / "usage.lock").touch()

    def attendre_dispo(attendre, dire=None):
        # like the real egpu: (True/False, raison), dire(raison) at the start of the wait; here the reservation ends at once
        if dire:
            dire("en attente de la RTX : gpu reservation")
        for bail in list(dossier().glob("bail-*")):
            bail.unlink()
        return True, ""
''')


@pytest.fixture
def local_task(tmpdb, tmp_path, monkeypatch):
    """A task on the « local » engine, run by a fake `pi`, arbiter replaced by a stand-in reading EGPU_RUN (conftest)."""
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (time.time(),))
    tmpdb.commit()
    arbiter = tmp_path / "fake-egpu.py"
    arbiter.write_text(FAKE_EGPU)
    monkeypatch.setenv("EGPU_BIN", str(arbiter))
    pi = tmp_path / "fake-pi"
    pi.write_text('#!/bin/sh\necho "vu par pi"\n')
    pi.chmod(0o755)
    monkeypatch.setenv("PI_BIN", str(pi))
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(tmp_path / "pi-conf"))
    monkeypatch.setenv("LOCAL_MODEL_URL", "http://127.0.0.1:9/")
    monkeypatch.setenv("LOCAL_MODEL", "qwen-x")
    monkeypatch.setattr(launcher, "local_models", lambda: {"qwen-x": {"label": "Qwen X"}})
    monkeypatch.setattr(launcher, "_has_node", lambda path: True)
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "logs")
    monkeypatch.setattr("browser_agents.cli.notify", lambda *a, **k: None)   # a test never wakes the phone
    tid = service.add_task(tmpdb, "p", "Relève les prix", quiet=True, created_by="test")
    tmpdb.execute("update tasks set launch_engine=? where id=?", (launcher.LOCAL, tid))
    tmpdb.commit()
    return tmpdb, tid


def test_a_scheduled_run_waits_for_the_card_instead_of_being_refused(local_task, monkeypatch):
    """#119: tick started the run (BROWSER_AGENTS_TICK): a reservation on the RTX makes it wait (egpu.attendre_dispo,
    bounded) and say so in its journal, then it runs. Before the fix it was refused at once (« local model unavailable »)."""
    prof, tid = local_task
    monkeypatch.setenv("BROWSER_AGENTS_TICK", "1")
    state = Path(launcher._egpu().dossier())
    state.mkdir(parents=True, exist_ok=True)
    (state / "bail-face-swap").write_text("face swap on the RTX")
    assert launcher.run(tid) == 0
    assert prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == "finie"
    msgs = [m for (m,) in prof.execute("select message from events where task_id=? and kind='launch' order by id", (tid,))]
    assert any("RTX" in m for m in msgs)   # the wait was said in the run's journal
    assert any("vu par pi" in m for m in msgs)   # and the run went on


def test_a_manual_run_is_still_refused_at_once(local_task):
    """`admin claude N` typed by hand (no BROWSER_AGENTS_TICK): unchanged, an immediate refusal with egpu's reason."""
    prof, tid = local_task
    state = Path(launcher._egpu().dossier())
    state.mkdir(parents=True, exist_ok=True)
    (state / "bail-essai-lora-27").write_text("essai LoRA")
    with pytest.raises(RuntimeError) as refused:
        launcher.run(tid)
    assert "gpu reservation" in str(refused.value) and "essai-lora-27" in str(refused.value)
    assert prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == "erreur"