"""`admin doctor`: the browser links' exposure on the tailnet."""
import json

from browser_agents import doctor


def test_a_range_not_fully_exposed_is_flagged_with_the_command(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE", "http://host.tailnet.ts.net")
    monkeypatch.setattr(doctor.shutil, "which", lambda c: "/usr/bin/" + c)
    monkeypatch.setattr(doctor, "sh", lambda *c: json.dumps({"TCP": {"6301": {}, "7301": {}}}))
    doctor.RESULTS.clear()
    doctor.check_exposure()
    level, what, hint = doctor.RESULTS[-1]
    assert level == "WARN" and "2/200" in what and "tailscale serve --bg --tcp=$p" in hint


def test_links_on_loopback_need_no_exposure(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE", "http://127.0.0.1")
    doctor.RESULTS.clear()
    doctor.check_exposure()
    assert doctor.RESULTS[-1][0] == "OK"


def test_a_bare_public_base_fails_when_telegram_is_on(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("")
    env.chmod(0o600)
    monkeypatch.setattr(doctor, "ENV_FILE", env)
    monkeypatch.setattr(doctor, "load_env", lambda: None)
    for k, v in (("TELEGRAM_BOT_TOKEN", "t"), ("TELEGRAM_CHAT_ID", "1"), ("BACKOFFICE_PASSWORD", "p")):
        monkeypatch.setenv(k, v)
    found = {}
    for base in ("http://box", "http://box.tail.ts.net"):
        monkeypatch.setenv("PUBLIC_BASE", base)
        doctor.RESULTS.clear()
        doctor.check_secrets()
        found[base] = next(r[0] for r in doctor.RESULTS if "PUBLIC_BASE" in r[1])
    assert found == {"http://box": "FAIL", "http://box.tail.ts.net": "OK"}


def test_media_port_missing_names_the_command():
    msg = doctor.unexposed_hint(6311, {"6311"})
    assert "tailscale serve --bg --tcp=7311 tcp://127.0.0.1:7311" in msg and "--https" not in msg


def test_all_served_or_unknown_says_nothing():
    assert doctor.unexposed_hint(6311, {"6311", "7311"}) == ""
    assert doctor.unexposed_hint(6311, None) == ""


# ---- #10: Brave and Chrome force https on every *.ts.net link, so an http://…ts.net PUBLIC_BASE is dead -------

def _tailnet(monkeypatch, base, status):
    """check_public_base with a fake `tailscale serve status` answering `status`."""
    monkeypatch.setenv("PUBLIC_BASE", base)
    monkeypatch.setattr(doctor, "load_env", lambda: None)
    monkeypatch.setattr(doctor.shutil, "which", lambda c: "/usr/bin/" + c)
    monkeypatch.setattr(doctor, "sh", lambda *c: status)
    doctor.RESULTS.clear()
    doctor.check_public_base()
    return doctor.RESULTS[-1]


def test_an_http_ts_net_base_is_warned_with_the_two_ways_out(monkeypatch):
    tcp = '{"TCP": {"8090": {"TCPForward": "127.0.0.1:8090"}}}'
    level, what, hint = _tailnet(monkeypatch, "http://box.tailnet.ts.net", tcp)
    assert level == "WARN" and "#10" in what and "ERR_SSL_PROTOCOL_ERROR" in hint
    assert "tailscale serve --bg --https=$p" in hint and "http://100.x.y.z" in hint


def test_an_https_base_whose_ports_are_plain_tcp_is_warned(monkeypatch):
    tcp = '{"TCP": {"8090": {"TCPForward": "127.0.0.1:8090"}}}'
    level, what, hint = _tailnet(monkeypatch, "https://box.tailnet.ts.net", tcp)
    assert level == "WARN" and "not served over TLS" in what and "8095" in hint


def test_a_base_the_browser_needs_not_upgrade_is_fine(monkeypatch):
    tls = ('{"TCP": {"8090": {"HTTPS": true}, "8095": {"HTTPS": true}}}')
    for base, status in (("https://box.tailnet.ts.net", tls), ("http://100.101.102.103", ""),
                        ("http://box.tailnet.lan", ""), ("http://127.0.0.1", "")):
        level, what, hint = _tailnet(monkeypatch, base, status)
        assert level == "OK", (base, level, what)


def test_no_tailscale_means_no_scheme_check(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE", "http://box.tailnet.ts.net")
    monkeypatch.setattr(doctor, "load_env", lambda: None)
    monkeypatch.setattr(doctor.shutil, "which", lambda c: None)
    doctor.RESULTS.clear()
    doctor.check_public_base()
    assert doctor.RESULTS[-1][0] == "OK" and "127.0.0.1" not in doctor.RESULTS[-1][1]


# ---- #76: a running worker that podman can no longer exec into -------------------------------------------------------

# What `ps -eo args=` shows for the conmon of a container of this instance, one in this storage and one that a harness
# started with another XDG_DATA_HOME (2026-11-20: tasks 747-749 of an opencode run).
def conmon_line(name, root):
    return (f"/usr/bin/conmon --api-version 1 -c 0a1b -u 0a1b -r /usr/bin/crun -b {root}/overlay-containers/0a1b/userdata "
            f"-p /run/user/1000/containers/overlay-containers/0a1b/userdata/pidfile -n {name} --exit-dir /run/user/1000/libpod/tmp/exits "
            f"--full-attach -s -l journald --log-level warning --exit-command /usr/bin/podman --exit-command-arg --root "
            f"--exit-command-arg {root} --exit-command-arg --runroot --exit-command-arg /run/user/1000/containers "
            f"--exit-command-arg container --exit-command-arg cleanup --exit-command-arg 0a1b")


OWN = "/home/you/.local/share/containers/storage"
OTHER = "/tmp/scratch/ocdata/containers/storage"
PS = "\n".join(["/usr/bin/tmux -L dashboard new-session", conmon_line("browser-agents_backoffice_1", OWN),
                conmon_line("kuma", OTHER), conmon_line("browser-agents_worker-recherche_1", OTHER),
                conmon_line("browser-agents_worker-pro_1", OWN + "/")])


def test_only_the_instances_containers_in_another_storage_are_reported():
    got = doctor.foreign_store_containers(PS, OWN, "browser-agents")
    assert got == [("browser-agents_worker-recherche_1", OTHER)]   # kuma is not ours, the trailing slash is the same store
    assert doctor.foreign_store_containers(PS, OTHER, "browser-agents") == [
        ("browser-agents_backoffice_1", OWN), ("browser-agents_worker-pro_1", OWN + "/")]
    assert doctor.foreign_store_containers("", OWN, "browser-agents") == []


def test_a_stranger_storage_is_flagged_with_the_command_that_removes_it(monkeypatch):
    monkeypatch.setattr(doctor, "engine", lambda: "podman")
    monkeypatch.setattr(doctor, "sh", lambda *c: OWN if c[0] == "podman" else PS)
    monkeypatch.setattr(doctor, "PROJECT", "browser-agents")
    doctor.RESULTS.clear()
    doctor.check_podman_store()
    level, what, hint = doctor.RESULTS[-1]
    assert level == "WARN" and "browser-agents_worker-recherche_1" in what and "#76" in what
    assert "XDG_DATA_HOME=/tmp/scratch/ocdata podman rm -f browser-agents_worker-recherche_1" in hint


def test_one_storage_is_fine_and_an_other_engine_is_left_alone(monkeypatch):
    monkeypatch.setattr(doctor, "engine", lambda: "podman")
    monkeypatch.setattr(doctor, "PROJECT", "browser-agents")
    monkeypatch.setattr(doctor, "sh", lambda *c: OWN if c[0] == "podman" else conmon_line("browser-agents_backoffice_1", OWN))
    doctor.RESULTS.clear()
    doctor.check_podman_store()
    assert doctor.RESULTS[-1][0] == "OK"
    monkeypatch.setattr(doctor, "engine", lambda: "docker")
    doctor.RESULTS.clear()
    doctor.check_podman_store()
    assert doctor.RESULTS == []


def test_the_probe_reads_the_passwd_file_that_exec_needs(tmp_path):
    mounted, empty = tmp_path / "mounted", tmp_path / "empty"
    (mounted / "etc").mkdir(parents=True)
    (mounted / "etc" / "passwd").write_text("root:x:0:0::/root:/bin/sh\n")
    empty.mkdir()
    assert doctor.unmounted_rootfs([str(mounted), str(empty)], prefix=[]) == [str(empty)]   # run here, not in `podman unshare`
    assert doctor.unmounted_rootfs([str(mounted)], prefix=[]) == []
    assert doctor.unmounted_rootfs([], prefix=[]) == []
    assert doctor.unmounted_rootfs([str(empty)], prefix=["false"]) == []   # a probe that cannot run is not an alarm


def container(name, merged, service="worker-recherche"):
    # podman's inspect has no MergedDir: only the UpperDir (`<layer>/diff`) next to the mount (`<layer>/merged`)
    return {"Name": name, "Config": {"Labels": {"com.docker.compose.service": service}},
            "GraphDriver": {"Data": {"UpperDir": merged[:-len("merged")] + "diff", "LowerDir": "/x/diff"}}}


def test_the_mount_is_found_next_to_the_upper_dir_podman_gives():
    assert doctor.merged_dir(container("c", "/s/overlay/ab12/merged")) == "/s/overlay/ab12/merged"
    assert doctor.merged_dir({"GraphDriver": {"Data": {"MergedDir": "/m"}}}) == "/m"   # an engine that gives it
    assert doctor.merged_dir({"GraphDriver": {"Data": {}}}) == "" and doctor.merged_dir({}) == ""


def test_a_running_worker_podman_cannot_exec_into_is_named_with_the_command_that_mounts_it_again(monkeypatch):
    monkeypatch.setattr(doctor, "running_containers", lambda: [container("browser-agents_worker-recherche_1", "/s/a/merged"),
                                                               container("browser-agents_backoffice_1", "/s/b/merged", "backoffice")])
    monkeypatch.setattr(doctor, "unmounted_rootfs", lambda dirs, prefix=None: [d for d in dirs if d == "/s/a/merged"])
    doctor.RESULTS.clear()
    doctor.check_exec_works()
    level, what, hint = doctor.RESULTS[-1]
    assert level == "WARN" and "browser-agents_worker-recherche_1" in what and "backoffice" not in what and "#76" in what
    assert "podman unshare podman mount browser-agents_worker-recherche_1" in hint and "backoffice" not in hint
    monkeypatch.setattr(doctor, "unmounted_rootfs", lambda dirs, prefix=None: [])
    doctor.RESULTS.clear()
    doctor.check_exec_works()
    assert doctor.RESULTS[-1][0] == "OK" and "2" in doctor.RESULTS[-1][1]


def test_a_data_folder_under_a_former_name_is_flagged(tmp_path, monkeypatch):
    """#105: a process of before the rename recreated ~/.local/share/jevadmin on 22/11 at 03:00."""
    assert doctor.legacy_data(tmp_path) == []
    (tmp_path / "jevadmin").mkdir()
    (tmp_path / "browser-agents").mkdir()
    assert doctor.legacy_data(tmp_path) == [tmp_path / "jevadmin"]
    monkeypatch.setattr(doctor, "SHARED", tmp_path / "browser-agents")
    monkeypatch.setattr(doctor, "sh", lambda *c: "")
    doctor.RESULTS.clear()
    doctor.check_instance()
    warn = [r for r in doctor.RESULTS if r[0] == "WARN"]
    assert len(warn) == 1 and "former name" in warn[0][1] and "jevadmin" in warn[0][1] and "#105" in warn[0][2]


def test_the_leaks_check_runs_and_names_a_task_idle_over_a_day(tmpdb, monkeypatch):
    """check_leaks has a local called `orphans`: the import of orphans' constant once shadowed (22/11, the doctor said « could not run »)."""
    import time
    from types import SimpleNamespace
    from browser_agents import orphans
    assert doctor.STALE_END == orphans.STALE_END
    old = time.time() - 3 * 86400
    tmpdb.execute("insert into tasks (identity, goal, status, created_at, updated_at) values ('p', 'g', 'en_cours', ?, ?)", (old, old))
    tmpdb.commit()
    monkeypatch.setattr(doctor, "subprocess", SimpleNamespace(run=lambda *a, **k: SimpleNamespace(stdout='{"stale_daemons": []}')))
    monkeypatch.setitem(doctor.DRIVERS, "compose", SimpleNamespace(states=lambda: []))
    doctor.RESULTS.clear()
    doctor.check_leaks()
    assert not [r for r in doctor.RESULTS if "could not run" in r[1]]
    assert [r for r in doctor.RESULTS if r[0] == "WARN" and "1 task with no activity for over a day: #1 running" in r[1]]


def test_tasks_waiting_or_running_are_not_a_warning(tmpdb, tmp_path, monkeypatch):
    """Tasks in progress are normal work (one with no activity for a day is check_leaks' job)."""
    from browser_agents import service
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set observed='stopped', desired='stopped' where name='pro'")
    tmpdb.execute("insert into tasks (identity, goal, status, created_at, updated_at) values ('pro', 'x', 'en_cours', 0, 0)")
    tmpdb.commit()
    monkeypatch.setattr(doctor, "PROFILES_DIR", tmp_path)
    monkeypatch.setattr(doctor.DRIVERS["compose"], "states", lambda: {})
    doctor.RESULTS.clear()
    doctor.check_profiles()
    line = next(r for r in doctor.RESULTS if "waiting or running" in r[1])
    assert line[0] == "OK" and line[1].startswith("1 task")


def test_a_finished_tasks_leftover_copy_is_not_a_decision(tmpdb, tmp_path, monkeypatch):
    """profiles/pro-t1 on 2026-12-11: a task's copy left behind is removed by the background sweep, not by the user;
    a folder of a profile that no longer exists still is the user's call (it holds logins)."""
    from browser_agents import service
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set observed='stopped', desired='stopped' where name='pro'")
    tmpdb.execute("insert into tasks (identity, goal, status, created_at, updated_at) values ('pro', 'x', 'termine', 0, 0)")
    tmpdb.commit()
    for n in ("pro", "pro-t1", "pro-t99", "old-profile", "ghost-t3"):
        (tmp_path / n).mkdir()
    monkeypatch.setattr(doctor, "PROFILES_DIR", tmp_path)
    monkeypatch.setattr(doctor.DRIVERS["compose"], "states", lambda: {})
    doctor.RESULTS.clear()
    doctor.check_profiles()
    said = {r[1].split()[1].split("/")[1].rstrip(":"): r[0] for r in doctor.RESULTS if r[1].startswith("folder profiles/")}
    assert said == {"pro-t1": "OK", "pro-t99": "OK", "old-profile": "WARN", "ghost-t3": "WARN"}


def test_deleting_a_profile_erases_its_folder_by_default(tmpdb):
    from browser_agents import service
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set observed='stopped', desired='stopped' where name='pro'")
    tmpdb.commit()
    service.delete_profile(tmpdb, "pro")
    assert tuple(tmpdb.execute("select desired, purge from identities").fetchone()) == ("deleted", 1)
