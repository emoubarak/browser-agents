"""The back-office page and its static files."""
import json
import re
import time

import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute

from browser_agents import app, db


def test_static_serves_the_shared_module_with_the_right_type():
    r = app.static("ui.js")
    assert r.media_type == "text/javascript"   # module scripts are refused with another type
    assert r.headers["cache-control"] == "no-cache"
    assert app.static("ui.js", v=app.VERSION).headers["cache-control"].endswith("immutable")


@pytest.mark.parametrize("path", ["../app.py", "../../pyproject.toml", "../page.html", "nope.js"])
def test_static_never_leaves_its_folder(path):
    with pytest.raises(HTTPException) as e:
        app.static(path)
    assert e.value.status_code == 404


def test_every_route_is_behind_the_password():
    """A StaticFiles mount would skip the app-level auth dependency: everything must be a plain route."""
    assert all(isinstance(r, APIRoute) for r in app.app.router.routes if getattr(r, "path", "").startswith(("/static", "/api", "/")))
    assert any(d.dependency is app.auth for d in app.app.router.dependencies)


@pytest.mark.parametrize("page", ["PAGE"])
def test_pages_point_at_existing_versioned_files(page):
    html = getattr(app, page)
    assert "{{V}}" not in html
    urls = re.findall(r'/static/([\w./-]+)\?v=(\w+)', html)
    assert urls, "the page loads nothing from /static"
    for path, v in urls:
        assert v == app.VERSION
        assert (app.STATIC / path).is_file(), path


def test_tasks_give_the_last_screenshot(tmpdb):
    now = 1_790_000_000.0
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (now,))
    tid = tmpdb.execute("insert into tasks (identity,goal,created_at,updated_at) values ('p','g',?,?)", (now, now)).lastrowid
    for kind, msg in [("jev", {"calls": 2, "shot": "1790000000001.jpg"}), ("read", {"shot": "1790000000002.jpg"}),
                      ("jev", {"calls": 1, "shot": "../../etc/passwd"}), ("note", {"shot": "1790000000003.jpg"})]:
        db.add_event(tmpdb, tid, kind, json.dumps(msg))
    tmpdb.commit()
    t = next(t for t in app.tasks() if t["id"] == tid)
    assert t["last_shot"] == "1790000000002.jpg"   # read steps count; a bad name or another kind does not
    assert t["model_calls"] == 3


def test_add_task_the_same_way_from_the_backoffice_and_the_cli(tmpdb):
    """Both write the same row (en_attente, normalised sites, an event); neither can name a bad profile or site."""
    from browser_agents import service

    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (time.time(),))
    tmpdb.commit()
    body = app.NewTask(identity=" P ", goal="Prix des Golf 6 sur leboncoin.fr", sites=["www.leboncoin.fr", "x.com"])
    created = app.create_task(body)
    assert created["id"] == 1
    t = tmpdb.execute("select * from tasks where id=1").fetchone()
    assert (t["identity"], t["status"], t["shared"], json.loads(t["sites"])) == ("p", "en_attente", 0, ["leboncoin.fr", "x.com"])
    assert tmpdb.execute("select kind, message from events where task_id=1").fetchone()[1] == "en_attente"
    # the CLI writes the same row through the same function
    assert service.add_task(tmpdb, "p", "autre objectif", ["fiverr.com"], True) == 2
    t2 = tmpdb.execute("select * from tasks where id=2").fetchone()
    assert (t2["goal"], t2["shared"], json.loads(t2["sites"])) == ("autre objectif", 1, ["fiverr.com"])
    # a bad profile or site is refused, with a message to read
    for kwargs in ({"identity": "nope"}, {"sites": ["pas un site"]}, {"goal": " "}):
        with pytest.raises(service.Refused):
            service.add_task(tmpdb, kwargs.pop("identity", "p"), kwargs.pop("goal", "g"), kwargs.pop("sites", []))


def test_stream_marks_only_what_pages_show(tmpdb):
    """The live stream wakes the pages on a change they draw, never on the reconciler's routine writes."""
    from browser_agents import app, service
    service.create_profile(tmpdb, "p")
    m0 = app.marks(tmpdb)
    tmpdb.execute("update identities set observed='pending', message='' where name='p'")   # the same value again
    db.set_meta(tmpdb, "reconciler_beat", 123.0)                                            # the heartbeat
    tmpdb.commit()
    assert app.marks(tmpdb) == m0
    service.stop_profile(tmpdb, "p")
    m1 = app.marks(tmpdb)
    assert m1["profiles"] != m0["profiles"] and m1["tasks"] == m0["tasks"]
    tmpdb.execute("insert into tasks (identity, goal, created_at, updated_at) values ('p', 'g', 1, 1)")
    tmpdb.commit()
    m2 = app.marks(tmpdb)
    assert m2["tasks"] != m1["tasks"]
    tmpdb.execute("insert into events (task_id, ts, kind, message) values (1, 2, 'note', 'x')")
    tmpdb.commit()
    assert app.marks(tmpdb)["tasks"] != m2["tasks"]


def test_human_actions_from_the_list(tmpdb, monkeypatch):
    """« Ignorer », « C'est fait », « Valider » on a task row (human.py): the task goes on with a pilot, or ends through
    the host (a wish); a task nobody waits on is refused."""
    from browser_agents import service
    class Keep:   # the app closes its connection; the test's must stay open
        execute = staticmethod(tmpdb.execute)
        commit = staticmethod(tmpdb.commit)
        close = staticmethod(lambda: None)
    monkeypatch.setattr(app, "con", Keep)
    service.create_profile(tmpdb, "p")
    tid = service.add_task(tmpdb, "p", "Se reconnecter à a.fr", shared=True)
    for fn in (app.ignore_task, app.step_done, app.finish_task):
        with pytest.raises(HTTPException) as e:
            fn(tid)   # en_attente: nothing to do by hand
        assert e.value.status_code == 422
    tmpdb.execute("update tasks set status='login', detail='connexion requise sur https://a.fr/login' where id=?", (tid,))
    assert "a.fr" in app.ignore_task(tid)["message"]   # the site the step was skipped on (the wording is human.py's)
    t = tmpdb.execute("select status, launch from tasks where id=?", (tid,)).fetchone()
    assert (t["status"], t["launch"]) == ("en_cours", "demandee")   # a pilot goes back on it, even a terminal task
    tmpdb.execute("update tasks set status='captcha', launch='en_cours' where id=?", (tid,))
    assert app.step_done(tid)["message"]   # a run still finishing: it goes on after its turn (a follow-up is left)
    assert tmpdb.execute("select followup from tasks where id=?", (tid,)).fetchone()[0]
    tmpdb.execute("update tasks set status='a_verifier' where id=?", (tid,))
    assert app.finish_task(tid)["wish"] == "termine"
    assert tmpdb.execute("select wish, detail from tasks where id=?", (tid,)).fetchone()[0] == "termine"
    with pytest.raises(HTTPException) as e:
        app.ignore_task(999)
    assert e.value.status_code == 422


def test_each_instance_has_its_own_tab_title_and_icon():
    seen = {app.brand(n) for n in ("browser-agents", "shop", "research", "autre")}
    assert len(seen) == 4 and app.brand("shop")[0] == "shop"
    assert "{{" not in app.PAGE and app.icon("#123456", "window").startswith("data:image/svg+xml,")


def test_tasks_and_profiles_give_their_claude_command(tmpdb):
    """A task: its last session (a run's end or a terminal's), as written on the host. A profile: its Claude space,
    from the host folder the reconciler publishes (this container cannot know it)."""
    now = 1_790_000_000.0
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (now,))
    a, b, c = (tmpdb.execute("insert into tasks (identity,goal,created_at,updated_at) values ('p','g',?,?)", (now, now)).lastrowid
               for _ in range(3))
    db.add_event(tmpdb, a, "launch", "Claude Sonnet 5.5 : fini en 9 s · reprendre au terminal : cd /h && claude --resume "
                                     "11111111-2222-3333-4444-555555555555\nrésumé")
    db.add_event(tmpdb, a, "session", "session Claude du terminal · reprendre : cd /x && claude --resume "
                                      "99999999-2222-3333-4444-555555555555")
    db.add_event(tmpdb, b, "note", "claude --resume 11111111-2222-3333-4444-555555555555")   # a note is not a session
    tmpdb.commit()
    by = {t["id"]: t for t in app.tasks()}
    assert by[a]["session"] == "cd /x && claude --resume 99999999-2222-3333-4444-555555555555"
    assert by[b]["session"] is None and by[c]["session"] is None
    assert [p["workspace"] for p in app.profiles()] == [None]
    db.set_meta(tmpdb, "host_home", "/srv/inst")
    assert [p["workspace"] for p in app.profiles()] == ["/srv/inst/workspaces/p"]


def test_tasks_give_their_duration_and_cost(tmpdb):
    """The whole task as the user lives it: creation to end (the last status event naming an end), else running for;
    the cost summed from the events that carry one (a run's end, a Claude run's « coût », an image generated)."""
    now = time.time()
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (now,))
    done = tmpdb.execute("insert into tasks (identity,goal,status,created_at,updated_at) values ('p','g','termine',?,?)",
                         (now - 600, now - 10)).lastrowid
    live = tmpdb.execute("insert into tasks (identity,goal,status,created_at,updated_at) values ('p','g','en_cours',?,?)",
                         (now - 120, now - 5)).lastrowid
    tmpdb.execute("insert into events (task_id, ts, kind, message) values (?,?,?,?)", (done, now - 300, "status", "termine fini"))
    db.add_event(tmpdb, done, "run", json.dumps({"phase": "end", "run": "proposed", "cost_usd": 0.0123}))
    db.add_event(tmpdb, done, "launch", "Claude Sonnet 5.5 : fini en 43 s, 7 tours, coût 0,25 $ · reprendre au terminal : claude --resume x")
    db.add_event(tmpdb, done, "note", "Image générée : post.png (google/gemini-3.1-flash-image, 0.067 $, 11 s)")
    db.add_event(tmpdb, done, "note", "Texte saisi dans la page (12 caractères, 2 $ de plus)")   # not a cost line
    # the same, as written since the English UI (the old rows above stay French in the database: both are read)
    en = tmpdb.execute("insert into tasks (identity,goal,status,created_at,updated_at) values ('p','g','termine',?,?)",
                       (now - 600, now - 10)).lastrowid
    db.add_event(tmpdb, en, "launch", "Claude Sonnet 5.5: finished in 43 s, 7 turns, cost $0.250 · resume in the terminal: claude --resume x")
    db.add_event(tmpdb, en, "note", "Image generated: post.png (google/gemini-3.1-flash-image, $0.067, 11 s)")
    db.add_event(tmpdb, en, "note", "Text typed into the page (12 characters, $2 more)")   # not a cost line
    tmpdb.commit()
    by = {t["id"]: t for t in app.tasks()}
    assert by[done]["duration_s"] == 300 and by[done]["cost_usd"] == pytest.approx(0.3293)
    assert by[en]["cost_usd"] == pytest.approx(0.317)
    assert 119 <= by[live]["duration_s"] <= 125 and by[live]["cost_usd"] == 0


def test_new_task_chooses_its_way_out_and_a_long_goal(tmpdb):
    """« Sortie internet » (auto, ma connexion, IP masquée): the task's egress; the old `proxy` flag still maps to it;
    a goal has no length limit."""
    from browser_agents import service
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (time.time(),))
    tmpdb.commit()
    a = app.create_task(app.NewTask(identity="p", goal="x" * 4000, egress="home"))["id"]
    assert tmpdb.execute("select egress from tasks where id=?", (a,)).fetchone()[0] == "home"
    long = app.create_task(app.NewTask(identity="p", goal="x" * 50000))["id"]
    assert len(tmpdb.execute("select goal from tasks where id=?", (long,)).fetchone()[0]) == 50000
    with pytest.raises(HTTPException):
        app.create_task(app.NewTask(identity="p", goal="g", egress="tor"))
    assert service.add_task(tmpdb, "p", "g", proxy=False) and tmpdb.execute("select egress from tasks order by id desc limit 1").fetchone()[0] == "auto"


def test_reconnect_from_a_profile_card(tmpdb, monkeypatch):
    """« Se reconnecter » on an account: the same task the bell opens (goal, shared browser, `watch` event, login
    status with the site in its detail), once per profile and site."""
    from browser_agents import service
    class Keep:
        execute = staticmethod(tmpdb.execute)
        commit = staticmethod(tmpdb.commit)
        close = staticmethod(lambda: None)
    monkeypatch.setattr(app, "con", Keep)
    service.create_profile(tmpdb, "p")
    r = app.reconnect_profile("p", app.Reconnect(site="https://www.linkedin.com/feed/"))
    t = tmpdb.execute("select * from tasks where id=?", (r["id"],)).fetchone()
    assert (r["site"], r["existing"], "linkedin.com" in t["goal"], t["shared"], t["status"]) == ("linkedin.com", False, True, 1, "login")
    assert "https://linkedin.com/" in t["detail"]
    assert tmpdb.execute("select message from events where task_id=? and kind='watch'", (t["id"],)).fetchone()[0] == "linkedin.com"
    assert app.reconnect_profile("p", app.Reconnect(site="linkedin.com")) == {"id": t["id"], "site": "linkedin.com", "existing": True}
    assert next(x for x in app.tasks() if x["id"] == t["id"])["needs_human"]
    with pytest.raises(HTTPException) as e:
        app.reconnect_profile("p", app.Reconnect(site="pas un site"))
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        app.reconnect_profile("nope", app.Reconnect(site="x.com"))
    assert e.value.status_code == 422


def test_manifest_makes_the_back_office_installable():
    m = json.loads(app.manifest().body)
    assert m["display"] == "standalone" and m["start_url"] == "/" and m["name"] == app.TITLE
    assert {i["sizes"] for i in m["icons"]} == {"192x192", "512x512"}
    assert {(i["sizes"], i["purpose"]) for i in m["icons"]} >= {("192x192", "maskable"), ("512x512", "maskable")}   # Android's round mask
    for i in m["icons"]:
        assert app.static(i["src"].removeprefix("/static/")).media_type == "image/png"
    assert m["lang"] == "en"
    for html in (app.PAGE,):
        assert 'href="/manifest.webmanifest" crossorigin="use-credentials"' in html and "{{COLOR}}" not in html


def test_the_pages_are_in_english_and_keep_their_old_addresses():
    """The pages say so (`lang`); the wake page at /wake/<name> and
    still at /reveil/<name> (bookmarks, installed-app shortcuts, links already sent to the phone)."""
    for html in (app.PAGE, app.WAKE):
        assert '<html lang="en">' in html
    paths = {r.path for r in app.app.routes}
    assert {"/wake/{name}", "/reveil/{name}"} <= paths
    assert app.wake_page("p-1") == app.WAKE.replace("{{NAME_JSON}}", '"p-1"').replace("{{NAME}}", "p-1")
    with pytest.raises(HTTPException) as e:
        app.wake_page("../x")
    assert e.value.status_code == 404 and e.value.detail == "unknown profile"


def test_errors_shown_in_the_pages_are_english():
    """Every detail the pages put in a toast: no French left in the app's own HTTP errors."""
    import inspect
    src = inspect.getsource(app)
    details = re.findall(r"HTTPException\(\d+,\s*f?\"([^\"]+)\"", src)
    assert len(details) > 15
    assert not [d for d in details if re.search(r"[éèêàçùûôîœ]|\b(introuvable|inconnue?\b|expirée?\b|arrête|pas prêt)", d)], details


def _get(path, auth=None, cookie=None, method="GET"):
    """One GET through the whole ASGI app (middlewares included), without httpx: (status, headers)."""
    import asyncio
    import base64
    headers = [(b"host", b"localhost")]
    if auth:
        headers.append((b"authorization", b"Basic " + base64.b64encode(f"{auth[0]}:{auth[1]}".encode())))
    if cookie:
        headers.append((b"cookie", cookie.encode()))
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
             "path": path, "raw_path": path.encode(), "query_string": b"", "headers": headers,
             "client": ("127.0.0.1", 1), "server": ("localhost", 80), "root_path": ""}
    out = {}

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(m):
        if m["type"] == "http.response.start":
            out["status"], out["headers"] = m["status"], [(k.decode(), v.decode()) for k, v in m["headers"]]
    asyncio.run(app.app(scope, receive, send))
    return out["status"], out["headers"]


def test_a_good_sign_in_remembers_the_device(monkeypatch):
    """Phone app: Chrome forgets Basic credentials when Android closes it; a cookie keeps the device signed in."""
    monkeypatch.setenv("BACKOFFICE_PASSWORD", "secret-test")
    monkeypatch.setenv("BACKOFFICE_PORT", "8090")
    name, value = app.remember_cookie()
    assert name == "browser_agents_remember_8090" and value
    assert _get("/static/ui.js")[0] == 401
    st, h = _get("/static/ui.js", auth=("jev", "secret-test"))
    set_cookie = [v for k, v in h if k == "set-cookie"]
    assert st == 200 and any(v.startswith(f"{name}={value};") and "HttpOnly" in v and "Max-Age=15552000" in v for v in set_cookie)
    assert _get("/static/ui.js", cookie=f"{name}={value}")[0] == 200          # no password sent: the cookie is enough
    assert _get("/static/ui.js", cookie=f"{name}={'0' * 64}")[0] == 401        # a forged cookie is not
    assert not [v for k, v in _get("/static/ui.js", auth=("jev", "wrong"))[1] if k == "set-cookie"]
    monkeypatch.setenv("BACKOFFICE_PASSWORD", "changed")
    assert _get("/static/ui.js", cookie=f"{name}={value}")[0] == 401          # new password: every device signed out


def test_auth_off_needs_no_password_but_keeps_the_csrf_header(monkeypatch):
    """BACKOFFICE_AUTH=off (instance reached only over a tailnet): every page opens without a password, no remember
    cookie is set, and a write without the X-Requested-With header is still refused."""
    monkeypatch.setenv("BACKOFFICE_AUTH", "off")
    monkeypatch.delenv("BACKOFFICE_PASSWORD", raising=False)
    st, h = _get("/static/ui.js")
    assert st == 200 and not [v for k, v in h if k == "set-cookie"]
    assert _get("/api/tasks", method="POST")[0] == 403                         # no X-Requested-With: refused
    monkeypatch.setenv("BACKOFFICE_AUTH", "")
    monkeypatch.setenv("BACKOFFICE_PASSWORD", "secret-test")
    assert _get("/static/ui.js")[0] == 401                                      # default: the password is back


def test_an_open_task_older_than_the_window_is_still_listed(tmpdb):
    """« Needs you » counts what the API lists: a waiting task must never fall out of the latest N."""
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (time.time(),))
    ids = [tmpdb.execute("insert into tasks (identity,goal,status,quiet,created_at,updated_at) values ('p','g',?,1,?,?)",
                         (s, 1.0, 1.0)).lastrowid for s in ("captcha", "a_verifier", "termine", "termine", "termine")]
    tmpdb.commit()
    assert [t["id"] for t in app.tasks(limit=2)] == [ids[4], ids[3], ids[1], ids[0]]
    h = app.health()
    assert h["tasks_total"] == 5 and h["workers_copies"] == 0
