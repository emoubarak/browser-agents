"""« Lancer avec » on the local model and this machine's RTX arbiter (browser-agents#81, #48).

`launcher._egpu()` reads box's arbiter, whose state folder (leases and usages) is EGPU_RUN. A test that
launches the « local » engine with a fake `pi` used to ask the host whether the GPU was free: with a real LoRA or
face-swap run holding the RTX, `test_opencode_and_pi_runs_answer_in_plain_text` went red on the work tree while it
passed in a fresh copy. Here the arbiter is a stand-in (EGPU_BIN) reading EGPU_RUN, the test's own folder set by
conftest: the host's GPU state lives in a folder beside it that no test run looks at, so a reservation on the
machine changes nothing, while a lease in the run's own folder still refuses it."""
import os
import textwrap
import time
from pathlib import Path

import pytest

from browser_agents import launcher, service

FAKE_EGPU = textwrap.dedent('''
    import os
    from pathlib import Path

    def dossier():
        # like the real egpu: the folder this run asks for, else the host's
        d = Path(os.environ.get("EGPU_RUN") or os.environ["HOST_EGPU_DIR"])
        d.mkdir(parents=True, exist_ok=True)
        return d

    def local_dispo():
        for bail in dossier().glob("bail-*"):
            return False, "gpu reservation (bail: %s)" % bail.stem
        return True, ""

    def marquer_occupe():
        (dossier() / "usage.lock").touch()
''')


@pytest.fixture
def prof(tmpdb):
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (time.time(),))
    tmpdb.commit()
    return tmpdb


@pytest.fixture
def local_task(prof, tmp_path, monkeypatch):
    """A task on the « local » engine, run by a fake `pi`, with the arbiter replaced by a stand-in: EGPU_RUN is this
    test's folder (conftest), and the host's folder is only what a run falls back to when it asks for none."""
    arbiter = tmp_path / "fake-egpu.py"
    arbiter.write_text(FAKE_EGPU)
    monkeypatch.setenv("EGPU_BIN", str(arbiter))
    monkeypatch.setenv("HOST_EGPU_DIR", str(tmp_path / "host-egpu"))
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
    tid = service.add_task(prof, "p", "Relève les prix", quiet=True, created_by="test")
    prof.execute("update tasks set launch_engine=? where id=?", (launcher.LOCAL, tid))
    prof.commit()
    return prof, tid


def test_a_lease_on_the_host_gpu_never_blocks_a_test_run(local_task):
    """#81: the RTX of the machine is not part of the test. Before the fix EGPU_RUN was unset, so the arbiter read
    this machine's state folder, and a reservation written there refused the run (a LoRA trial on the host)."""
    prof, tid = local_task
    host = Path(os.environ["HOST_EGPU_DIR"])
    host.mkdir(parents=True, exist_ok=True)
    (host / "bail-essai-lora-27").write_text("essai LoRA pi #27, témoin sans LoRA")
    assert launcher.run(tid) == 0
    assert prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == "finie"
    last = prof.execute("select message from events where task_id=? and kind='launch' order by id desc",
                        (tid,)).fetchone()[0]
    assert "vu par pi" in last
    own = Path(launcher._egpu().dossier())
    assert own != host   # the run looks at its own folder, never at the host's
    assert not (own / "bail-essai-lora-27").exists()   # the host's lease stayed on the host


def test_a_lease_in_the_run_own_folder_still_refuses_the_local_run(local_task):
    """The arbiter is still asked, and still refuses: simulating local_dispo is enough to test the refusal, no
    real GPU needed."""
    prof, tid = local_task
    state = Path(launcher._egpu().dossier())
    state.mkdir(parents=True, exist_ok=True)
    (state / "bail-face-swap").write_text("face swap on the RTX")
    with pytest.raises(RuntimeError) as refused:
        launcher.run(tid)
    assert "gpu reservation" in str(refused.value) and "face-swap" in str(refused.value)
    assert prof.execute("select launch from tasks where id=?", (tid,)).fetchone()[0] == "erreur"
