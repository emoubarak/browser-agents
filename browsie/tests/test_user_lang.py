"""The user's language and the browser screens' passwords: what a new install gets, and what an older one keeps."""

from browsie import db, runtime, service


def _rows(con):
    return {r["name"]: r["lang"] for r in con.execute("select name, lang from identities")}


def test_a_new_install_follows_the_machine_then_the_setting(tmpdb, monkeypatch):
    monkeypatch.setenv("BROWSER_LANG", "")
    for k in ("LC_ALL", "LC_MESSAGES"):
        monkeypatch.delenv(k, raising=False)
    for said, want in (("de_DE.UTF-8", "de-DE"), ("pt_BR", "pt-BR"), ("fr", "fr"), ("C.UTF-8", "en-US"), ("POSIX", "en-US"), ("", "en-US")):
        monkeypatch.setenv("LANG", said)
        assert runtime.user_lang(tmpdb) == want, said
    monkeypatch.setenv("BROWSER_LANG", "es-ES")
    assert runtime.user_lang(tmpdb) == "es-ES"
    monkeypatch.setenv("BROWSER_LANG", 'x", "EVIL=1')   # it ends up in a YAML list: never taken as is
    assert runtime.user_lang(tmpdb) == "en-US"


def test_an_agent_keeps_the_language_it_started_with(tmpdb, monkeypatch):
    service._insert(tmpdb, "pro")
    service._insert(tmpdb, "pro-t1", parent="pro")
    tmpdb.commit()
    one = lambda n: tmpdb.execute("select * from identities where name=?", (n,)).fetchone()
    monkeypatch.setenv("BROWSER_LANG", "de-DE")
    assert runtime.identity_lang(tmpdb, one("pro")) == "de-DE" and one("pro")["lang"] == ""   # not started yet: follows the setting
    runtime.keep_lang(tmpdb, "pro-t1")   # its copy starts first: the agent is known in German from now on
    assert one("pro")["lang"] == "de-DE"
    monkeypatch.setenv("BROWSER_LANG", "en-US")
    assert runtime.identity_lang(tmpdb, one("pro")) == runtime.identity_lang(tmpdb, one("pro-t1")) == "de-DE"   # its copy too


def test_an_older_install_keeps_french(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    monkeypatch.setenv("BROWSIE_DB", str(path))
    con = db.connect()
    service._insert(con, "pro")
    con.commit()
    con.execute("alter table identities drop column lang")
    con.commit()
    con.close()
    monkeypatch.setenv("BROWSER_LANG", "")
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    con = db.connect()
    db.migrate(con)
    assert _rows(con) == {"pro": "fr-FR"} and runtime.user_lang(con) == "fr-FR"
    monkeypatch.setenv("BROWSER_LANG", "en-US")   # the user says otherwise: new agents only
    assert runtime.user_lang(con) == "en-US" and runtime.identity_lang(con, con.execute("select * from identities").fetchone()) == "fr-FR"
    con.close()


def test_each_screen_has_its_own_password_and_none_is_in_the_compose_file(tmpdb, tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "DATA", tmp_path / "data")
    monkeypatch.setattr(runtime, "WORKERS_FILE", tmp_path / "compose.workers.yaml")
    monkeypatch.setenv("VNC_PASSWORD", "")
    service._insert(tmpdb, "a")
    service._insert(tmpdb, "b")
    tmpdb.commit()
    ports = {r["name"]: r["novnc_port"] for r in tmpdb.execute("select * from identities")}
    d = runtime.ComposeDriver()
    d.regenerate(tmpdb)
    files = {n: runtime.DATA / "neko" / f"{p}.env" for n, p in ports.items()}
    pwd = {n: f.read_text().strip().split("=", 1)[1] for n, f in files.items()}
    y = runtime.WORKERS_FILE.read_text()
    assert pwd["a"] != pwd["b"] and len(pwd["a"]) >= 20 and all(p not in y for p in pwd.values()) and all(str(f) in y for f in files.values())
    assert all(f.stat().st_mode & 0o777 == 0o600 for f in files.values()) and "WORKER_LANG=fr-FR" in y
    d.regenerate(tmpdb)
    assert files["a"].read_text().strip().endswith(pwd["a"])   # kept from one start to the next
    # the link follows what the container really runs with, not what it should have
    assert "pwd=jev" in service.novnc_url(ports["a"])          # created before those passwords
    env = {"now": [f"VNC_PASSWORD={pwd['a']}"]}
    monkeypatch.setattr(d, "_ids", lambda name: ["c1"])
    monkeypatch.setattr(runtime.subprocess, "run", lambda *a, **k: type("P", (), {"stdout": runtime.json.dumps(env["now"]), "returncode": 0})())
    d._note_password(tmpdb, "a")
    assert f"pwd={pwd['a']}&" in service.novnc_url(ports["a"])
    monkeypatch.setenv("VNC_PASSWORD", "chosen-B")   # changed from A to B while this container still runs with A
    env["now"] = ["VNC_PASSWORD=chosen-A"]
    d._note_password(tmpdb, "a")
    assert service.novnc_url(ports["a"]).endswith("/?embed=1")   # A is the user's own: in no link
    monkeypatch.setenv("VNC_PASSWORD", "")
    env["now"] = []
    d._note_password(tmpdb, "a")
    assert "pwd=jev" in service.novnc_url(ports["a"])
    # the user's own password: Neko asks for it, no link carries it, the containers get it by name
    monkeypatch.setenv("VNC_PASSWORD", "my-own")
    env["now"] = ["VNC_PASSWORD=my-own"]
    d.regenerate(tmpdb)
    d._note_password(tmpdb, "a")
    y = runtime.WORKERS_FILE.read_text()
    assert "my-own" not in y and "env_file" not in y and "environment: [VNC_PASSWORD," in y
    assert service.novnc_url(ports["a"]).endswith("/?embed=1")
    tmpdb.execute("update identities set desired='deleted' where name='b'")
    d.regenerate(tmpdb)
    assert not files["b"].exists() and files["a"].exists()   # a browser that is gone takes its password with it


def test_a_message_to_the_phone_never_carries_a_screens_password(monkeypatch):
    monkeypatch.setenv("BACKOFFICE_URL", "https://box.example")
    assert service.screen_link("pro") == "https://box.example/wake/pro"
