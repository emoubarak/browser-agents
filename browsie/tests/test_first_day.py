"""From nothing to a first task: the one-command start, the signed-in link, the sample task, the AI found on the computer."""
import json
import multiprocessing
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from browsie import cli, db, launcher, runtime, sample, service, signin, start


def _open(path, barrier, out):
    os.environ["BROWSIE_DB"] = str(path)
    barrier.wait()
    try:
        con = db.connect()
        out.put(con.execute("select count(*) from tasks").fetchone()[0])
    except Exception as exc:
        out.put(repr(exc))


def test_a_new_database_opened_by_several_processes_at_once(tmp_path):
    ctx = multiprocessing.get_context("spawn")
    barrier, out = ctx.Barrier(6), ctx.Queue()
    ps = [ctx.Process(target=_open, args=(tmp_path / "state.db", barrier, out)) for _ in range(6)]
    [p.start() for p in ps]
    got = [out.get(timeout=60) for _ in ps]
    [p.join() for p in ps]
    assert got == [0] * 6
    assert [p.name for p in tmp_path.iterdir() if ".new" in p.name or "tmp" in p.name] == []


# --- the password and the link ---

@pytest.fixture
def env_file(monkeypatch, tmp_path):
    f = tmp_path / ".env"
    monkeypatch.setattr(start, "ENV_FILE", f)
    monkeypatch.setattr(runtime, "ENV_FILE", f)
    monkeypatch.delenv("BACKOFFICE_PASSWORD", raising=False)
    monkeypatch.delenv("BACKOFFICE_AUTH", raising=False)
    return f


def test_start_makes_a_password_once_and_keeps_the_rest_of_the_file(env_file, monkeypatch):
    env_file.write_text("# mine\nBACKOFFICE_PASSWORD=change-me\nOPENROUTER_API_KEY=k\n")
    assert start.ensure_password() is True
    made = env_file.read_text()
    assert "change-me" not in made and "OPENROUTER_API_KEY=k" in made and made.startswith("# mine\n")
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    assert start.ensure_password() is False and env_file.read_text() == made


def test_start_never_touches_a_password_already_chosen(env_file, monkeypatch):
    env_file.write_text("BACKOFFICE_PASSWORD=mine\n")
    monkeypatch.setenv("BACKOFFICE_PASSWORD", "mine")
    assert start.ensure_password() is False
    assert env_file.read_text() == "BACKOFFICE_PASSWORD=mine\n"


def test_the_signed_in_link_works_once_and_not_after_its_time(tmp_path, monkeypatch):
    token = signin.make(tmp_path)
    assert token not in (tmp_path / "signin.json").read_text()
    assert not signin.take(tmp_path, "wrong")
    assert signin.take(tmp_path, token) and not signin.take(tmp_path, token)
    token = signin.make(tmp_path)
    now = signin.time.time()
    monkeypatch.setattr(signin.time, "time", lambda: now + signin.MINUTES * 60 + 1)
    assert not signin.take(tmp_path, token)


def test_the_link_signs_the_browser_in(tmp_path, monkeypatch):
    from browsie import app as webapp
    from test_app import _get
    monkeypatch.setenv("BACKOFFICE_PASSWORD", "secret")
    monkeypatch.setattr(webapp, "DATA", tmp_path)
    name, value = webapp.remember_cookie()
    st, h = _get("/signin/wrong")
    assert st == 303 and "set-cookie" not in dict(h)
    path = f"/signin/{signin.make(tmp_path)}"
    st, h = _get(path)
    assert st == 303 and dict(h)["location"] == "/" and dict(h)["set-cookie"].startswith(f"{name}={value};") and "HttpOnly" in dict(h)["set-cookie"]
    assert "set-cookie" not in dict(_get(path)[1])   # once


def test_an_agent_cannot_start_the_app():
    from browsie import bash_guard
    assert "start" in bash_guard.AGENT_DENIED


# --- podman and Docker ---

def _only(monkeypatch, *names):
    monkeypatch.delenv("COMPOSE_CMD", raising=False)
    monkeypatch.setattr(runtime.shutil, "which", lambda n, *a, **k: f"/usr/bin/{n}" if n in names else None)


def test_compose_with_podman_uses_this_environments_own(monkeypatch, tmp_path):
    _only(monkeypatch, "podman", "docker", "podman-compose")
    monkeypatch.setattr(runtime.sys, "executable", str(tmp_path / "python"))
    assert runtime.compose_cmd() == ["podman", "compose"]
    (tmp_path / "podman-compose").touch()
    assert runtime.compose_cmd() == [str(tmp_path / "podman-compose")]   # never the distribution's


def test_docker_builds_through_compose_with_this_accounts_uid(monkeypatch):
    _only(monkeypatch, "docker")
    monkeypatch.setattr(runtime.os, "getuid", lambda: 1234)
    seen = {}

    def popen(cmd, stdin=None, **k):
        seen.update(cmd=cmd, spec=json.load(stdin))
        return "proc"
    monkeypatch.setattr(runtime.subprocess, "Popen", popen)
    assert runtime.build_worker() == "proc"
    build = seen["spec"]["services"]["worker"]["build"]
    assert seen["cmd"][:2] == ["docker", "compose"] and build["dockerfile"] == "Containerfile" and build["args"]["WORKER_UID"] == "1234"


def test_no_engine_says_so(monkeypatch):
    _only(monkeypatch)
    monkeypatch.setattr(start.os, "getuid", lambda: 1000)
    assert "podman or Docker is needed" in start.engine_problem()


def test_docker_without_the_right_to_use_it_says_how(monkeypatch):
    _only(monkeypatch, "docker")
    monkeypatch.setattr(start.os, "getuid", lambda: 1000)
    monkeypatch.setattr(start.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "permission denied while trying to connect"))
    assert "usermod -aG docker" in start.engine_problem()


def test_the_image_builds_with_an_old_podman():
    """No heredoc: podman 4.9 (Ubuntu 24.04) reads each of its lines as an instruction."""
    worker = Path(launcher.__file__).parents[2] / "worker"
    text = (worker / "Containerfile").read_text()
    assert "<<" not in text and all((worker / n).exists() for n in ("patch-neko.py", "neko-watchdog.js"))


# --- the icon (packaging/) ---

@pytest.mark.parametrize("runs, image, port, code, did", [
    (True, "sha256:x", "", 0, ["opened"]),             # the app answers: at once, nothing started
    (False, None, "", start.NOT_READY, []),            # 2.4 GB to download: in a window that shows it, never from a silent click
    (True, None, "", start.NOT_READY, []),             # the first setup was cut during the download: the app runs, without a browser
    (True, "sha256:x", "used", start.NOT_READY, []),   # another program answers there: it never gets a sign-in link
    (False, "sha256:x", "", 0, ["started"])])
def test_the_icon_opens_the_app_and_never_sets_it_up_in_silence(env_file, monkeypatch, runs, image, port, code, did):
    done = []
    monkeypatch.setattr(start, "port_problem", lambda: port)
    monkeypatch.setattr(start, "wait_app", lambda s=60: runs)
    monkeypatch.setattr(start, "_link", lambda: "http://127.0.0.1:8090/signin/x")
    monkeypatch.setattr(start, "_open", lambda url: done.append("opened") or True)
    monkeypatch.setattr(start, "start", lambda *a: done.append("started") or 0)
    monkeypatch.setattr(start.runtime, "image_id", lambda name: image)
    assert start.open_app(None, "") == code and done == did


def _icon(tmp_path, *args, admin="", terminal=True):
    """packaging/linux/browsie with a fake Browsie and a fake terminal that says what it was asked to run."""
    box = tmp_path / "bin"
    box.mkdir()
    for tool in ("sh", "id", "cat", "dirname"):
        (box / tool).symlink_to(shutil.which(tool))
    if terminal:
        (box / "konsole").write_text('#!/bin/sh\necho "window: $*"\n')
        (box / "konsole").chmod(0o755)
    if admin:
        a = tmp_path / "browsie/bin/admin"
        a.parent.mkdir(parents=True)
        a.write_text(f"#!/bin/sh\necho \"admin $*\" >> {tmp_path}/said\n{admin}\n")
        a.chmod(0o755)
    script = runtime.CODE / "packaging/linux/browsie"
    p = subprocess.run([str(script), *args], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                       env={"PATH": str(box), "HOME": str(tmp_path), "BROWSIE_SHARE": str(tmp_path)})
    said = tmp_path / "said"
    return p.returncode, p.stdout, said.read_text() if said.exists() else ""


@pytest.mark.skipif(os.name != "posix" or os.getuid() == 0, reason="as a normal user")
def test_the_linux_icon_shows_a_window_only_when_there_is_something_to_read(tmp_path):
    for n, (admin, code, window, said) in enumerate([("", 0, True, ""), ("exit 0", 0, False, "admin open\n"), ("exit 3", 0, True, "admin open\n")]):
        (tmp_path / str(n)).mkdir()
        rc, out, did = _icon(tmp_path / str(n), admin=admin)
        assert (rc, "window: -e" in out and "--setup" in out, did) == (code, window, said), n
    (tmp_path / "z").mkdir()
    assert _icon(tmp_path / "z", "doctor", "--json", admin="exit 4")[::2] == (4, "admin doctor --json\n")


# --- the sample ---

def test_one_sample_at_a_time_and_it_needs_no_agent(tmpdb):
    first = sample.ask(tmpdb)
    assert not first["existing"] and sample.ask(tmpdb) == {"id": first["id"], "existing": True}
    t = tmpdb.execute("select * from tasks where id=?", (first["id"],)).fetchone()
    assert (t["identity"], t["launch"], t["launch_engine"]) == (service.EPHEMERAL, "demandee", "sample")
    tmpdb.execute("update tasks set status='termine', launch='finie' where id=?", (first["id"],))
    assert not sample.ask(tmpdb)["existing"]


def test_a_sample_that_failed_starts_again_as_the_sample(tmpdb):
    tid = sample.ask(tmpdb)["id"]
    for again in (lambda: sample.ask(tmpdb), lambda: service.request_launch(tmpdb, tid, "sonnet")):
        tmpdb.execute("update tasks set launch='erreur' where id=?", (tid,))
        again()
        t = tmpdb.execute("select launch, launch_engine from tasks where id=?", (tid,)).fetchone()
        assert tuple(t) == ("demandee", "sample")


def test_the_sample_is_a_script_not_a_choice_of_ai(tmpdb):
    assert launcher.engine_entry("sample")["harness"] == "sample"
    assert "sample" not in launcher.ENGINES


def test_a_step_of_the_sample_shows_its_page(tmpdb, monkeypatch):
    from browsie import app as webapp, media
    monkeypatch.setattr(sample, "_wait", lambda c, css, s=0: "oid")
    monkeypatch.setattr(media, "_mouse_click", lambda *a: None)

    class Page:
        def call(self, method, **k):
            return {"data": "aGk="} if "Screenshot" in method else {"result": {"value": "https://www.saucedemo.com/cart.html"}}
    tid = sample.ask(tmpdb)["id"]
    sample._step(tmpdb, Page(), tid, ("Start", {"#a": "x"}, ["#b"], "#c"), sample.time.monotonic())
    kept = json.loads(tmpdb.execute("select message from events where kind='jev'").fetchone()[0])
    assert webapp.SHOT.match(kept["shot"]) and (db.db_path().parent / "shots" / str(tid) / kept["shot"]).read_bytes() == b"hi"


def test_the_sample_waits_for_a_browser_slow_to_start(tmpdb, monkeypatch):
    """An emulated Mac: Chrome took longer than the usual 90 s, and the sample went on without it."""
    waited = []

    class Lock:
        def close(self):
            pass

    def browser(port, **kw):
        assert waited == [(9301, sample.START_S)]
        raise OSError("stop here")
    tid = sample.ask(tmpdb)["id"]
    monkeypatch.setattr(cli, "_prepare", lambda con, t, urls, mode: ({}, {"name": "x", "cdp_port": 9301}, Lock()))
    monkeypatch.setattr(service, "wait_ready", lambda port, timeout=90: waited.append((port, timeout)) or True)
    monkeypatch.setattr(sample, "CDP", browser)
    monkeypatch.setattr(cli, "set_status", lambda *a: None)
    assert "stop here" in sample.run(tid) and sample.START_S > 90


@pytest.mark.parametrize("url, gives_up_after", [("chrome-error://chromewebdata/", 20), ("https://www.saucedemo.com/", sample.LOAD_S)])
def test_without_internet_the_sample_does_not_wait_as_long_as_for_a_slow_page(monkeypatch, url, gives_up_after):
    clock = [0.0]
    monkeypatch.setattr(sample.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(sample.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))

    class Page:
        def call(self, method, expression="", **kw):
            return {"result": {"value": url} if "href" in expression else {"value": "503 | Down"} if "title" in expression else {}}
    with pytest.raises(sample.Unreachable, match="the page shows: “503 | Down”"):
        sample._wait(Page(), "#user-name")
    assert abs(clock[0] - gives_up_after) < 1


def _waiting_sample(con):
    tid = sample.ask(con)["id"]
    con.execute("update tasks set status='a_valider', launch='finie', final_click='Finish', result='One backpack' where id=?", (tid,))
    con.commit()
    return tid


@pytest.mark.parametrize("way", ["skip", "cannot"])
def test_skip_and_cannot_end_the_sample_and_never_run_it_again(tmpdb, way):
    from browsie import human
    tid = _waiting_sample(tmpdb)
    said = human.ignore(tmpdb, tid, "the back-office") if way == "skip" else \
        human.send_back(tmpdb, tid, "The button does not work", "the take-over page", cant=True)
    t = tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    assert (t["wish"], t["launch"], t["followup"] or "") == ("stop", "finie", "")
    assert t["result"] == said and "no order was placed" in said and "AI" not in said
    assert not tmpdb.execute("select 1 from events where task_id=? and kind='consigne'", (tid,)).fetchone()


def test_the_sample_offers_done_or_skip_and_no_ai_to_hand_back_to(tmpdb):
    from browsie import human
    tid = _waiting_sample(tmpdb)
    act = human.actions(tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone())
    assert act["done"] and act["skip"] and not act["back"]
    assert "AI" not in act["todo"] + act["confirm"] + act["skip_confirm"]


def test_the_sample_takes_no_instruction(tmpdb):
    with pytest.raises(service.Refused, match="fixed script"):
        service.request_followup(tmpdb, _waiting_sample(tmpdb), "and buy two")


def test_samples_asked_for_at_the_same_moment_are_one(tmpdb):
    import threading
    got = []

    def ask():
        con = db.connect()
        got.append(sample.ask(con)["id"])
        con.close()
    ts = [threading.Thread(target=ask) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(got) == 6 and len(set(got)) == 1


# --- a site nobody signed in to yet ---

def _state(con, name="p"):
    return {a["site"]: a["state"] for a in next(p for p in service.list_profiles(con) if p["name"] == name)["account_status"]}


def test_a_site_never_signed_in_to_is_not_logged_out(tmpdb):
    service.create_profile(tmpdb, "p")
    service.set_accounts(tmpdb, "p", ["linkedin.com", "stripe.com"])
    assert _state(tmpdb) == {"linkedin.com": "new", "stripe.com": "new"}
    r = service.reconnect_profile(tmpdb, "p", "linkedin.com")
    assert tmpdb.execute("select goal from tasks where id=?", (r["id"],)).fetchone()[0] == "Sign in to linkedin.com"
    service.note_signed(tmpdb, "p", ["linkedin.com"])
    tmpdb.commit()
    assert _state(tmpdb)["linkedin.com"] == "lost"   # it was signed in once: now the session is gone


def test_a_site_we_cannot_recognise_is_unchecked_once_visited(tmpdb, monkeypatch):
    service.create_profile(tmpdb, "p")
    service.set_accounts(tmpdb, "p", ["linkedin.com", "myforum.org", "other.org"])
    monkeypatch.setattr(service, "_site_cookies", lambda port: [{"domain": ".myforum.org", "name": "sid"}, {"domain": ".linkedin.com", "name": "lang"}])
    service.note_signed(tmpdb, "p", service.visited_unknown(tmpdb, "p", 1))
    assert _state(tmpdb) == {"linkedin.com": "new", "myforum.org": "unchecked", "other.org": "new"}


def test_a_profile_from_before_keeps_its_states(tmpdb):
    service.create_profile(tmpdb, "p")
    service.set_accounts(tmpdb, "p", ["linkedin.com"])
    tmpdb.execute("update identities set signed=null")
    service.note_signed(tmpdb, "p", ["x.com"])
    assert _state(tmpdb) == {"linkedin.com": "lost"}


# --- the AI ---

def test_the_ai_that_does_the_tasks_also_reads_them(monkeypatch, tmp_path):
    monkeypatch.undo()   # the real config(), not the tests' « no reader »
    from browsie import orchestrator
    config = tmp_path / "config.toml"
    config.write_text('[use]\nrun = "sonnet"\n')
    monkeypatch.setenv("BROWSIE_CONFIG", str(config))
    monkeypatch.setattr(runtime, "ENV_FILE", tmp_path / "no.env")
    for k in ("ORCHESTRATOR_HARNESS", "ORCHESTRATOR_MODEL", "LAUNCH_ENGINES", "LOCAL_ONLY"):
        monkeypatch.delenv(k, raising=False)
    h, m = orchestrator.config()
    assert h == "claude" and "sonnet" in m
    config.write_text("")
    with pytest.raises(service.Refused):
        orchestrator.config()


def test_an_ai_installed_with_its_own_script_is_found_by_the_background_service(monkeypatch, tmp_path):
    (tmp_path / ".opencode" / "bin").mkdir(parents=True)
    monkeypatch.setattr(launcher.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("PATH", "/usr/bin")
    launcher.widen_path()
    assert os.environ["PATH"].split(":")[0] == "/usr/bin" and str(tmp_path / ".opencode/bin") in os.environ["PATH"]
    launcher.widen_path()
    assert os.environ["PATH"].count(".opencode") == 1


def test_the_first_screen_speaks_plainly():
    ui = (Path(launcher.__file__).parent / "static" / "ui.js").read_text()
    first = ui[ui.index("const EXAMPLES"):ui.index("// ---------- SCREEN 3")]
    for jargon in ("harness,", "provider,", "CLI", "Folder tag", "profile"):
        assert jargon not in re.sub(r"\bstate\.profiles\b|profileMood|\bl\.profile\b", "", first)
    page = (Path(launcher.__file__).parent / "page.html").read_text()
    assert "Folder tag" not in page and "nc-folder" not in page + ui


def test_skip_on_a_task_that_is_only_a_sign_in_ends_it(tmpdb, monkeypatch):
    """#25: nothing was launched behind it, and the page said « Working... » for ever."""
    from browsie import human
    service.create_profile(tmpdb, "p")
    tid = service.reconnect_profile(tmpdb, "p", "example.com")["id"]
    assert "Not signed in to example.com" in human.ignore(tmpdb, tid, "the back-office")
    assert tmpdb.execute("select wish, launch from tasks where id=?", (tid,)).fetchone()[:] == ("stop", "")
    monkeypatch.setattr("browsie.reconciler.reconcile_once", lambda: None)
    launcher.wishes(tmpdb)
    t = tmpdb.execute("select status, wish, result from tasks where id=?", (tid,)).fetchone()
    assert tuple(t) == ("annulee", "", "You did not sign in to example.com.")


def test_a_new_podman_install_uses_no_pod_and_an_old_one_keeps_its_own(monkeypatch):
    monkeypatch.setattr(runtime, "compose_cmd", lambda: ["/venv/bin/podman-compose"])
    for code, want in ((1, ("--in-pod=false",)), (0, ())):
        runtime.pod_args.cache_clear()
        monkeypatch.setattr(runtime.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, code))
        assert runtime.pod_args() == want
    runtime.pod_args.cache_clear()
    monkeypatch.setattr(runtime, "compose_cmd", lambda: ["docker", "compose"])
    assert runtime.pod_args() == ()
    runtime.pod_args.cache_clear()


def test_under_docker_chrome_keeps_its_sandbox_without_more_rights(tmpdb, monkeypatch):
    service.create_profile(tmpdb, "p")
    monkeypatch.setattr(runtime, "engine", lambda: "docker")
    runtime.ComposeDriver().regenerate(tmpdb)
    text = runtime.WORKERS_FILE.read_text()
    path = text.split("seccomp=")[1].split('"')[0]
    allowed = {n for rule in json.loads(Path(path).read_text())["syscalls"] if rule["action"] == "SCMP_ACT_ALLOW"
               and not rule.get("includes", {}).get("caps") for n in rule["names"]}
    assert {"clone", "unshare"} <= allowed
    assert "SYS_ADMIN" not in text and "privileged" not in text and "userns_mode" not in text


# --- Windows, through WSL ---

@pytest.fixture
def opened(monkeypatch):
    calls = []
    monkeypatch.setattr(start.subprocess, "Popen", lambda cmd, **kw: calls.append(("left", cmd)))
    monkeypatch.setattr(start.subprocess, "run", lambda cmd, **kw: calls.append(("waited for", cmd)))
    for k in ("SSH_CONNECTION", "DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(k, raising=False)
    return calls


@pytest.mark.parametrize("release, wsl", [("6.6.114.1-microsoft-standard-WSL2", True), ("7.3.10-200.fc44.x86_64", False)])
def test_wsl_is_told_from_the_kernel(monkeypatch, release, wsl):
    monkeypatch.setattr(runtime.os, "uname", lambda: type("U", (), {"release": release})())
    assert runtime.in_wsl() is wsl


def test_in_wsl_the_app_opens_in_the_windows_browser(monkeypatch, opened):
    monkeypatch.setattr(runtime, "in_wsl", lambda: True)
    monkeypatch.setattr(start.shutil, "which", lambda name: None)   # Windows' folders are not in the PATH
    monkeypatch.setenv("DISPLAY", ":0")   # WSLg sets it: no Linux browser is there for xdg-open
    assert start._open("http://127.0.0.1:8090/signin/x") is True
    # waited for: WSL drops the call when `admin start` ends before Windows took it, and nothing opened
    assert opened == [("waited for", ["/mnt/c/Windows/explorer.exe", "http://127.0.0.1:8090/signin/x"])]


def test_windows_programs_turned_off_in_wsl_leave_the_link_on_screen(monkeypatch, opened):
    monkeypatch.setattr(runtime, "in_wsl", lambda: True)

    def refused(*a, **kw):
        raise OSError(8, "Exec format error")
    monkeypatch.setattr(start.subprocess, "run", refused)
    assert start._open("http://127.0.0.1:8090") is False


def test_nothing_opens_over_ssh_or_without_a_screen(monkeypatch, opened):
    monkeypatch.setattr(runtime, "in_wsl", lambda: False)
    assert start._open("http://x") is False
    monkeypatch.setattr(runtime, "in_wsl", lambda: True)
    monkeypatch.setenv("SSH_CONNECTION", "1 2 3 4")
    assert start._open("http://x") is False and opened == []


def test_an_ai_installed_in_windows_only_is_not_taken_for_one_that_runs_here(monkeypatch):
    windows = "/mnt/c/Users/me/AppData/Roaming/npm"
    monkeypatch.setenv("PATH", f"/usr/bin:/mnt/data/bin:{windows}")   # /mnt/data: a Linux disk, kept
    monkeypatch.setattr(runtime, "in_wsl", lambda: False)
    cli.without_windows_programs()
    assert windows in os.environ["PATH"]
    monkeypatch.setattr(runtime, "in_wsl", lambda: True)
    cli.without_windows_programs()
    assert os.environ["PATH"] == "/usr/bin:/mnt/data/bin"


def test_the_windows_installer_is_ascii():
    """Windows PowerShell 5.1 reads a file without a BOM in the machine's old code page: one accent breaks a string."""
    (Path(__file__).resolve().parents[2] / "install.ps1").read_bytes().decode("ascii")


# --- a Mac, through a Linux virtual machine; ARM computers ---

def test_on_a_mac_the_link_is_left_for_the_script_that_opens_it(monkeypatch, opened, tmp_path):
    monkeypatch.setenv("SSH_CONNECTION", "1 2 3 4")   # the virtual machine is reached that way
    monkeypatch.setenv("BROWSIE_OPEN_TO", str(tmp_path / "link"))
    assert start._open("http://127.0.0.1:8090/signin/x") is True
    assert (tmp_path / "link").read_text() == "http://127.0.0.1:8090/signin/x" and opened == []


@pytest.mark.parametrize("machine, base", [("aarch64", "3.1.6"), ("arm64", "3.1.6"), ("x86_64", None)])
def test_an_arm_computer_builds_on_a_base_that_has_an_arm_image(monkeypatch, machine, base):
    built = []
    monkeypatch.setattr(runtime.os, "uname", lambda: type("U", (), {"machine": machine, "release": "6"})())
    monkeypatch.setattr(runtime, "engine", lambda: "podman")
    monkeypatch.setattr(runtime.subprocess, "Popen", lambda cmd, **kw: built.append(cmd))
    runtime.build_worker()
    assert [a for a in built[0] if a.startswith("NEKO=")] == ([f"NEKO={base}"] if base else [])


@pytest.mark.parametrize("mac", [True, False])
def test_the_app_knows_it_is_on_a_mac(monkeypatch, mac):
    monkeypatch.delenv("BROWSIE_ON", raising=False)
    monkeypatch.setattr(runtime, "in_mac_vm", lambda: mac)
    monkeypatch.setattr(runtime, "engine", lambda: "podman")
    runtime.compose_files(workers=False)
    assert (os.environ.pop("BROWSIE_ON", "") == "mac") is mac
    assert "BROWSIE_ON: ${BROWSIE_ON:-}" in (runtime.CODE / "compose.yaml").read_text()


@pytest.mark.parametrize("uv, added", [("/opt/my tools/uv", ":/opt/my tools"), ("/usr/bin/uv", ""), (str(Path.home() / ".local/bin/uv"), ""),
                                       (str(Path.home() / ".cargo/bin/uv"), ""), (None, "")])
def test_the_background_service_finds_uv_where_it_is(monkeypatch, uv, added):
    monkeypatch.delenv("UV", raising=False)
    if uv:
        monkeypatch.setenv("UV", uv)
    line = f"PATH=%h/.local/bin:/usr/local/bin:/usr/bin:/bin{added}"
    assert (f'Environment="{line}"\n' if added else f"Environment={line}\n") in cli.reconciler_unit()


@pytest.mark.parametrize("said, kept", [("fr_FR", "fr-FR"), ("fr-FR", "fr-FR"), ("nl_NL@rg=bezzzz", "nl-NL"), ("zh-Hans_CN", None), ("", None)])
def test_a_first_start_keeps_the_language_of_the_mac_or_windows_around_it(env_file, monkeypatch, said, kept):
    monkeypatch.setenv("BROWSIE_LANG", said)
    start.ensure_password()
    lines = [x for x in env_file.read_text().splitlines() if x.startswith("BROWSER_LANG=")]
    assert lines == ([f"BROWSER_LANG={kept}"] if kept else [])
    before = env_file.read_text()
    monkeypatch.setenv("BROWSIE_LANG", "de_DE")
    start.ensure_password()
    assert env_file.read_text() == before


def test_a_site_signed_in_by_hand_joins_the_sites_of_the_agent(tmpdb):
    """Trial, 31/12/2026: signed in to a site no cookie can tell, « The sites you sign in to show up here » stayed empty."""
    from browsie import human
    service.ensure_default(tmpdb)
    for _ in range(2):
        tid = service.add_task(tmpdb, "browsie", "my invoice", quiet=True)
        tmpdb.execute("update tasks set status='login', detail='on https://www.northbay.test/x' where id=?", (tid,))
        tmpdb.commit()
        human.step_done(tmpdb, tid, "the back-office")
    p, = [p for p in service.list_profiles(tmpdb) if p["name"] == "browsie"]
    assert p["accounts"] == ["northbay.test"] and p["account_status"][0]["state"] == "unchecked"
    assert service.set_accounts(tmpdb, "browsie", []) == []   # and it can be removed
