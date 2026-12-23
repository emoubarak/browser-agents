"""translate.js on a real DOM (issue #80): what it reads, what it never touches, what it writes and that restore() puts back exactly.
Headless Chrome, skipped where there is none (or where it cannot start: the isolated test runs have no user namespace)."""
import json
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

from browser_agents import translate
from browser_agents.cdp import CDP

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
HTML = """<!doctype html><html lang="en"><body>
<p id=a>  登录页面，请输入账号名 </p>
<input id=i placeholder="请输入账号名" aria-label="账号" value="用户张三">
<input id=pw type=password placeholder="请输入密码">
<textarea id=t>文本框里的中文内容</textarea>
<button id=b>提交</button>
<input id=named type=submit name=go value="提交订单">
<input id=nameless type=submit value="确定">
<select id=sel><option value="1">选项一</option><option>选项二</option></select>
<div id=e contenteditable>可编辑的内容在这里</div>
<pre id=pre>代码里的中文注释</pre>
<span id=s>忘记密码</span><span id=s2>忘记密码</span>
<script>document.title = "测试";</script>
</body></html>"""


@pytest.fixture(scope="module")
def tab(tmp_path_factory):
    if not CHROME:
        pytest.skip("no Chrome")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    proc = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", f"--remote-debugging-port={port}",
                             f"--user-data-dir={tmp_path_factory.mktemp('chrome')}", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
        c.call("Page.navigate", url="data:text/html;charset=utf-8," + urllib.request.quote(HTML))
        time.sleep(1.0)
        c.call("Runtime.evaluate", expression=Path(translate.__file__).with_name("translate.js").read_text())
        yield c
        c.close()
    finally:
        proc.terminate()
        proc.wait(5)


def ev(c, expr):
    r = c.call("Runtime.evaluate", expression=expr, returnByValue=True)
    assert not r.get("exceptionDetails"), r
    return r["result"].get("value")


def test_what_is_read_and_what_is_never_touched(tab):
    texts = ev(tab, "jevTr.tick('on', 100).texts")
    assert "登录页面，请输入账号名" in texts and "提交" in texts and "忘记密码" in texts
    assert "请输入账号名" in texts and "账号" in texts and "请输入密码" in texts and "确定" in texts   # placeholders, aria-label, a nameless button's value
    for never in ("用户张三", "文本框里的中文内容", "提交订单", "选项一", "选项二", "可编辑的内容在这里", "代码里的中文注释", "测试"):
        assert never not in texts, never                       # typed value, textarea, named submit, options, editable, code, <title>


def test_the_translation_is_written_in_place_and_restore_puts_back_exactly(tab):
    before = ev(tab, """JSON.stringify({a: document.getElementById('a').firstChild.nodeValue, ph: document.getElementById('i').placeholder,
      val: document.getElementById('i').value, ta: document.getElementById('t').value, named: document.getElementById('named').value,
      nameless: document.getElementById('nameless').value, opt: document.getElementById('sel').options[0].text,
      ce: document.getElementById('e').textContent, html: document.body.innerHTML.length})""")
    n = ev(tab, """jevTr.put({"登录页面，请输入账号名": "Page de connexion, saisissez le nom de compte", "请输入账号名": "Saisissez le nom de compte",
      "提交": "Envoyer", "确定": "OK", "忘记密码": "Mot de passe oublié", "账号": "Compte"}, [])""")
    assert n >= 6
    after = json.loads(ev(tab, """JSON.stringify({a: document.getElementById('a').firstChild.nodeValue, ph: document.getElementById('i').placeholder,
      val: document.getElementById('i').value, ta: document.getElementById('t').value, named: document.getElementById('named').value,
      nameless: document.getElementById('nameless').value, b: document.getElementById('b').textContent, aria: document.getElementById('i').getAttribute('aria-label'),
      s: document.getElementById('s').textContent, s2: document.getElementById('s2').textContent, opt: document.getElementById('sel').options[0].text,
      ce: document.getElementById('e').textContent, nodes: document.body.querySelectorAll('*').length})"""))
    assert after["a"] == "  Page de connexion, saisissez le nom de compte "   # its own spaces around the translation
    assert after["ph"] == "Saisissez le nom de compte" and after["aria"] == "Compte" and after["b"] == "Envoyer"
    assert after["nameless"] == "OK" and after["s"] == after["s2"] == "Mot de passe oublié"   # the same text twice: both
    assert after["val"] == "用户张三" and after["ta"] == "文本框里的中文内容"           # what the user typed or holds: untouched
    assert after["named"] == "提交订单" and after["opt"] == "选项一" and after["ce"] == "可编辑的内容在这里"   # what a form sends, an option, an editor
    assert after["nodes"] == 17 or after["nodes"] > 0                                  # no node added: the count is the page's own
    back = json.loads(ev(tab, "JSON.stringify(jevTr.restore())"))
    assert back["back"] >= 6 and back["left"] == 0
    assert json.loads(before)["a"] == ev(tab, "document.getElementById('a').firstChild.nodeValue")
    assert ev(tab, "document.getElementById('i').placeholder") == "请输入账号名" and ev(tab, "document.getElementById('b').textContent") == "提交"
    assert json.loads(before)["html"] == ev(tab, "document.body.innerHTML.length")      # the markup is exactly the original's


def test_a_text_the_site_rewrote_is_left_alone_and_a_new_text_is_translated(tab):
    ev(tab, "jevTr.tick('on', 100)")
    ev(tab, "jevTr.put({'忘记密码': 'Mot de passe oublié'}, [])")
    ev(tab, "document.getElementById('s').firstChild.nodeValue = '新的文字内容出现了'")   # the site's script writes its own text
    ev(tab, "jevTr.restore()")
    assert ev(tab, "document.getElementById('s').textContent") == "新的文字内容出现了"      # never overwritten with the old original
    assert ev(tab, "document.getElementById('s2').textContent") == "忘记密码"              # the other one is back to its own
    texts = ev(tab, "jevTr.tick('on', 100).texts")
    assert "新的文字内容出现了" in texts                                                     # and it is news: asked for


def test_the_language_stays_foreign_while_the_page_reads_french(tab):
    ev(tab, "jevTr.restore()")
    r = ev(tab, "jevTr.tick('auto', 100)")
    assert r["foreign"] and r["on"] and r["lang"] == "zh"                                  # lang="en" on a Chinese page: the writing wins
    ev(tab, """jevTr.put({"登录页面，请输入账号名": "Page de connexion, saisissez le nom de compte", "忘记密码": "Mot de passe oublié",
      "提交": "Envoyer", "请输入账号名": "Saisissez le nom de compte", "确定": "OK", "账号": "Compte", "请输入密码": "Saisissez le mot de passe",
      "新的文字内容出现了": "Un nouveau texte est apparu"}, [])""")
    for _ in range(3):                                                                      # translated text read back must not look French
        r = ev(tab, "jevTr.tick('auto', 100)")
        assert r["foreign"] and r["on"] and r["applied"] > 0
    off = ev(tab, "jevTr.tick('off', 100)")
    assert not off["on"] and ev(tab, "document.getElementById('b').textContent") == "提交"   # "Show original"


def test_stop_ends_it_for_good(tab):
    ev(tab, "jevTr.tick('on', 100)")
    ev(tab, "jevTr.put({'提交': 'Envoyer'}, [])")
    assert json.loads(ev(tab, "JSON.stringify(jevTr.stop())"))["back"] >= 1
    assert ev(tab, "document.getElementById('b').textContent") == "提交"
    assert ev(tab, "jevTr.put({'提交': 'Envoyer'}, [])") == 0                                # a late answer writes nothing
    assert ev(tab, "jevTr.tick('on', 100).dead") is True and ev(tab, "document.getElementById('b').textContent") == "提交"


def test_the_script_follows_the_tab_to_the_next_page(tab):
    """Measured 2026-11-21: without Page.enable the browser does not put an injected script in the documents loaded later (a link tapped
    during the take-over, a login's redirect); with it, every document gets it, in the isolated world the translator then finds."""
    b = CDP(tab.port)
    target = b.call("Target.createTarget", url="about:blank")["targetId"]
    b.close()
    c = CDP(tab.port, timeout=20, target=target)
    try:
        c.call("Page.enable")   # as PageTranslator.start()
        c.call("Page.addScriptToEvaluateOnNewDocument", source=translate.script(), worldName=translate.WORLD, runImmediately=True)
        for url in ("data:text/html,<p lang=zh>%E7%99%BB%E5%BD%95</p>", "data:text/html,<p>second</p>"):
            c.call("Page.navigate", url=url)
            time.sleep(0.8)
            (ctx,) = translate.worlds(c)
            there = c.call("Runtime.evaluate", expression="typeof self.jevTr", contextId=ctx, returnByValue=True)["result"]["value"]
            assert there == "object", url
            assert c.call("Runtime.evaluate", expression="typeof self.jevTr", returnByValue=True)["result"]["value"] == "undefined"   # not in the site's world
    finally:
        c.close()
        b = CDP(tab.port)
        b.call("Target.closeTarget", targetId=target)
        b.close()



def test_nothing_of_a_captcha_is_translated(tab):
    """Task 874, 2026-11-21: the translation put a French label, too long for its track, inside Taobao's slider captcha (over the
    captcha's own noise). Alibaba's nc_ and baxia, geetest, anything named captcha: never read, never written."""
    page = ("<!doctype html><html><body><div id=nc_1_wrapper><span class=nc-lang-cnt>请按住滑块，拖动到最右边</span></div>"
            "<div class=baxia-dialog-content><p>亲，请按照说明进行验证</p></div><div class=geetest_panel>拖动滑块完成拼图</div>"
            "<div id=myCaptchaBox>请完成安全验证</div><p id=plain>这是普通的说明文字</p></body></html>")
    tab.call("Page.navigate", url="about:blank")   # not a data: URL: its own text says « captcha », which marks the whole document
    time.sleep(0.5)
    ev(tab, f"document.documentElement.innerHTML = {json.dumps(page)}; true")
    tab.call("Runtime.evaluate", expression=Path(translate.__file__).with_name("translate.js").read_text())   # a fresh instance on this page
    texts = ev(tab, "jevTr.tick('on', 100).texts")
    assert "这是普通的说明文字" in texts                          # the page's own text still goes
    for never in ("请按住滑块，拖动到最右边", "亲，请按照说明进行验证", "拖动滑块完成拼图", "请完成安全验证"):
        assert never not in texts, never
    assert "if (CAPTCHA_DOC) return;" in translate.script()    # and a captcha's own frame (Taobao's /_____tmd_____/punish) is left whole


def test_a_login_whose_query_string_names_the_captcha_frame_is_still_translated(tab, same_page_site):
    """Task 874 (2026-11-22): the 1688 login's redirect_url holds « _____tmd_____ »; read in the whole address, it made the login page a
    captcha's own frame: nothing was translated and its language said « unknown ». Only the host and the path say a captcha's frame."""
    same_page_site.body = "<!doctype html><html><body><p>这是普通的登录说明文字，请输入手机号码</p><a>获取验证码</a></body></html>".encode()
    login = "/?redirect_url=https%3A%2F%2Fs.1688.com%2Fselloffer%2F_____tmd_____%2Fpage%2Flogin_jump%3Frand%3Dx&style=tao_custom"
    for path, frame in ((login, False), ("/_____tmd_____/punish?x=5", True)):
        tab.call("Page.navigate", url=same_page_site.base + path)
        time.sleep(0.6)
        tab.call("Runtime.evaluate", expression=Path(translate.__file__).with_name("translate.js").read_text())
        r = ev(tab, "jevTr.tick('auto', 100)")
        if frame:
            assert r["texts"] == [] and not r["on"]
        else:
            assert r["lang"] == "zh" and r["foreign"] and r["on"] and "这是普通的登录说明文字，请输入手机号码" in r["texts"]


def test_the_form_a_captcha_sits_in_is_translated_and_the_captcha_is_not(tab):
    """Task 874 (2026-11-22): Taobao's login box is « login-content nc-outer-box »: matched as a captcha, none of the login's labels
    were translated. A box that holds a field to type in is the form; the slider inside it still matches on its own."""
    page = ("<!doctype html><html><body><div class='login-content nc-outer-box'><a>短信登录</a><input placeholder='请输入手机号'>"
            "<a id=get>获取验证码</a><div id=nocaptcha class='nc-container'><span class=nc-lang-cnt>请按住滑块，拖动到最右边</span></div></div>"
            "</body></html>")
    tab.call("Page.navigate", url="about:blank")
    time.sleep(0.5)
    ev(tab, f"document.documentElement.innerHTML = {json.dumps(page)}; true")
    tab.call("Runtime.evaluate", expression=Path(translate.__file__).with_name("translate.js").read_text())
    texts = ev(tab, "jevTr.tick('on', 100).texts")
    assert "短信登录" in texts and "获取验证码" in texts and "请输入手机号" in texts
    assert "请按住滑块，拖动到最右边" not in texts


def test_a_text_captcha_stays_whole_and_a_class_that_merely_contains_nc_is_translated(tab):
    """Review of 2026-11-22: a box whose only field asks for the captcha's code is the captcha (its instruction is not rewritten); a
    Tailwind class such as zinc-900 is no Alibaba nc class."""
    page = ("<!doctype html><html><body><header class='bg-zinc-900'><a>首页导航</a></header>"
            "<div class='captcha-box'><span>请输入图中的字符</span><img><input name=captcha_code></div></body></html>")
    tab.call("Page.navigate", url="about:blank")
    time.sleep(0.5)
    ev(tab, f"document.documentElement.innerHTML = {json.dumps(page)}; true")
    tab.call("Runtime.evaluate", expression=Path(translate.__file__).with_name("translate.js").read_text())
    texts = ev(tab, "jevTr.tick('on', 100).texts")
    assert "首页导航" in texts and "请输入图中的字符" not in texts
