"""One engine, several instances: what an instance's home changes, and what stays shared. Each case imports the
modules in a fresh interpreter, since the settings are read at import."""
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[2]


def probe(env: dict, code: str) -> dict:
    out = subprocess.run([sys.executable, "-c", textwrap.dedent(code)], capture_output=True, text=True,
                         env={"PATH": "/usr/bin:/bin", "HOME": env.pop("HOME_", "/tmp"), **env},
                         cwd=ENGINE / "browser_agents")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


SETTINGS = """
import json
from browser_agents import runtime as r, service as s
print(json.dumps({"home": str(r.HOME), "code": str(r.CODE), "instance": r.INSTANCE, "project": r.PROJECT, "main": r.MAIN,
                  "port": r.BACKOFFICE_PORT, "unit": r.RECONCILER_UNIT, "prefix": r.DAEMON_PREFIX, "data": str(r.DATA),
                  "profiles": str(r.PROFILES_DIR), "cdp": s.CDP_BASE, "novnc": s.NOVNC_BASE, "worker_image": r.WORKER_IMAGE,
                  "env_home": __import__("os").environ["BROWSER_AGENTS_HOME"]}))
"""


def test_the_engine_is_its_own_instance_by_default():
    # The instance is named after the folder the engine is cloned in (`browser-agents` for the live copy, `wt-...` in a
    # worktree): the test must not assume which one it runs from (#72).
    name = ENGINE.name.lower().replace("_", "-")
    v = probe({}, SETTINGS)
    assert v["main"] and v["home"] == str(ENGINE) and v["instance"] == name == v["project"]
    assert (v["port"], v["unit"], v["prefix"], v["cdp"], v["novnc"]) == (8090, "browser-agents-reconciler.service", "browser-agents-", 9301, 6301)
    assert v["data"] == str(ENGINE / "data")


def test_another_instance_from_its_home(tmp_path):
    home = tmp_path / "my-project"
    home.mkdir()
    (home / "instance.env").write_text("# my-project\nBACKOFFICE_PORT=8190\nCDP_BASE=9401\nNOVNC_BASE=6401\n"
                                       "RECONCILER_UNIT=my-project-reconciler.service\n")
    v = probe({"BROWSER_AGENTS_HOME": str(home)}, SETTINGS)
    assert not v["main"] and v["code"] == str(ENGINE) and v["home"] == str(home) == v["env_home"]
    assert v["instance"] == "my-project" == v["project"] and v["prefix"] == "browser_agents_my-project_"
    assert (v["port"], v["unit"], v["cdp"], v["novnc"]) == (8190, "my-project-reconciler.service", 9401, 6401)
    assert v["data"] == str(home / "data") and v["profiles"] == str(home / "profiles")
    assert v["worker_image"] == "browser-agents-worker"   # one worker image for every instance of the engine


def test_the_shell_wins_over_instance_env(tmp_path):
    home = tmp_path / "x"
    home.mkdir()
    (home / "instance.env").write_text("BACKOFFICE_PORT=8190\n")
    assert probe({"BROWSER_AGENTS_HOME": str(home), "BACKOFFICE_PORT": "8290"}, SETTINGS)["port"] == 8290


def test_workers_file_uses_absolute_paths_of_engine_and_instance(tmp_path):
    home = tmp_path / "my-project"
    home.mkdir()
    v = probe({"BROWSER_AGENTS_HOME": str(home), "BROWSER_AGENTS_DB": str(tmp_path / "s.db")}, """
        import json, time
        from browser_agents import db, runtime
        con = db.connect()
        con.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('pro', 9401, 6401, 0)")
        con.commit()
        runtime.ComposeDriver().regenerate(con)
        print(json.dumps({"yaml": runtime.WORKERS_FILE.read_text(), "files": runtime.compose_files(),
                          "filter": runtime.project_filter("worker-pro")}))
    """)
    y = v["yaml"]
    assert f"build: {ENGINE / 'worker'}" in y and "image: browser-agents-worker" in y and f"{home / 'profiles' / 'pro'}:/profile:Z" in y
    assert "./" not in y
    assert v["files"][:4] == ["-p", "my-project", "-f", str(ENGINE / "compose.yaml")] and str(home / "compose.workers.yaml") in v["files"]
    assert "label=com.docker.compose.project=my-project" in v["filter"]


def test_new_identity_skips_ports_busy_on_the_host(tmpdb, monkeypatch):
    from browser_agents import service
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    base = srv.getsockname()[1]
    monkeypatch.setattr(service, "CDP_BASE", base)          # its first CDP port is held by someone else
    monkeypatch.setattr(service, "NOVNC_BASE", 30000)
    service._insert(tmpdb, "a")
    assert tmpdb.execute("select cdp_port from identities where name='a'").fetchone()[0] == base + 1
    srv.close()


def test_port_range_exhausted(tmpdb, monkeypatch):
    from browser_agents import service
    monkeypatch.setattr(service, "PORT_SPAN", 1)
    monkeypatch.setattr(service, "CDP_BASE", 31001)
    monkeypatch.setattr(service, "NOVNC_BASE", 32001)
    service._insert(tmpdb, "a")
    import pytest
    with pytest.raises(service.Refused, match="no free port left"):
        service._insert(tmpdb, "b")


def test_reconciler_unit_text(tmp_path, monkeypatch):
    home = tmp_path / "my-project"
    home.mkdir()
    (home / "instance.env").write_text("RECONCILER_UNIT=my-project-reconciler.service\n")
    v = probe({"BROWSER_AGENTS_HOME": str(home), "HOME_": str(tmp_path)}, """
        import json, subprocess
        from types import SimpleNamespace
        from browser_agents import cli
        subprocess.run = lambda *a, **k: None          # no systemctl here
        subprocess.call = lambda *a, **k: 0
        try:
            cli.cmd_daemon(SimpleNamespace(action="install"))
        except SystemExit:
            pass
        from pathlib import Path
        print(json.dumps({"unit": (Path.home() / ".config/systemd/user/my-project-reconciler.service").read_text()}))
    """)
    u = v["unit"]
    assert f"WorkingDirectory={home}" in u and f"Environment=BROWSER_AGENTS_HOME={home}" in u
    assert f"ExecStart={ENGINE}/bin/admin daemon run" in u and "KillMode=process" in u and "my-project reconciler" in u


def test_ports_out_of_range_or_taken_are_moved(tmpdb, monkeypatch):
    """A profile written by the back-office container with another instance's ports (it cannot read instance.env or
    see the host), or whose port got taken since: moved to a free slot of this instance before it starts."""
    from browser_agents import service
    monkeypatch.setattr(service, "CDP_BASE", 31401)
    monkeypatch.setattr(service, "NOVNC_BASE", 32401)
    now = 0
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('test', 9301, 6301, ?)", (now,))
    tmpdb.commit()
    msg = service.ensure_ports(tmpdb, "test")
    assert "outside this instance's range" in msg and "31401/32401" in msg
    assert tuple(tmpdb.execute("select cdp_port, novnc_port from identities where name='test'").fetchone()) == (31401, 32401)
    assert service.ensure_ports(tmpdb, "test") is None          # in range and free: left alone
    srv = socket.socket()
    srv.bind(("127.0.0.1", 31401))
    srv.listen()
    try:
        assert "already in use" in service.ensure_ports(tmpdb, "test")   # taken since: moved again
        assert tmpdb.execute("select cdp_port from identities where name='test'").fetchone()[0] == 31402
    finally:
        srv.close()


def test_backoffice_container_gets_the_port_ranges():
    compose = (ENGINE / "compose.yaml").read_text()
    assert "CDP_BASE: ${CDP_BASE:-9301}" in compose and "NOVNC_BASE: ${NOVNC_BASE:-6301}" in compose
