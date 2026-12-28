"""Chrome's « Restore pages? » bubble over Neko (#46, found 2026-11-20 on box): every stop of a worker
container — a requested stop, a wake from a profile's sleep, a reboot — left « Chrome didn't shut down correctly.
Restore pages? » in the top-right corner, although supervisord's SIGINT ends Chrome in code 0 in under a second.
The worker's entrypoint marks the profile as cleanly exited before Chrome starts, and the Chrome command line
never shows the bubble."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENTRYPOINT = ROOT / "worker" / "entrypoint.sh"
BROWSER_CONF = ROOT / "worker" / "browser.conf"

# what Chrome really leaves behind when it is killed rather than closed by itself
CRASHED = {"profile": {"exit_type": "Crashed", "exited_cleanly": False}}


def profile_patch() -> str:
    """The python lines the entrypoint runs as `neko` on the mounted profile folder — taken from the script itself,
    so the test never checks a copy of them."""
    m = re.search(r"python3 - <<'PY'\n(.*?)\nPY\n", ENTRYPOINT.read_text(), re.S)
    assert m, "the entrypoint's profile patch is no longer a PY heredoc"
    return m.group(1)


def patch_profile(tmp_path, prefs, name="content"):
    """Run that patch on a throw-away profile folder, as the entrypoint does on /profile."""
    (tmp_path / "Default").mkdir(parents=True, exist_ok=True)
    (tmp_path / "Default" / "Preferences").write_text(json.dumps(prefs))
    done = subprocess.run([sys.executable, "-c", profile_patch()], check=True, capture_output=True, text=True,
                         env={"PROFILE_DIR": str(tmp_path), "PROFILE_NAME": name})
    return json.loads((tmp_path / "Default" / "Preferences").read_text()), done


def test_a_wake_after_a_sleep_never_carries_the_restore_bubble(tmp_path):
    prefs, _ = patch_profile(tmp_path, CRASHED)
    assert prefs["profile"]["exit_type"] == "Normal" and prefs["profile"]["exited_cleanly"] is True


def test_a_profile_whose_preferences_do_not_exist_is_still_marked_clean(tmp_path):
    prefs, _ = patch_profile(tmp_path, {})
    assert prefs["profile"]["exit_type"] == "Normal" and prefs["profile"]["exited_cleanly"] is True


def test_the_patch_keeps_the_rest_of_the_preferences(tmp_path):
    prefs, _ = patch_profile(tmp_path, {**CRASHED, "session": {"undo_tabs": False}})
    assert prefs["session"] == {"undo_tabs": False}


def test_the_identity_still_gets_its_name_in_the_profile(tmp_path):
    prefs, _ = patch_profile(tmp_path, CRASHED, name="content")
    assert prefs["profile"]["name"] == "content" and prefs["profile"]["using_default_name"] is False
    state = json.loads((tmp_path / "Local State").read_text())
    shown = state["profile"]["info_cache"]["Default"]
    assert shown["name"] == "content" and shown["is_using_default_name"] is False


def test_the_patch_runs_on_the_folder_the_container_mounts(tmp_path):
    entry = ENTRYPOINT.read_text()
    assert 'PROFILE="${PROFILE_DIR:-/profile}"' in entry          # /profile: the folder runtime.py mounts for every worker
    assert 'os.environ.get("PROFILE_DIR", "/profile")' in entry
    assert '"$PROFILE"/SingletonLock' in entry                    # the locks of a hard kill, same folder


def test_chrome_is_told_to_hide_the_crash_restore_bubble_too(tmp_path):
    """The belt: after a SIGKILL (a stop that times out, a reboot) Chrome leaves exit_type « Crashed » itself."""
    conf = BROWSER_CONF.read_text()
    assert "--hide-crash-restore-bubble" in conf
    assert re.search(r"command=/usr/bin/google-chrome.*\n.*--hide-crash-restore-bubble", conf, re.S)
