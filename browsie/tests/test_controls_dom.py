"""controls.js on a real DOM, in a real isolated world (issue #84): which controls it takes, which it leaves to the page, and that a
choice reaches the site's own listeners (React-like overrides on the instance, a data-content updater like Taobao's phone code)."""
import json
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

from browsie import controls
from browsie.cdp import CDP

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
HTML = """<!doctype html><html><body style="margin:0">
<div id=wrap data-content="+86" style="position:absolute;left:0;top:0">
  <select id=cc name=cc style="width:120px;height:40px"><option value='{"phoneCode":"86"}'>+86 中国大陆<option value='{"phoneCode":"33"}'>+33 法国<option>+1 美国</select></div>
<label id=lab for=dt style="position:absolute;left:0;top:60px;width:100px;height:30px;display:block">Date</label>
<input id=dt type=date value="2026-11-21" min="2026-01-01" style="position:absolute;left:150px;top:60px;width:150px;height:30px">
<input id=tm type=time style="position:absolute;left:0;top:100px;width:100px;height:30px">
<input id=co type=color value="#ff0000" style="position:absolute;left:0;top:140px;width:100px;height:30px">
<input id=dl list=dlist style="position:absolute;left:0;top:180px;width:100px;height:30px"><datalist id=dlist><option value="Paris" label="Paris, France"><option value="Lyon"></datalist>
<input id=fi type=file style="position:absolute;left:0;top:220px;width:200px;height:30px">
<select id=multi multiple style="position:absolute;left:0;top:260px;width:100px;height:60px"><option>a<option>b</select>
<select id=sized size=3 style="position:absolute;left:150px;top:260px;width:100px;height:60px"><option>a<option>b<option>c</select>
<select id=dis disabled style="position:absolute;left:0;top:330px;width:100px;height:30px"><option>a</select>
<input id=txt type=text style="position:absolute;left:0;top:370px;width:100px;height:30px">
<label id=wrapl style="position:absolute;left:250px;top:60px;width:190px;height:60px;display:block;background:#eee"><select id=ws style="width:80px;height:20px"><option>a<option>b</select><input id=wtel type=tel style="width:80px;height:20px"><a id=wlink href="#x">?</a></label>
<fieldset disabled style="position:absolute;left:250px;top:130px;border:0;padding:0"><select id=fsd style="width:80px;height:20px"><option>a</select></fieldset>
<select id=og style="position:absolute;left:250px;top:170px;width:100px;height:20px"><optgroup label=off disabled><option>x</option></optgroup><option>y</option><option hidden>h</option></select>
<input id=ro type=date readonly value="2026-01-01" style="position:absolute;left:250px;top:200px;width:120px;height:20px">
<iframe id=fr srcdoc="<body style='margin:0'><select id=fs style='width:100px;height:30px'><option>x<option>y</select>" style="position:absolute;left:0;top:410px;width:200px;height:60px;border:0"></iframe>
<script>
  const cc = document.getElementById('cc'), seen = [];
  const d = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value');
  // what React does to a controlled element: its own `value` on the instance (the tracker)
  Object.defineProperty(cc, 'value', {get() { return d.get.call(this); }, set(v) { seen.push('instance-setter'); d.set.call(this, v); }, configurable: true});
  cc.addEventListener('input', () => seen.push('input'));
  cc.addEventListener('change', () => { seen.push('change:' + JSON.parse(cc.value || '{}').phoneCode);
    document.getElementById('wrap').setAttribute('data-content', '+' + JSON.parse(cc.value).phoneCode); });
  window.__seen = seen;
</script></body></html>"""


@pytest.fixture(scope="module")
def tab(tmp_path_factory):
    if not CHROME:
        pytest.skip("no Chrome")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    proc = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", f"--remote-debugging-port={port}",
                             f"--user-data-dir={tmp_path_factory.mktemp('chrome')}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        else:
            pytest.skip("Chrome did not start")
        b = CDP(port)
        target = b.call("Target.createTarget", url="about:blank")["targetId"]
        b.close()
        c = CDP(port, timeout=20, target=target)
        c.port = port
        c.call("Page.enable")
        c.call("Emulation.setDeviceMetricsOverride", width=448, height=800, deviceScaleFactor=1, mobile=True)
        c.call("Page.navigate", url="data:text/html;charset=utf-8," + urllib.request.quote(HTML))
        time.sleep(1.2)
        frame = c.call("Page.getFrameTree")["frameTree"]["frame"]["id"]
        c.ctx = c.call("Page.createIsolatedWorld", frameId=frame, worldName=controls.WORLD)["executionContextId"]   # as in production: no Runtime.enable
        c.call("Runtime.evaluate", expression=controls.script(), contextId=c.ctx)
        yield c
        c.close()
    finally:
        proc.terminate()
        proc.wait(5)


def main(c, expr):
    r = c.call("Runtime.evaluate", expression=expr, returnByValue=True)
    assert not r.get("exceptionDetails"), r
    return r["result"].get("value")


def ctl(c, expr):
    r = c.call("Runtime.evaluate", expression=controls.call(expr), contextId=c.ctx, returnByValue=True)
    assert not r.get("exceptionDetails"), r
    v = r["result"].get("value")
    return json.loads(v) if v else None


def center(c, sel):
    x, y, w, h = main(c, f"(() => {{ const r = document.querySelector({json.dumps(sel)}).getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }})()")
    return x + w / 2, y + h / 2


def hit(c, sel):
    x, y = center(c, sel)
    return ctl(c, f"hit({x}, {y})")


def test_the_script_is_invisible_to_the_site(tab):
    assert main(tab, "typeof jevCtl") == "undefined"          # an isolated world: the page's own scripts see none of it


def test_a_native_select_is_taken_with_its_options_and_the_current_one(tab):
    c = hit(tab, "#cc")
    assert c["kind"] == "select" and c["current"] == 0 and [o["t"] for o in c["options"]] == ["+86 中国大陆", "+33 法国", "+1 美国"]
    assert "phoneCode" not in json.dumps(c)                    # option values (here JSON of 150 characters each) stay in the tab


def test_what_opens_outside_the_page_is_taken_and_the_rest_is_left_to_the_page(tab):
    assert hit(tab, "#dt")["kind"] == "date" and hit(tab, "#dt")["min"] == "2026-01-01" and hit(tab, "#dt")["value"] == "2026-11-21"
    assert hit(tab, "#tm")["kind"] == "time" and hit(tab, "#co")["kind"] == "color" and hit(tab, "#co")["value"] == "#ff0000"
    assert hit(tab, "#dl") is None                             # a field with suggestions keeps its touch: the phone types in it (its sheet is a button)
    main(tab, "document.getElementById('dl').focus()")
    assert ctl(tab, "activeInfo()")["kind"] == "list"
    lst = ctl(tab, "active()")
    assert lst["kind"] == "list" and [(o["v"], o["t"]) for o in lst["options"]] == [("Paris", "Paris, France"), ("Lyon", "")]   # no label: the sheet shows the value
    assert ctl(tab, f"describeId({lst['id']})")["kind"] == "list"
    main(tab, "document.activeElement.blur()")
    assert hit(tab, "#fi")["kind"] == "file"                   # blocked by the page, never forwarded: a chooser nobody can see freezes the window
    for sel in ("#multi", "#sized", "#dis", "#txt"):           # drawn in the page, disabled, or just a text field: the touch goes through
        assert hit(tab, sel) is None, sel
    assert ctl(tab, "hit(440, 790)") is None


def test_a_label_points_to_its_control_and_a_select_in_a_frame_of_the_site_is_found(tab):
    assert hit(tab, "#lab")["kind"] == "date"                  # a touch on the label of a date field
    fx, fy, fw, fh = main(tab, "(() => { const r = document.getElementById('fr').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()")
    found = ctl(tab, f"hit({fx + 20}, {fy + 15})")
    assert found and found["kind"] == "select" and [o["t"] for o in found["options"]] == ["x", "y"]


def test_a_choice_goes_through_the_native_setter_and_the_sites_listeners_hear_it(tab):
    c = hit(tab, "#cc")
    r = ctl(tab, f"apply({c['id']}, {json.dumps({'index': 1})})")
    assert r["ok"] and r["index"] == 1 and r["text"] == "+33 法国"
    seen = main(tab, "window.__seen")
    assert seen == ["input", "change:33"]                      # input then change, and the instance's own `value` (React's tracker) never used
    assert main(tab, "document.getElementById('wrap').getAttribute('data-content')") == "+33"   # what the page then displays
    assert ctl(tab, f"read({c['id']})")["index"] == 1
    assert ctl(tab, f"apply({c['id']}, {json.dumps({'index': 99})})")["ok"] is False


def test_the_other_controls_take_a_value_and_say_what_they_kept(tab):
    d = hit(tab, "#dt")
    assert ctl(tab, f"apply({d['id']}, {json.dumps({'value': '2026-12-25'})})")["value"] == "2026-12-25"
    assert ctl(tab, f"apply({d['id']}, {json.dumps({'value': 'garbage'})})")["value"] == ""   # the browser refused it: the page is told, not us
    co = hit(tab, "#co")
    assert ctl(tab, f"apply({co['id']}, {json.dumps({'value': '#00ff00'})})")["value"] == "#00ff00"
    main(tab, "document.getElementById('dl').focus()")
    dl = ctl(tab, "active()")
    assert ctl(tab, f"apply({dl['id']}, {json.dumps({'value': 'Paris'})})")["value"] == "Paris"
    main(tab, "document.activeElement.blur()")


def test_the_focused_control_is_found(tab):
    main(tab, "document.getElementById('cc').focus()")
    a = ctl(tab, "active()")
    assert a["kind"] == "select" and ctl(tab, "activeId()") == a["id"]
    main(tab, "document.activeElement.blur()")
    assert ctl(tab, "active()") is None and ctl(tab, "activeId()") == 0 and ctl(tab, "activeInfo()") is None
    main(tab, "document.getElementById('txt').focus()")
    assert ctl(tab, "active()") is None                        # a text field is not intercepted: the phone's keyboard types in it


def test_a_label_only_redirects_when_nothing_interactive_lies_between(tab):
    """The HTML rule: a touch on a phone field or a link inside the label of a select is that field or that link, not the select."""
    assert hit(tab, "#wtel") is None and hit(tab, "#wlink") is None
    x, y, w, h = main(tab, "(() => { const r = document.getElementById('wrapl').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()")
    found = ctl(tab, f"hit({x + w - 6}, {y + h - 6})")         # the label's own empty corner: its control, the select
    assert found and found["kind"] == "select" and [o["t"] for o in found["options"]] == ["a", "b"]


def test_disabled_read_only_and_hidden_are_left_alone(tab):
    assert hit(tab, "#fsd") is None and hit(tab, "#ro") is None  # under a disabled fieldset, read-only
    og = hit(tab, "#og")
    assert [o["t"] for o in og["options"]] == ["x", "y"] and [o["d"] for o in og["options"]] == [True, False]   # the hidden one is not offered, the disabled one is marked
    assert ctl(tab, f"apply({og['id']}, {json.dumps({'index': 0})})")["ok"] is False                           # an option of a disabled optgroup
    assert ctl(tab, f"apply({og['id']}, {json.dumps({'index': 2})})")["ok"] is False                           # a hidden option
    assert ctl(tab, f"apply({og['id']}, {json.dumps({'index': 1})})")["ok"] is True


def test_a_control_that_is_not_open_is_not_reported_open(tab):
    main(tab, "document.getElementById('cc').focus()")
    assert ctl(tab, "openActive()") is False                    # Escape is only sent to a control that has its widget open
    main(tab, "document.activeElement.blur()")
    assert ctl(tab, "openActive()") is False


# ---- 2026-12-30: the form the take-over page frames on a phone ----

def test_the_form_to_frame_is_the_one_with_the_tasks_button(tab):
    main(tab, """(() => { document.body.insertAdjacentHTML('beforeend', `<div id=fb><button style="position:absolute;left:10px;top:10px">Publish it</button>
<div role=dialog style="position:absolute;left:300px;top:60px;width:400px;height:300px"><textarea style="width:360px;height:80px"></textarea><p>Everyone can reply</p>
<button style="display:block">Publish it</button></div></div>`); scrollTo(0, 0); })()""")
    x, y, w, h = ctl(tab, 'formBox("Publish it")')
    assert 285 <= x <= 300 and 45 <= y <= 60 and 370 <= w <= 424 and h <= 330   # the dialog, not the menu's button of the same name
    main(tab, "document.querySelector('#fb [role=dialog]').remove()")
    x, y, w, h = ctl(tab, 'formBox("Publish it")')
    assert x < 20 and y < 20
    main(tab, "document.getElementById('fb').remove()")


# ---- 2026-11-21: where the phone's keyboard goes (the take-over page's relay) ----

FIELDS = """<input id=tel type=tel name="fm-sms-login-id" style="position:absolute;left:0;top:500px;width:200px;height:30px">
<input id=pw type=password style="position:absolute;left:0;top:540px;width:200px;height:30px">
<input id=code name="sms_code" style="position:absolute;left:0;top:580px;width:200px;height:30px">
<input id=user name="loginId" enterkeyhint="next" style="position:absolute;left:0;top:620px;width:200px;height:30px">
<input id=num inputmode="numeric" autocomplete="one-time-code" style="position:absolute;left:0;top:660px;width:200px;height:30px">
<input id=far style="position:absolute;left:0;top:3000px;width:200px;height:30px">"""


def test_the_field_map_says_what_each_field_wants_from_the_phones_keyboard(tab):
    main(tab, f"document.body.insertAdjacentHTML('beforeend', {json.dumps(FIELDS)})")
    m = ctl(tab, "fields()")
    assert [m["w"], m["h"]] == main(tab, "[innerWidth, innerHeight]")   # the layout's size (980 here, no viewport tag): the page maps a touch onto these boxes
    by = {tuple(f[:2]): f for f in m["f"]}
    tel, pw, code, user, num = (by[(0, y)] for y in (500, 540, 580, 620, 660))
    assert tel[4:8] == ["t", "tel", "tel", 0]                   # « fm-sms-login-id » is Taobao's phone field: its type wins over « sms »
    assert pw[4:7] == ["t", "password", "current-password"]
    assert code[4:8] == ["t", "text", "one-time-code", 1]       # a code: digits, the phone may offer the SMS
    assert user[4:7] == ["t", "text", "username"] and user[8] == "next"   # the page's own Enter label is kept
    assert num[6:8] == ["one-time-code", 1]
    assert not any(f[1] == 3000 for f in m["f"])                # off screen: not offered
    assert any(f[4] == "c" and f[5] == "select" for f in m["f"])   # the native controls too (their touch opens the sheet)
    main(tab, "document.getElementById('pw').focus()")
    a = ctl(tab, "field()")
    assert a["kind"] == "password" and a["rect"][:2] == [0, 540] and a["empty"] is True
    assert ctl(tab, "fields()")["a"]["id"] == a["id"]
    main(tab, "document.activeElement.blur()")
    assert ctl(tab, "field()") is None


def test_an_older_script_left_in_the_world_is_replaced(tab):
    """The world of a given name is shared by every connection (measured 2026-11-21): a tab that still holds the script of an earlier
    service must get this one, or the new calls answer nothing."""
    tab.call("Runtime.evaluate", expression="self.jevCtl = {hit: () => null}", contextId=tab.ctx)
    assert ctl(tab, "fields()") is None                         # not this version: the caller puts the script in
    tab.call("Runtime.evaluate", expression=controls.script(), contextId=tab.ctx)
    assert ctl(tab, "fields()")["w"] == main(tab, "innerWidth")
    tab.call("Runtime.evaluate", expression=controls.script(), contextId=tab.ctx)   # the same version twice: kept, not rebuilt
    assert ctl(tab, "field()") is None




WIDE = """<!doctype html><html><head><meta name=viewport content="width=device-width, initial-scale=1, maximum-scale=1"></head>
<body style="margin:0"><div id=box class="login-content nc-outer-box" style="position:absolute;left:50%;margin-left:-381px;width:762px;height:400px;background:#eee"><input id=tel type=tel style="width:200px">
  <div class="fm-field baxia-container-wrapper" style="margin:40px 0 0 40px;width:300px;height:40px"><div id=nc_1_wrapper style="height:34px"></div></div></div>
<a href=#main style="position:absolute;left:-9999px;top:0;width:120px;height:20px">Skip to content</a>
<div style="position:absolute;top:420px;left:20px;width:200px;height:60px;overflow:hidden"><div style="position:relative;left:-150px;width:400px;height:60px">slides</div></div>
</body></html>"""


def fresh_tab(port, url):
    b = CDP(port)
    target = b.call("Target.createTarget", url="about:blank")["targetId"]
    b.close()
    c = CDP(port, timeout=20, target=target)
    c.target = target
    c.call("Page.enable")
    c.call("Emulation.setDeviceMetricsOverride", width=448, height=800, deviceScaleFactor=1, mobile=True)
    c.call("Page.navigate", url=url)
    time.sleep(0.8)
    frame = c.call("Page.getFrameTree")["frameTree"]["frame"]["id"]
    c.ctx = c.call("Page.createIsolatedWorld", frameId=frame, worldName=controls.WORLD)["executionContextId"]
    c.call("Runtime.evaluate", expression=controls.script(), contextId=c.ctx)
    return c


def close_tab(port, c):
    c.close()
    b = CDP(port)
    b.call("Target.closeTarget", targetId=c.target)
    b.close()


def test_the_layout_says_what_the_screen_cuts_on_both_sides(tab, same_page_site):
    """Taobao's 1688 login (task 874, 2026-11-22): a 762 px box at left 50% with a negative margin. On a 448 px phone it starts at -157,
    which no scroll reaches, and its captcha with it. A skip link parked at -9999 px and slides clipped by their own box are not cut."""
    same_page_site.body = WIDE.encode()
    c = fresh_tab(tab.port, same_page_site.base + "/?redirect_url=https%3A%2F%2Fs.1688.com%2F_____tmd_____%2Fpage")
    try:
        m = ctl(c, "layout()")
        assert m["resp"] and m["left"] == -157 and m["sw"] - m["cw"] == 157
        caps = ctl(c, "fields()")
        assert caps["cap"] and [40 - 157, 300, 40] in [[b[0], b[2], b[3]] for b in caps["caps"]]   # the captcha's box where it is (cut)
        assert all(b[2] < 448 for b in caps["caps"])   # neither the login box (it holds a field) nor the page (its query string names a frame)
        c.call("Emulation.setDeviceMetricsOverride", width=762, height=1360, deviceScaleFactor=1, mobile=True)
        time.sleep(0.2)
        m = ctl(c, "layout()")
        assert m["left"] == 0 and m["sw"] == m["cw"] == 762                  # at its own width nothing is cut
    finally:
        close_tab(tab.port, c)


def test_a_captchas_own_frame_is_one_box_whole(tab, same_page_site):
    same_page_site.body = b"<!doctype html><p>slide to verify</p>"
    c = fresh_tab(tab.port, same_page_site.base + "/_____tmd_____/punish?x=5")
    try:
        f = ctl(c, "fields()")
        assert f["cap"] and f["caps"][0][:2] == [0, 0] and f["caps"][0][2] == f["w"]   # the whole page is the captcha
    finally:
        close_tab(tab.port, c)


def test_the_desktop_layout_production_uses_cuts_nothing_and_a_scroll_is_no_cut(tab, same_page_site):
    """Review of 2026-11-22: the cut was checked with mobile=True only, production lays a desktop page out with mobile=False; and a page
    scrolled sideways counted what the scroll moved left of the screen as cut (it can be scrolled back)."""
    same_page_site.body = WIDE.encode()
    c = fresh_tab(tab.port, same_page_site.base + "/")
    try:
        c.call("Emulation.setScrollbarsHidden", hidden=True)
        c.call("Emulation.setDeviceMetricsOverride", width=762, height=1360, deviceScaleFactor=1, mobile=False)
        time.sleep(0.2)
        m = ctl(c, "layout()")
        assert m["left"] == 0 and m["sw"] == m["cw"] == 762 and m["t0"] > 0
        c.call("Emulation.setDeviceMetricsOverride", width=448, height=800, deviceScaleFactor=1, mobile=False)
        time.sleep(0.2)
        main(c, "document.body.insertAdjacentHTML('beforeend', '<div style=\"position:absolute;left:0;top:600px;width:1400px;height:10px\"></div>'); scrollTo(200, 0); true")
        time.sleep(0.2)
        m = ctl(c, "layout()")
        assert main(c, "scrollX") == 200 and m["left"] == -157   # the 762 box, not the scroll on top of it
    finally:
        close_tab(tab.port, c)


def test_a_captcha_is_told_by_its_class_names_own_start_and_by_its_fields(tab, same_page_site):
    """Review of 2026-11-22: [class*="nc-"] matched Tailwind's zinc-900 and btn-sync-now; a text captcha box (an image and its code
    field) stopped counting as a captcha with the form rule; a range input can be the slider itself."""
    same_page_site.body = ("<!doctype html><body style='margin:0'><header class='bg-zinc-900' style='height:60px'>x</header>"
                           "<button class='btn-sync-now' style='width:100px;height:40px'>sync</button>"
                           "<div class='captcha-box' style='width:200px;height:80px'><img style='width:100px;height:40px'><input name=captcha_code></div>"
                           "<div class='slide-captcha' style='width:300px;height:40px'><input type=range></div>"
                           "<div class='login-content nc-outer-box' style='width:300px;height:100px'><input name=phone placeholder=phone><input name=smscode placeholder=code></div>"
                           "</body>").encode()
    c = fresh_tab(tab.port, same_page_site.base + "/")
    try:
        boxes = [tuple(b[2:]) for b in ctl(c, "fields()")["caps"]]
        assert (200, 80) in boxes and (300, 40) in boxes          # the text captcha and the range slider are captchas
        assert (448, 60) not in boxes and (100, 40) not in boxes  # zinc-900 and sync-now are not
        assert (300, 100) not in boxes                           # the login box holds a phone field: the form, not the captcha
    finally:
        close_tab(tab.port, c)
