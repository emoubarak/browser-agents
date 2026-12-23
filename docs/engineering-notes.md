# Engineering notes: four bugs, from symptom to test

How problems get fixed here: reproduce, measure the cause, fix it where it starts, then keep a test that fails without
the fix. Four cases from November 2026.

## A podman exec that failed on a running container

**Symptom.** Every `podman exec` on a running worker ended with "unable to find user root". The container itself kept
running, so the image looked broken.

**Cause, measured.** A podman started with another `XDG_DATA_HOME` (two test runs carried one) has its own storage but
shares the run folder `/run/user/UID/containers`. Its first mount rewrites `overlay-layers/mountpoints.json` and drops
the layers it does not know. The real storage then believes its containers are unmounted: the next exec mounts one,
unmounts it, and the host loses its only mount, leaving an empty `merged` folder with no `/etc/passwd`. Reproduced on
throwaway containers in an isolated storage: exec passes, a second storage starts a container, the first exec passes,
the next one fails. `podman unshare podman mount NAME` restores it without a restart.

**Fix.** `admin doctor` names the containers whose mount is lost, with that command, and the containers of the
instance running in another storage, with the command that removes them (`browser_agents/doctor.py`).
`docs/deploy.md` describes the trap. **Test:** `tests/test_doctor.py`.

## Parallel reads that counted blank pages as read

**Symptom.** Reading 526 Google Maps pages over 50 parallel browser contexts, 12 % to 90 % of the pages came back with
no text, no error and no hand-off, and were counted as read.

**Cause, measured.** Three separate causes in `bin/browser-attach`: the text was read right after a consent click,
before the page had drawn; a CDP evaluation that timed out under load (50 contexts, one daemon) became an empty string;
a navigation that timed out was never tried again.

**Fix.** A page counts as read once it has text (20 s at most), a consent click waits for the new document, CDP calls
under load wait longer, and a blank page is loaded again (same context, then another exit IP, `EMPTY_RETRIES`). What
stays blank or holds only a skeleton (under `MIN_TEXT_CHARS`) is reported as `empty`, never cached, and the number of
parallel contexts drops while pages come back blank. **Tests:** `tests/test_empty_pages.py` (37 cases).

## A page that tries to take over the agent

**Symptom.** Any page an agent reads can carry instructions. Claude Code runs were sandboxed; opencode and pi runs, at
the time, were not.

**Cause.** The rules lived in each harness's own configuration, and two harnesses had none.

**Fix.** One check on the host for every harness: `bash_guard.py --check` vets each command (one plain `bin/admin`
command, no shell chaining, no denied subcommand), a guard plugin for opencode, an extension for pi and a hook for
Antigravity mark the commands they checked, and `admin` refuses any command that carries no mark. A task with allowed
sites stays on them. **Tests:** `tests/test_agent_guard.py`, `tests/test_bash_guard.py`.

## Tasks that stayed "running" for days

**Symptom.** Four tasks had shown "running" for three to four days.

**Cause.** The reconciler stopped each task's browser copy after 6 hours idle, and nothing moved the task itself.

**Fix.** A task nobody drives ends in failure after a day without activity, with the reason, its copy released and
the phone told (`orphans.STALE_END`). A task waiting for a human is never ended. **Tests:** `tests/test_orphans.py`.
