"""admin image / admin upload (media.py): the OpenRouter answer read without the key leaving this machine, file names
checked, a task's files placed in its browser's /files, a local-only instance refused."""
import base64
import io
import json
import os
import sys
import time
from types import SimpleNamespace

import pytest

from browsie import cli, db, media, outputs, service


@pytest.fixture(autouse=True)
def stealth_on(monkeypatch):
    """The hand (cursor path, pace) is opt-in (STEALTH=1); these tests keep the hand on."""
    monkeypatch.setenv("STEALTH", "1")


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _openrouter(monkeypatch, body, seen):
    def fake(req, timeout=0):
        seen.append(json.loads(req.data))
        return Answer(json.dumps(body).encode())
    monkeypatch.setattr(media.urllib.request, "urlopen", fake)


def test_an_image_comes_back_with_its_cost(monkeypatch, tmp_path):
    png = b"\x89PNG\r\n\x1a\nfake"
    seen = []
    _openrouter(monkeypatch, {"choices": [{"finish_reason": "stop", "message": {"images": [{"image_url": {
        "url": "data:image/png;base64," + base64.b64encode(png).decode()}}]}}], "usage": {"cost": 0.067}}, seen)
    ref = tmp_path / "ref.jpg"
    ref.write_bytes(b"jpg")
    img, ext, cost = media.generate_image("k", "un dessin", "google/gemini-3.1-flash-image", aspect="4:5", refs=[ref])
    assert (img, ext, cost) == (png, "png", 0.067)
    body = seen[0]
    assert body["modalities"] == ["image", "text"] and body["image_config"] == {"aspect_ratio": "4:5"}
    assert body["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_the_default_is_gpt_image_sunburst_low_on_the_images_endpoint(monkeypatch, tmp_path):
    png = b"\x89PNG\r\n\x1a\nfake"
    seen, urls = [], []
    def fake(req, timeout=0):
        seen.append(json.loads(req.data))
        urls.append(req.full_url)
        return Answer(json.dumps({"data": [{"b64_json": base64.b64encode(png).decode()}], "usage": {"cost": 0.01}}).encode())
    monkeypatch.setattr(media.urllib.request, "urlopen", fake)
    ref = tmp_path / "ref.png"
    ref.write_bytes(b"png")
    assert media.generate_image("k", "un dessin", media.image_engine("")[0], refs=[ref]) == (png, "png", 0.01)
    assert urls == ["https://openrouter.ai/api/v1/images"]
    body = seen[0]
    assert (body["model"], body["quality"], body["n"]) == ("openai/gpt-image-2.6-sunburst", "low", 1)
    assert body["input_references"][0]["image_url"]["url"].startswith("data:image/png;base64,")


def test_no_image_is_an_error_that_says_why(monkeypatch):
    _openrouter(monkeypatch, {"choices": [{"finish_reason": "length", "message": {"content": "trop long"}}],
                              "usage": {"cost": 0.01}}, [])
    with pytest.raises(media.MediaError, match="length"):
        media.generate_image("k", "x", "google/gemini-3.1-flash-image")


def test_files_are_placed_by_name_only(tmp_path, monkeypatch):
    monkeypatch.setattr(media, "relay_dir", lambda w: tmp_path / "relay" / w)
    task_files = tmp_path / "task"
    task_files.mkdir()
    (task_files / "photo.jpg").write_bytes(b"x")
    assert media.place("pro-t1", "photo.jpg", task_files) == tmp_path / "relay" / "pro-t1" / "files" / "photo.jpg"
    for bad in ("../.env", "/etc/passwd", ".bashrc", "a.sh"):
        with pytest.raises(media.MediaError):
            media.place("pro-t1", bad, task_files)
    with pytest.raises(media.MediaError, match="no file"):
        media.place("pro-t1", "absent.png", task_files)


def test_a_local_only_instance_makes_no_image(monkeypatch):
    monkeypatch.setenv("LAUNCH_ENGINES", "local")
    with pytest.raises(SystemExit, match="local-only"):
        cli.cmd_image(SimpleNamespace(id=1, prompt="x", model="", aspect="1:1", ref=None, name=None, quality="low"))


def test_the_kept_page_is_the_tasks_last_open_one(monkeypatch):
    pages = [{"id": "A", "type": "page"}, {"id": "B", "type": "page"}, {"id": "W", "type": "service_worker"}]
    monkeypatch.setattr(media.urllib.request, "urlopen", lambda url, timeout=0: Answer(json.dumps(pages).encode()))
    assert media.task_tab(9301, {"A": 4, "B": 4, "C": 4, "D": 5}, 4) == "B"   # C is gone
    assert media.task_tab(9301, {"D": 5}, 4) is None


def test_upload_and_image_refuse_a_shared_task_with_the_true_reason(tmpdb, tmp_path, monkeypatch):
    """The profile's own browser has no /files folder (only a task's copy mounts one): no file can reach it (#135)."""
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "poster", ["linkedin.com"], shared=True)
    with pytest.raises(SystemExit, match="--shared.*has no /files folder"):
        cli.cmd_upload(SimpleNamespace(id=tid, files=["x.png"], click=None))
    with pytest.raises(SystemExit, match="--shared.*has no /files folder"):
        cli.cmd_image(SimpleNamespace(id=tid, prompt="x", model="", aspect="1:1", ref=None, name=None,
                                      quality="low"))


def shared_with_kept_tab(tmpdb, tmp_path, monkeypatch, running=True):
    """A --shared task on profile `pro` whose `admin jev --keep` step left tab T7 open in the profile's own browser."""
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set desired='running', observed=? where name='pro'", ("running" if running else "sleeping",))
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "poster", ["linkedin.com"], shared=True)
    monkeypatch.setattr(service, "TABS_DIR", tmp_path / "tabs")
    (tmp_path / "tabs").mkdir()
    (tmp_path / "tabs" / "pro.json").write_text(json.dumps({"OTHER": tid + 1, "T7": tid}))
    pages = [{"id": "OTHER", "type": "page"}, {"id": "T7", "type": "page"}, {"id": "HUMAN", "type": "page"}]
    monkeypatch.setattr(media.urllib.request, "urlopen", lambda url, timeout=0: Answer(json.dumps(pages).encode()))
    port = tmpdb.execute("select cdp_port from identities where name='pro'").fetchone()[0]
    return tid, port


def test_click_type_and_page_drive_a_shared_tasks_own_kept_tab(tmpdb, tmp_path, monkeypatch, capsys):
    """#135: they were refused with « no /files », a reason that never applied to them; they only drive the page."""
    tid, port = shared_with_kept_tab(tmpdb, tmp_path, monkeypatch)
    monkeypatch.setattr(cli, "_prepare", lambda *a, **k: pytest.fail("no copy of the profile for a shared task"))
    seen = []
    monkeypatch.setattr(media, "click", lambda p, target, label, shot, **k: seen.append(("click", p, target)) or {"clicked": label})
    monkeypatch.setattr(media, "type_text", lambda p, target, text, field, shot, replace=False:
                        seen.append(("type", p, target)) or {"field": "Message"})
    monkeypatch.setattr(media, "page_text", lambda p, target, field=None, chars=4000:
                        seen.append(("page", p, target)) or {"url": "u", "text": "t"})
    cli.cmd_click(SimpleNamespace(id=tid, label="Next", near=None, final=None, option=False, css=False))
    cli.cmd_type(SimpleNamespace(id=tid, text="Bonjour", field=None, replace=False))
    cli.cmd_page(SimpleNamespace(id=tid, field=None, text_chars=4000))
    assert seen == [("click", port, "T7"), ("type", port, "T7"), ("page", port, "T7")]   # its own tab, never another


def test_a_shared_task_whose_profile_is_not_running_has_no_page(tmpdb, tmp_path, monkeypatch):
    tid, _ = shared_with_kept_tab(tmpdb, tmp_path, monkeypatch, running=False)
    with pytest.raises(SystemExit, match="no page of task .* is open"):
        cli.cmd_type(SimpleNamespace(id=tid, text="Bonjour", field=None, replace=False))


@pytest.mark.parametrize("label", ["Post", "Publier", "Envoyer", "Send now", "Acheter", "Supprimer", "Submit",
                                   "Confirmer", "Partager", "Repost", "Republier", "Reply", "Répondre", "Comment",
                                   "Schedule", "Programmer", "Like", "J'aime", "Follow", "Suivre", "Invite", "Postuler"])
def test_click_never_presses_the_final_button(label):
    with pytest.raises(media.MediaError, match="clic final"):
        media.click(1, "t", label)


class FakePage:
    """A page whose control matching the label says `words`; records whether it was pressed."""
    def __init__(self, words):
        self.words, self.pressed = words, False

    def call(self, method, **p):
        if method == "Runtime.evaluate":
            return {"result": {"objectId": "o1"}}
        if p.get("functionDeclaration") == media._WORDS:
            return {"result": {"value": self.words}}
        if p.get("functionDeclaration") == media._CENTER:
            return {"result": {"value": [10, 20]}}
        if method == "Input.dispatchMouseEvent" and p.get("type") == "mousePressed":
            self.pressed = True   # a real mouse click at the control (React controls ignore a script's .click())
        if p.get("functionDeclaration") == media._PRESS:
            self.pressed = True
        return {}


def test_a_harmless_label_that_finds_a_final_button_is_refused():
    page = FakePage("Send now")   # `admin click N "now"` would have matched « Send now » by substring
    with pytest.raises(media.MediaError, match="clic final"):
        media._press(page, "now")
    assert not page.pressed
    ok = FakePage("Next")
    media._press(ok, "Next")
    assert ok.pressed


@pytest.mark.parametrize("label", ["Next", "Suivant", "Media", "Ajouter un média", "Done", "Back", "Terminé",
                                   "Add another post", "Add post", "add Button addButton",
                                   "Add flair and tags * reddit-post-flair-button", "reddit-post-flair-modal",
                                   "Add Add post-flair-modal-apply-button post-flair-modal-apply"])
def test_click_allows_the_steps_before_it(label):
    assert not media.is_final(label)


@pytest.mark.parametrize("label", ["Post", "Post all", "Add post and publish", "Reply", "Tweet",
                                   "Post reddit-post-flair-button", "submit-post-flair",
                                   "Apply", "Apply post-flair-button"])
def test_click_still_refuses_the_final_ones(label):
    assert media.is_final(label)


# ---- a launched run (BROWSIE_AGENT): no argument may name a file of this machine ------------------------------------

def test_agent_mode_reads_no_host_file(monkeypatch, tmp_path):
    secret = tmp_path / "secret.json"
    secret.write_text("TOKEN")
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    assert cli.arg_text(f"@{secret}") == f"@{secret}"   # text, never the file
    monkeypatch.delenv("BROWSIE_AGENT")
    assert cli.arg_text(f"@{secret}") == "TOKEN"        # the user's own terminal keeps @FILE


def test_agent_mode_attaches_only_real_files_of_files(monkeypatch, tmp_path):
    monkeypatch.setattr(media, "relay_dir", lambda w: tmp_path / "relay" / w)
    files = tmp_path / "relay" / "pro-t1" / "files"
    files.mkdir(parents=True)
    (files / "post.png").write_bytes(b"png")
    (tmp_path / "id_ed25519").write_text("KEY")
    (files / "a.png").symlink_to(tmp_path / "id_ed25519")   # planted by the terminal
    assert media.own_file("pro-t1", "post.png") == files / "post.png"
    for bad in ("a.png", "/home/user/.claude/.credentials.json", "../x.png"):
        with pytest.raises(media.MediaError):
            media.read_nofollow(media.own_file("pro-t1", bad))


def test_a_planted_link_is_never_followed(monkeypatch, tmp_path):
    monkeypatch.setattr(media, "relay_dir", lambda w: tmp_path / "relay" / w)
    files = tmp_path / "relay" / "w" / "files"
    files.mkdir(parents=True)
    target = tmp_path / "bashrc"
    target.write_text("original")
    (files / "img.png").symlink_to(target)
    media.write_new(files / "img.png", b"new image")          # replaces the link, never writes through it
    assert target.read_text() == "original" and (files / "img.png").read_bytes() == b"new image"
    (files / "dangling.png").symlink_to(tmp_path / "authorized_keys")
    task_files = tmp_path / "task"
    task_files.mkdir()
    (task_files / "dangling.png").write_bytes(b"x")
    media.place("w", "dangling.png", task_files)
    assert not (tmp_path / "authorized_keys").exists()


def test_read_out_is_refused_to_a_launched_run(monkeypatch):
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    with pytest.raises(SystemExit, match="--out"):
        cli.cmd_read(SimpleNamespace(id=1, urls=["https://example.com"], out="/home/user/.bashrc", links=None,
                                     pause="6-11", cached=0, text_chars=100))


def test_a_launched_run_cannot_add_tasks():
    from browsie import launcher
    assert "Bash(bin/admin task add:*)" in launcher.DENIED and "Bash(bin/admin cooldown:*)" in launcher.DENIED


@pytest.mark.parametrize("words", ["Tweet", "tweetButton", "Créer", "Réserver", "Faire un don", "Autoriser"])
def test_more_final_words(words):
    page = FakePage(words)
    with pytest.raises(media.MediaError, match="clic final"):
        media._press(page, "x")


class FakeRadioPage(FakePage):
    """A page where _RADIO finds (or not) an option; records the mouse press."""
    def __init__(self, found):
        super().__init__("")
        self.found = found

    def call(self, method, **p):
        if method == "Runtime.evaluate":
            assert media._RADIO in p["expression"]
            return {"result": {"objectId": "r1"} if self.found else {}}
        return super().call(method, **p)

    def close(self):
        pass


def test_option_picks_a_radio_even_with_a_final_word(monkeypatch):
    import browsie.cdp as cdp
    page = FakeRadioPage(found=True)
    monkeypatch.setattr(cdp, "CDP", lambda *a, **k: page)
    assert media.choose(1, "t", "Programmer")["chose"] == "Programmer"
    assert page.pressed
    with pytest.raises(media.MediaError, match="clic final"):   # the button with the same words stays refused
        media.click(1, "t", "Programmer")


def test_option_without_such_radio_presses_nothing(monkeypatch):
    import browsie.cdp as cdp
    page = FakeRadioPage(found=False)
    monkeypatch.setattr(cdp, "CDP", lambda *a, **k: page)
    with pytest.raises(media.MediaError, match="no option"):
        media.choose(1, "t", "Programmer")
    assert not page.pressed


def test_the_radio_finder_returns_only_radios():
    assert "input[type=radio], [role=radio]" in media._RADIO and "button" not in media._RADIO


class FakeDialogPage(FakePage):
    """A page whose open dialog says `dialog`; its « Autoriser » button is control o1."""
    def __init__(self, dialog):
        super().__init__("Autoriser")
        self.dialog = dialog

    def call(self, method, **p):
        if method == "Runtime.evaluate" and p.get("expression") == media._DIALOG_TEXT:
            return {"result": {"value": self.dialog}}
        return super().call(method, **p)

    def close(self):
        pass


def test_the_schedule_consent_is_a_step(monkeypatch):
    import browsie.cdp as cdp
    page = FakeDialogPage("Autoriser la programmation de la publication de ta vidéo ?\nLorsque tu programmes…")
    monkeypatch.setattr(cdp, "CDP", lambda *a, **k: page)
    media.click(1, "t", "Autoriser")
    assert page.pressed


def test_autoriser_elsewhere_stays_the_humans(monkeypatch):
    import browsie.cdp as cdp
    page = FakeDialogPage("Autoriser l'application X à accéder à ton compte ?")
    monkeypatch.setattr(cdp, "CDP", lambda *a, **k: page)
    with pytest.raises(media.MediaError, match="clic final"):
        media.click(1, "t", "Autoriser")
    assert not page.pressed


def test_near_looks_for_the_row_and_keeps_the_final_guard(monkeypatch):
    seen = []

    class P(FakePage):
        def call(self, method, **p):
            if method == "Runtime.evaluate":
                seen.append(p["expression"])
            return super().call(method, **p)

    page = P("Use")
    media._press(page, "Use", near="River Flows in You")
    assert page.pressed and media._NEAR in seen[0] and "River Flows in You" in seen[0]
    with pytest.raises(media.MediaError, match="clic final"):
        media._press(P("Post"), "Use", near="River")


def _fake_cdp(monkeypatch, page):
    import browsie.cdp as cdp_mod
    page.close = lambda: None
    monkeypatch.setattr(cdp_mod, "CDP", lambda *a, **k: page)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)


def test_final_presses_the_send_button_the_user_asked_for(monkeypatch):
    page = FakePage("Envoyer")
    _fake_cdp(monkeypatch, page)
    media.click(1, "t", "Envoyer", final=True)
    assert page.pressed


class FakeCssPage(FakePage):
    """A page for --css: the selector's evaluate may throw, the hit test says whether something covers the control."""
    def __init__(self, words, inside=True, bad_selector=False):
        super().__init__(words)
        self.inside, self.bad, self.exprs = inside, bad_selector, []

    def call(self, method, **p):
        if method == "Runtime.evaluate":
            self.exprs.append(p["expression"])
            if self.bad:
                return {"result": {"objectId": "err", "subtype": "error"}, "exceptionDetails": {"text": "SyntaxError"}}
        if p.get("functionDeclaration") == media._HIT:
            return {"result": {"value": {"x": 10, "y": 20, "inside": self.inside}}}
        return super().call(method, **p)


def test_css_presses_a_control_with_no_label_only_when_the_user_asked(monkeypatch):
    arrow = FakeCssPage("")   # TikTok Studio's reply arrow: no text, no aria-label
    _fake_cdp(monkeypatch, arrow)
    with pytest.raises(media.MediaError, match="clic final"):
        media.click(1, "t", "button.TUXButton--primary", css=True, near="Pour le jean")
    assert not arrow.pressed   # without --final a wordless control counts as final (it posts the reply)
    media.click(1, "t", "button.TUXButton--primary", css=True, near="Pour le jean", final=True)
    assert arrow.pressed and media._CSS_NEAR in arrow.exprs[-1]


def test_css_refuses_a_final_button_a_covered_control_and_a_bad_selector(monkeypatch):
    sent = FakeCssPage("Publier")
    _fake_cdp(monkeypatch, sent)
    with pytest.raises(media.MediaError, match="clic final"):
        media.click(1, "t", "button.primary", css=True)
    covered = FakeCssPage("Next", inside=False)   # `--css '#backdrop'` under a « Send » button
    _fake_cdp(monkeypatch, covered)
    with pytest.raises(media.MediaError, match="covered"):
        media.click(1, "t", "#backdrop", css=True, final=True)
    bad = FakeCssPage("Next", bad_selector=True)   # an invalid selector must not report a click
    _fake_cdp(monkeypatch, bad)
    with pytest.raises(media.MediaError, match="invalid"):
        media.click(1, "t", "button[", css=True, final=True)
    assert not (sent.pressed or covered.pressed or bad.pressed)
    ok = FakeCssPage("Next")
    _fake_cdp(monkeypatch, ok)
    media.click(1, "t", "button.next", css=True)
    assert ok.pressed


def test_final_is_refused_in_a_launched_run(monkeypatch):
    monkeypatch.setenv("BROWSIE_LAUNCHED", "12")
    with pytest.raises(SystemExit, match="--final"):
        cli.cmd_click(SimpleNamespace(id=12, label="Envoyer", near=None, option=False, final="envoie", css=False))
    monkeypatch.delenv("BROWSIE_LAUNCHED")
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    with pytest.raises(SystemExit, match="--final"):
        cli.cmd_click(SimpleNamespace(id=12, label="Envoyer", near=None, option=False, final="envoie", css=False))


def test_final_is_refused_on_a_task_a_harness_runs_even_with_its_env_blanked(tmpdb, monkeypatch):
    monkeypatch.delenv("BROWSIE_LAUNCHED", raising=False)
    monkeypatch.delenv("BROWSIE_AGENT", raising=False)   # `BROWSIE_LAUNCHED= bin/admin click …` from an opencode run
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "répondre", ["tiktok.com"])
    for state in ("demandee", "en_cours"):
        tmpdb.execute("update tasks set launch=? where id=?", (state, tid))
        tmpdb.commit()
        with pytest.raises(SystemExit, match="Lancer avec"):
            cli.cmd_click(SimpleNamespace(id=tid, label="Envoyer", near=None, option=False, final="envoie", css=False))


def test_final_is_not_refused_by_a_launched_run_on_another_profile(tmpdb, monkeypatch):   # #172
    monkeypatch.delenv("BROWSIE_LAUNCHED", raising=False)
    monkeypatch.delenv("BROWSIE_AGENT", raising=False)
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    service._insert(tmpdb, "acme")
    tmpdb.commit()
    mine = service.add_task(tmpdb, "pro", "répondre", ["linkedin.com"])
    other = service.add_task(tmpdb, "acme", "inscrire", ["alternativeto.net"])
    tmpdb.execute("update tasks set launch='en_cours' where id=?", (other,))
    tmpdb.commit()
    # only the launch guard is under test: past it, stop before the page is looked for (that step makes a copy of the
    # profile and starts its browser: on 2026-12-11 it did so on the real instance, profiles/pro-t1)
    monkeypatch.setattr(cli, "_kept_page", lambda con, tid: sys.exit("past the guard"))
    with pytest.raises(SystemExit, match="past the guard"):
        cli.cmd_click(SimpleNamespace(id=mine, label="Envoyer", near=None, option=False, final="envoie", css=False))


def test_a_launched_run_clicks_only_in_its_own_task(monkeypatch):
    monkeypatch.setenv("BROWSIE_LAUNCHED", "420")
    with pytest.raises(SystemExit, match="pas la tâche 419"):
        cli.cmd_click(SimpleNamespace(id=419, label="Next", near=None, option=False, final=None, css=False))


def test_final_waits_while_any_launched_run_is_live(tmpdb, monkeypatch):
    monkeypatch.delenv("BROWSIE_LAUNCHED", raising=False)
    monkeypatch.delenv("BROWSIE_AGENT", raising=False)
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    mine = service.add_task(tmpdb, "pro", "répondre", ["tiktok.com"])
    other = service.add_task(tmpdb, "pro", "autre", ["tiktok.com"])
    tmpdb.execute("update tasks set launch='en_cours' where id=?", (other,))   # a run whose shell blanked its env
    tmpdb.commit()
    with pytest.raises(SystemExit, match=f"#{other}"):
        cli.cmd_click(SimpleNamespace(id=mine, label="Envoyer", near=None, option=False, final="envoie", css=False))
    with pytest.raises(SystemExit, match="--option"):
        cli.cmd_click(SimpleNamespace(id=mine, label="Programmer", near=None, option=True, final="envoie", css=False))


def test_type_nth_picks_one_field_among_look_alikes(tmpdb, tmp_path, monkeypatch, capsys):
    """Upwork's project form: three price boxes all named « $0.00 »; --nth N types into the Nth, page order."""
    tid, port = shared_with_kept_tab(tmpdb, tmp_path, monkeypatch)
    seen = []
    monkeypatch.setattr(media, "type_text", lambda p, target, text, field, shot, replace=False, nth=None:
                        seen.append((field, nth)) or {"field": field})
    cli.cmd_type(SimpleNamespace(id=tid, text="499", field="$0.00", replace=True, nth=2))
    assert seen == [("$0.00", 2)]
    with pytest.raises(SystemExit, match="--nth needs --field"):
        cli.cmd_type(SimpleNamespace(id=tid, text="499", field=None, replace=False, nth=2))


def test_field_expression_takes_a_position_and_an_nth():
    """`--field "#N"` (the Nth field of `admin page --fields`) and `--nth` reach the page's script."""
    assert "/^#(\\d+)$/" in media._FIELD and "(label, nth)" in media._FIELD
    assert "caption" in media._FIELDS


class FilePage:
    """A page that records the expression used to find its file input."""
    def __init__(self):
        self.exprs = []

    def call(self, method, **p):
        if method == "Runtime.evaluate":
            self.exprs.append(p["expression"])
            return {"result": {"objectId": "f1", "value": "u"}}
        return {}

    def close(self):
        pass


def test_upload_looks_for_an_input_that_accepts_the_files_type(monkeypatch, tmp_path):
    """Upwork's gallery has image, video and PDF inputs on one page; the last one (the PDF's) refused a .png."""
    page = FilePage()
    monkeypatch.setattr("browsie.cdp.CDP", lambda *a, **k: page)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)
    monkeypatch.setenv("BROWSIE_SHARED_DB", str(tmp_path / "shared.db"))   # the hand's bookkeeping, not the real one
    media.upload(1, "t", ["/files/vibe-fix.png"])
    # the pace's location.href comes first (bin/humanize.py), then the search for an input that takes the files
    assert page.exprs[0] == "location.href"
    assert '["vibe-fix.png"]' in page.exprs[1] and "accept" in page.exprs[1]


def test_type_enter_is_passed_only_when_asked(tmpdb, tmp_path, monkeypatch, capsys):
    """Upwork's free search tags are only taken on Enter: `admin type --enter` presses it after the text."""
    tid, port = shared_with_kept_tab(tmpdb, tmp_path, monkeypatch)
    seen = []
    monkeypatch.setattr(media, "type_text", lambda p, target, text, field, shot, replace=False, **k:
                        seen.append(k) or {"field": field})
    cli.cmd_type(SimpleNamespace(id=tid, text="mcp server", field="#2", replace=False, nth=None, enter=True))
    cli.cmd_type(SimpleNamespace(id=tid, text="x", field="#2", replace=False, nth=None, enter=False))
    assert seen == [{"enter": True}, {}]


def test_css_nth_and_checkbox_reach_the_page_script():
    """`click --css SEL --nth N` picks the Nth visible match; a checkbox is never taken for a final click."""
    assert "(sel, near, nth)" in media._CSS_NEAR and "seen[nth - 1]" in media._CSS_NEAR
    assert "checkbox" in media._IS_BOX and "kin:" in media._HIT


def test_select_drives_the_kept_tab_and_leaves_the_typed_text_alone(tmpdb, tmp_path, monkeypatch, capsys):
    """`admin select N "Month" "March" --nth 1`: the task's own tab, the option and --nth reach media, an event is noted,
    the text remembered by `admin type` (checked by a_valider) is not touched."""
    monkeypatch.delenv("BROWSIE_LAUNCHED", raising=False)
    tid, port = shared_with_kept_tab(tmpdb, tmp_path, monkeypatch)
    tmpdb.execute("update tasks set typed='my post' where id=?", (tid,))
    tmpdb.commit()
    seen = []
    monkeypatch.setattr(media, "select_option", lambda p, target, field, option, shot, nth=None:
                        seen.append((p, target, field, option, nth)) or {"field": field, "selected": "March", "n": 2})
    cli.cmd_select(SimpleNamespace(id=tid, field="Month", option="March", nth=1))
    cli.cmd_select(SimpleNamespace(id=tid, field="#4", option="June", nth=None))
    assert seen == [(port, "T7", "Month", "March", 1), (port, "T7", "#4", "June", None)]
    out = json.loads(capsys.readouterr().out.splitlines()[0])
    assert out["selected"] == "March" and "ms" in out
    assert tmpdb.execute("select typed from tasks where id=?", (tid,)).fetchone()[0] == "my post"
    assert any("Option chosen in a list" in r[0] for r in tmpdb.execute("select message from events where task_id=?", (tid,)))


def test_select_without_a_match_prints_the_options_and_exits_non_zero(tmpdb, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("BROWSIE_LAUNCHED", raising=False)
    tid, _ = shared_with_kept_tab(tmpdb, tmp_path, monkeypatch)

    def nothing(*a, **k):
        raise media.SelectFailed("no option “Zebra”", {"field": "Associated with", "selected": "STUDIO", "options": ["STUDIO", "Acme"],
                                                       "error": "no option “Zebra”"})
    monkeypatch.setattr(media, "select_option", nothing)
    with pytest.raises(SystemExit, match="no option “Zebra”"):
        cli.cmd_select(SimpleNamespace(id=tid, field="Associated with", option="Zebra", nth=None))
    out = json.loads(capsys.readouterr().out)
    assert out["options"] == ["STUDIO", "Acme"] and out["selected"] == "STUDIO" and "ms" in out
    monkeypatch.setattr(media, "select_option", lambda *a, **k: (_ for _ in ()).throw(media.MediaError("no list (<select>) “X” in the page")))
    with pytest.raises(SystemExit, match="no list"):
        cli.cmd_select(SimpleNamespace(id=tid, field="X", option="y", nth=None))
    assert capsys.readouterr().out == ""


def test_select_in_a_launched_run_only_drives_its_own_task(tmpdb, tmp_path, monkeypatch):
    tid, _ = shared_with_kept_tab(tmpdb, tmp_path, monkeypatch)
    monkeypatch.setattr(media, "select_option", lambda *a, **k: pytest.fail("another task's page"))
    monkeypatch.setenv("BROWSIE_LAUNCHED", str(tid + 5))
    with pytest.raises(SystemExit, match="pilote la tâche"):
        cli.cmd_select(SimpleNamespace(id=tid, field="Month", option="March", nth=None))


def test_select_is_a_command_and_a_launched_run_may_use_it(monkeypatch, capsys):
    """Registered next to `type`, with --nth; bash_guard lets the command through (nothing around it)."""
    from browsie import bash_guard
    seen = []
    monkeypatch.setattr(cli, "cmd_select", lambda a: seen.append((a.id, a.field, a.option, a.nth)))
    monkeypatch.setattr("sys.argv", ["admin", "select", "12", "Month", "March", "--nth", "2"])
    cli.main()
    monkeypatch.setattr("sys.argv", ["admin", "select", "12", "#3", "2019"])
    cli.main()
    assert seen == [(12, "Month", "March", 2), (12, "#3", "2019", None)]
    assert bash_guard.problem("bin/admin select 12 'Associated with' 'Acme'") is None


def test_the_field_lists_share_one_numbering():
    """`admin type --field #N`, `admin select #N` and `admin page --fields` count the same elements (selects included)."""
    for expr in (media._FIELD, media._FIELDS, media._SELECT):
        assert media._LIST.split(" const all =")[0] in expr
    assert "every[+pos[1] - 1]" in media._FIELD and "every.map" in media._FIELDS and "every[+pos[1] - 1]" in media._SELECT


def test_admin_click_presses_a_save_whose_data_testid_says_confirm_but_not_a_final_one():
    """#148: Malt's « Enregistrer » (data-testid ...-confirm-button) is pressed; « Publier » and « Enregistrer et payer » are not."""
    malt = FakePage("Enregistrer\u0002\u0002\u0002\u0002Enregistrer\u0002\u0002\u0002\u0002\u0001profile-edition-section-confirm-button")
    media._press(malt, "Enregistrer")
    assert malt.pressed
    for words, label in (("Publier\u0002\u0002\u0002\u0002\u0001publish-confirm-button", "Valid"),
                         ("Enregistrer et payer\u0002\u0002\u0002\u0002\u0001save-button", "Enregistrer et")):
        page = FakePage(words)
        with pytest.raises(media.MediaError, match="clic final"):
            media._press(page, label)
        assert not page.pressed


def test_what_the_browser_downloads_is_kept_with_the_task(tmpdb, tmp_path, monkeypatch):
    """Trial, 31/12/2026: « Get my latest invoice » ended with a link, the file stayed in a browser that was deleted."""
    monkeypatch.setattr(media, "relay_dir", lambda w: tmp_path / w)
    down, kept = tmp_path / "w" / "files" / "Downloads", tmp_path / "kept"
    assert media.take_downloads("w", kept) == []                    # no /files at all
    down.mkdir(parents=True)
    (down / "Facture n\u00b0 12 (déc).pdf").write_bytes(b"%PDF-1")
    (down / "big.zip").write_bytes(b"")                             # the place Chrome keeps for the one under way
    (down / "big.zip.crdownload").write_bytes(b"half")
    (tmp_path / "secret").write_text("key")
    (down / "key.txt").symlink_to(tmp_path / "secret")              # planted by the task's terminal
    (down / "hard.txt").hardlink_to(tmp_path / "secret")
    name, = media.take_downloads("w", kept)
    assert name.endswith(".pdf") and " " not in name
    assert (kept / name).read_bytes() == (tmp_path / "w" / "files" / name).read_bytes() == b"%PDF-1"
    assert media.own_file("w", name)                                # what `task result --attach` and `upload` take
    assert [p.name for p in kept.iterdir()] == [name] and media.take_downloads("w", kept) == []
    (down / "big.zip.crdownload").unlink()
    (down / ".com.google.Chrome.x1").write_bytes(b"half")           # how Chrome starts one: nothing but an empty file has its name
    assert media.take_downloads("w", kept) == [] and (down / "big.zip").exists()
    os.utime(down / ".com.google.Chrome.x1", (1, 1))                # held back for ever: never waited for
    t = time.monotonic()
    media.take_downloads("w", kept, finish=5)
    assert time.monotonic() - t < 1
    (down / ".com.google.Chrome.x1").unlink()
    monkeypatch.setattr(media, "MAX_DOWNLOAD", 5)
    (down / "film.mp4").write_bytes(b"too long")                    # said, and left to the task's terminal
    assert "not kept" in media.take_downloads("w", kept)[0] and (tmp_path / "w" / "files" / "film.mp4").exists()
    assert not (kept / "film.mp4").exists() and media.take_downloads("w", kept) == []
    monkeypatch.setattr(media, "MAX_DOWNLOAD", 200)
    (down / "big.zip").write_bytes(b"whole")
    assert media.take_downloads("w", kept) == ["big.zip"]
    (down / "big.zip").write_bytes(b"another")                      # same name, other content: both stay
    assert media.take_downloads("w", kept) == ["big-2.zip"] and (kept / "big.zip").read_bytes() == b"whole"


def test_a_downloads_folder_that_is_a_link_is_never_followed(tmp_path, monkeypatch):
    monkeypatch.setattr(media, "relay_dir", lambda w: tmp_path / w)
    (tmp_path / "home").mkdir()
    (tmp_path / "home" / "id.txt").write_text("key")
    (tmp_path / "w" / "files").mkdir(parents=True)
    (tmp_path / "w" / "files" / "Downloads").symlink_to(tmp_path / "home")
    assert media.take_downloads("w", tmp_path / "kept") == [] and (tmp_path / "home" / "id.txt").exists()


def test_a_file_saved_by_hand_shows_while_the_person_is_still_there(tmpdb, tmp_path, monkeypatch):
    from browsie import reconciler, service
    monkeypatch.setattr(media, "relay_dir", lambda w: tmp_path / w)
    service.create_profile(tmpdb, "p")
    tid = service.add_task(tmpdb, "p", "g", quiet=True)
    tmpdb.execute("update tasks set status='login', worker='p-t1' where id=?", (tid,))
    tmpdb.commit()
    down = tmp_path / "p-t1" / "files" / "Downloads"
    down.mkdir(parents=True)
    (down / "a.pdf").write_bytes(b"%PDF-1")
    reconciler.downloads(tmpdb)
    reconciler.downloads(tmpdb)
    assert [r[0] for r in tmpdb.execute("select message from events where task_id=? and kind='note'", (tid,))] == ["Downloaded: a.pdf"]
    assert outputs.attached(db.db_path().parent, tid) == {"a.pdf"}
