"""`admin start`: from a fresh clone to an open app in one command, and safe to run again. It makes what is missing (the
password, the browser image, the background service), starts the app and prints a link that opens it signed in."""
import contextlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import runtime, signin, verbs
from .runtime import BACKOFFICE_PORT, CODE, DATA, ENV_FILE, HOME, WORKER_IMAGE

NOT_READY = 3   # `admin open` before the first setup is finished
STEP = re.compile(r"^STEP (\d+)/(\d+)|\[\s*(\d+)/(\d+)\]")   # podman's build output | BuildKit's


def say(text: str) -> None:
    print(text, flush=True)


def _admin() -> str:
    """The command as the user types it: on a Mac, the one install.sh leaves outside the virtual machine."""
    return os.environ.get("BROWSIE_ADMIN") or str(CODE / "bin" / "admin")


def _auth_off() -> bool:
    return os.environ.get("BACKOFFICE_AUTH", "").strip().lower() in ("off", "none", "0", "false", "no")


def ensure_password() -> bool:
    """`.env` with a password of its own (mode 600), made from .env.example when missing. A password already chosen is never
    touched. True when one was made."""
    if not ENV_FILE.exists():
        text = (CODE / ".env.example").read_text(encoding="utf-8")
        said = (os.environ.get("BROWSIE_LANG") or "").split("@")[0].replace("_", "-")
        if runtime.LANG_RX.fullmatch(said):   # the Mac's or Windows' language: the Linux inside only knows English
            text = text.rstrip("\n") + f"\nBROWSER_LANG={said}\n"
    else:
        text = ENV_FILE.read_text(encoding="utf-8")
    runtime.load_env()
    if _auth_off() or os.environ.get("BACKOFFICE_PASSWORD") not in (None, "", "change-me"):
        if not ENV_FILE.exists():
            _write_env(text)
        return False
    password = secrets.token_urlsafe(12)
    line, n = f"BACKOFFICE_PASSWORD={password}", 0
    text, n = re.subn(r"^BACKOFFICE_PASSWORD=.*$", line, text, flags=re.M)
    _write_env(text if n else text.rstrip("\n") + f"\n{line}\n")
    os.environ["BACKOFFICE_PASSWORD"] = password
    return True


def _write_env(text: str) -> None:
    tmp = ENV_FILE.with_name(f".env.{os.getpid()}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, ENV_FILE)


def engine_problem() -> str:
    """Why the containers cannot run on this account, with the way out; '' when they can."""
    if os.getuid() == 0:
        return "Run this as your normal user, not as root: the browsers belong to your account."
    try:
        engine = runtime.engine()
    except SystemExit as exc:
        return str(exc)
    p = subprocess.run([engine, "info"], capture_output=True, text=True)
    if p.returncode == 0:
        if engine == "docker" and subprocess.run(["docker", "compose", "version"], capture_output=True).returncode:
            return "Docker is here without its compose plugin: install it (docker-compose-v2 or docker-compose-plugin), then start again."
        return ""
    said = (p.stderr or p.stdout).strip()
    if engine == "docker" and "permission denied" in said.lower():
        return ("Your account may not use Docker yet. Run:\n  sudo usermod -aG docker $USER\n"
                "then restart this computer and start again.")
    return f"{engine} does not answer: {said[-300:]}"


def port_problem() -> str:
    """Another program on the app's port."""
    ours = subprocess.run([runtime.engine(), "ps", "-q", *runtime.project_filter("backoffice")], capture_output=True, text=True).stdout.strip()
    if ours or not runtime.DRIVERS["compose"].reachable([BACKOFFICE_PORT]):
        return ""
    return (f"Port {BACKOFFICE_PORT} is already used by another program. Pick another one, for example:\n"
            f"  echo BACKOFFICE_PORT={BACKOFFICE_PORT + 100} >> {HOME / 'instance.env'}\nthen start again.")


def _took(since: float) -> str:
    s = round(time.monotonic() - since)
    return f"{s // 60} min {s % 60:02d} s" if s >= 60 else f"{s} s"


def follow(proc: subprocess.Popen, log, label: str) -> int:
    """Wait for a build, saying where it is: on one line that changes in a terminal, one line per step elsewhere."""
    import threading
    since, seen, live = time.monotonic(), [""], sys.stdout.isatty()

    def read() -> None:
        for line in proc.stdout:
            log.write(line)
            log.flush()
            m = STEP.search(line)
            if m:
                n, of = int(m[1] or m[3]), int(m[2] or m[4])
                step = "downloading" if n == 1 else f"step {n} of {of}"
                if step != seen[0]:
                    seen[0] = step
                    if not live:
                        say(f"  {label}: {step}, {_took(since)}")
    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    beat = time.monotonic()
    while reader.is_alive():
        if live:
            print(f"\r\033[K  {label}: {seen[0] or 'downloading'}, {_took(since)}", end="", flush=True)
        elif time.monotonic() - beat > 60:
            say(f"  {label}: still {seen[0] or 'downloading'}, {_took(since)}")
        if time.monotonic() - beat > 60:
            beat = time.monotonic()
        reader.join(1)
    rc = proc.wait()
    if live:
        print("\r\033[K", end="")
    if rc == 0:
        say(f"  {label}: ready, {_took(since)}")
    return rc


def _linger() -> str:
    """Keep the service after logout; the command to type when this account may not decide that alone."""
    who = os.environ.get("USER") or str(os.getuid())
    if not shutil.which("loginctl"):
        return ""
    if "yes" in subprocess.run(["loginctl", "show-user", who, "-p", "Linger"], capture_output=True, text=True).stdout:
        return ""
    if subprocess.run(["loginctl", "enable-linger"], capture_output=True, stdin=subprocess.DEVNULL).returncode == 0:
        return ""
    return f"sudo loginctl enable-linger {who}"


def wait_app(seconds: float = 60) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{BACKOFFICE_PORT}/", timeout=3).close()
            return True
        except urllib.error.HTTPError as exc:
            if exc.code == 401:   # it asks for the password: it is up
                return True
        except OSError:
            pass
        time.sleep(0.5)
    return False


def _open(url: str) -> bool:
    """Open it in the browser of whoever sits here (never over ssh)."""
    if os.environ.get("BROWSIE_OPEN_TO"):   # install.sh on a Mac: this Linux has no browser, the script opens the link there
        Path(os.environ["BROWSIE_OPEN_TO"]).write_text(url)
        return True
    if os.environ.get("SSH_CONNECTION"):
        return False
    if runtime.in_wsl():   # the browser is Windows' own; its folder is not always in the PATH
        opener = shutil.which("explorer.exe") or "/mnt/c/Windows/explorer.exe"
    elif os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        opener = shutil.which("xdg-open")
    else:
        opener = None
    if not opener:
        return False
    quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    try:
        if runtime.in_wsl():   # waited for (it answers at once): WSL drops the call when the command that made it ends first
            subprocess.run([opener, url], timeout=15, **quiet)
        else:
            subprocess.Popen([opener, url], start_new_session=True, **quiet)
    except (OSError, subprocess.TimeoutExpired):   # Windows programs turned off in this WSL: the link is on screen
        return False
    return True


def _link() -> str:
    from .service import backoffice_base, public_base
    base = f"http://127.0.0.1:{BACKOFFICE_PORT}" if "127.0.0.1" in public_base() else backoffice_base()
    return base if _auth_off() else f"{base}/signin/{signin.make(DATA)}"


def open_app(serve, unit: str) -> int:
    """`admin open`, what an icon runs (packaging/), with nobody to read what it says: the app, signed in, at once when it runs.
    Else it is started, but never set up from here: NOT_READY sends the icon to a window that shows the download, or what is wrong."""
    runtime.load_env()
    # before the app itself: it already answers while the browser downloads, and a setup cut there must go on at the next click
    if runtime.image_id(WORKER_IMAGE) is None or port_problem():
        return NOT_READY
    if wait_app(1):
        return 0 if _open(_link()) else 1
    return start(serve, unit)


def start(serve, unit: str, show: bool = True) -> int:
    """`serve(log)` builds and starts the back-office container (cli.serve), `unit` is the service's text."""
    why = engine_problem() or port_problem()
    if why:
        say(why)
        return 1
    since = time.monotonic()
    made = ensure_password()
    DATA.mkdir(parents=True, exist_ok=True)
    path = DATA / "start.log"
    with open(path, "w", encoding="utf-8") as log:
        fresh = runtime.image_id(WORKER_IMAGE) is None
        browser = None
        if fresh:
            say("First start: Browsie downloads its browser (about 2.4 GB). It usually takes 5 to 10 minutes, only this once.")
            browser = runtime.build_worker(stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        say("Starting the app...")
        rc = serve(log)   # while the browser downloads
        if rc:
            if browser:
                browser.terminate()
            return _failed("The app did not start", path)
        if browser and follow(browser, log, "Browser"):
            return _failed("The browser could not be prepared", path)
        with contextlib.redirect_stdout(log):
            service = verbs.install(unit, True)
    manual = service != 0
    if not wait_app():
        return _failed("The app does not answer", path)
    keep = "" if manual else _linger()
    url = _link()
    say(f"\nBrowsie is ready ({_took(since)}).\n")
    say(f"  Open it: {url}")
    if not _auth_off():
        say(f"  This link signs you in once, for {signin.MINUTES} minutes. Need another: {_admin()} start")
    if made:
        say("  To see your password: ~/.browsie/linux grep BACKOFFICE_PASSWORD " + str(ENV_FILE) if runtime.in_mac_vm() else
            f"  Your password is in {ENV_FILE} (BACKOFFICE_PASSWORD).")
    if manual:
        say(f"\nThis system has no background services for your account. Keep this running in a terminal:\n  {_admin()} daemon run")
    if keep:
        say(f"\nTo keep Browsie running after you log out:\n  {keep}")
    if os.environ.get("SSH_CONNECTION") and "127.0.0.1" in url:
        say(f"\nOn another computer? Forward the port first: ssh -L {BACKOFFICE_PORT}:127.0.0.1:{BACKOFFICE_PORT} this-machine")
    if show:
        _open(url)
    return 0


def _failed(what: str, log) -> int:
    lines = [ln for ln in log.read_text(errors="replace").splitlines() if ln.strip()]
    say(f"\n{what}. The last lines of {log}:\n")
    say("\n".join("  " + ln[:200] for ln in lines[-8:]))
    say(f"\nStarting again picks up where it stopped: {_admin()} start")
    return 1
