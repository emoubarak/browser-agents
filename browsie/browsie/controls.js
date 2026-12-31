// The take-over page's native controls (remote.py, controls.py; issue #84), page side.
//
// Chrome draws the list of a <select>, the picker of a date, a time or a color, and the suggestions of a datalist in a widget of its
// own, outside the page: the phone's screenshots never contain it, so a touch on « +86 ⇕ » opened a list nobody could see. The
// take-over page therefore asks the tab, before it sends a touch, what is under the finger; for these controls it sends no
// touch (the native widget never opens) and shows its own sheet on the phone, then applies the choice here.
//
// Runs in an ISOLATED world of the task's tab (Page.createIsolatedWorld, no Runtime.enable): the site sees none of it. It reads and
// writes the page's DOM only: a choice goes through the NATIVE setter of the element's prototype (the site's own overrides of
// `value`, which React installs on the instance, are bypassed on purpose: its tracker then sees a change) and is followed by the
// events `input` and `change`, which React, Vue and plain listeners all wait for.
// It also maps the text fields on screen (fields(), field()): where the phone's keyboard must type, and what kind of field it is.
(() => {
  // the world of a given name is the same for every connection (measured 2026-11-21: a second Page.createIsolatedWorld("jevctl") returns
  // the context that already holds the script): an older version left there by an earlier service is replaced, never kept
  const V = "__JEVCTL_VERSION__";
  if (self.jevCtl && self.jevCtl.v === V) return;
  const refs = new Map();   // id → WeakRef(element)
  let seq = 0;
  const idOf = el => {
    for (const [id, ref] of refs) if (ref.deref() === el) return id;
    refs.set(++seq, new WeakRef(el));
    return seq;
  };
  const DATEISH = new Set(["date", "time", "datetime-local", "month", "week"]);
  const TEXTISH = new Set(["text", "search", "url", "tel", "email", ""]);
  const clean = (s, n) => String(s == null ? "" : s).replace(/\s+/g, " ").trim().slice(0, n);

  // what kind of control opens outside the page, or null: tag names and types as strings (an element of a frame is of another
  // realm: `instanceof` would fail on it)
  function kindOf(el) {
    if (!el || !el.tagName) return null;
    try { if (el.matches(":disabled") || el.readOnly) return null; } catch (e) { if (el.disabled || el.readOnly) return null; }   // also under a disabled <fieldset>
    if (el.tagName === "SELECT") return !el.multiple && !(el.size > 1) ? "select" : null;   // a list shown in the page is the page's own
    if (el.tagName !== "INPUT") return null;
    const t = (el.type || "").toLowerCase();
    if (DATEISH.has(t) || t === "color" || t === "file") return t;
    if (TEXTISH.has(t) && el.list && el.list.options && el.list.options.length) return "list";
    return null;
  }

  const optionOff = o => { try { return o.matches(":disabled"); } catch (e) { return o.disabled; } }   // also an option of a disabled <optgroup>
  const labelOf = el => clean(el.getAttribute("aria-label") || (el.labels && el.labels[0] ? el.labels[0].textContent : "") || el.getAttribute("title"), 60);

  function describe(el) {
    const kind = kindOf(el);
    if (!kind) return null;
    const out = {id: idOf(el), kind, label: labelOf(el)};
    if (kind === "select") {
      out.current = el.selectedIndex;
      out.options = [...el.options].slice(0, 5000).map((o, i) => ({i, o})).filter(x => !x.o.hidden).map(({i, o}) => ({i, t: clean(o.text, 120),
        g: o.parentElement && o.parentElement.tagName === "OPTGROUP" ? clean(o.parentElement.label, 60) : "", d: optionOff(o)}));
    } else if (kind === "list") {
      out.value = el.value;
      out.options = [...el.list.options].slice(0, 500).map(o => ({v: o.value, t: clean(o.label || o.textContent, 120)}));
    } else if (kind !== "file") {
      out.value = el.value; out.min = el.min || ""; out.max = el.max || ""; out.step = el.step || "";
    }
    return out;
  }

  // the element under a point of the viewport, going down into the frames of the same site
  function at(doc, x, y, depth) {
    const el = doc.elementFromPoint(x, y);
    if (!el) return null;
    if ((el.tagName === "IFRAME" || el.tagName === "FRAME") && depth < 4) {
      try {
        const d = el.contentDocument, r = el.getBoundingClientRect();
        if (d) return at(d, x - r.left - el.clientLeft, y - r.top - el.clientTop, depth + 1) || el;
      } catch (e) { /* another site's frame: not ours */ }
    }
    return el;
  }
  // the control itself, or the one its <label> activates: only when nothing interactive lies between the touched element and the label
  // (a phone field or a link inside the label of a select is that field or that link, not the select: the HTML rule)
  const INTERACTIVE = "a[href],button,input,select,textarea,summary,[contenteditable],[tabindex]";
  const controlOf = el => {
    if (!el) return null;
    if (kindOf(el)) return el;
    const lab = el.closest ? el.closest("label") : null;
    if (!lab || !lab.control || !kindOf(lab.control)) return null;
    for (let n = el; n && n !== lab; n = n.parentElement) if (n.matches && n.matches(INTERACTIVE)) return null;
    return lab.control;
  };

  function activeEl(doc, depth) {
    const a = doc.activeElement;
    if (a && (a.tagName === "IFRAME" || a.tagName === "FRAME") && depth < 4) {
      try { if (a.contentDocument) return activeEl(a.contentDocument, depth + 1) || a; } catch (e) { /* not ours */ }
    }
    return a;
  }

  const read = el => el.tagName === "SELECT"
    ? {index: el.selectedIndex, text: clean(el.options[el.selectedIndex] ? el.options[el.selectedIndex].text : "", 120), value: el.value}
    : {value: el.value};

  const known = id => { const ref = refs.get(id), el = ref && ref.deref(); return el && el.isConnected ? el : null; };

  // which page this is, for the take-over page to frame each one once: this document and its address, as a number (nothing of it is told)
  function pageKey() {
    let h = 0;
    for (const ch of performance.timeOrigin + location.href) h = (h * 31 + ch.charCodeAt(0)) | 0;
    return h >>> 0;
  }

  // ---- text fields: where the phone's keyboard goes (the take-over page's relay, remote.html) ----
  // A field the human types in: what the relay must be (password, email, tel, numeric, plain text) and what the phone's password
  // manager or keyboard may offer (autocomplete). Read from the field itself first, then from its name, id and placeholder.
  const TYPED = new Set(["text", "search", "email", "tel", "url", "password", "number", ""]);
  function editable(el) {
    if (!el || !el.tagName) return false;
    try { if (el.matches(":disabled")) return false; } catch (e) { if (el.disabled) return false; }
    if (el.readOnly) return false;
    if (el.tagName === "TEXTAREA") return true;
    if (el.tagName === "INPUT") return TYPED.has((el.type || "").toLowerCase());
    return !!el.isContentEditable;
  }
  const AC = new Set(["username", "current-password", "new-password", "email", "tel", "tel-national", "one-time-code", "name", "given-name",
    "family-name", "street-address", "postal-code", "address-level2", "country-name", "organization", "off"]);
  function fieldKind(el) {
    const t = el.tagName === "INPUT" ? (el.type || "text").toLowerCase() : el.tagName === "TEXTAREA" ? "textarea" : "editable";
    const own = String(el.getAttribute("autocomplete") || "").toLowerCase().split(/\s+/).filter(x => AC.has(x)).pop() || "";
    const words = [el.name, el.id, el.getAttribute("placeholder"), el.getAttribute("aria-label")].join(" ").toLowerCase();
    let ac = own;
    if (!ac) {   // the field's type first (Taobao's phone field is « fm-sms-login-id », a tel: not a code), then its words
      if (t === "password") ac = "current-password";
      else if (t === "email") ac = "email";
      else if (t === "tel") ac = "tel";
      else if (/\botp\b|one.?time|(sms|verif\w*|auth|security|check)[-_ ]?code|\bcode\b|captcha|验证码|校验码|动态码|短信码/.test(words)) ac = "one-time-code";
      else if (/e-?mail|邮箱/.test(words)) ac = "email";
      else if (/phone|mobile|手机|电话/.test(words)) ac = "tel";
      else if (/user|login|account|nick|ident|账号|账户|用户名|会员名/.test(words)) ac = "username";
    }
    const im = String(el.inputMode || el.getAttribute("inputmode") || "").toLowerCase();
    const numeric = t === "number" || im === "numeric" || im === "decimal" || ac === "one-time-code";
    // what the page asked of a phone's keyboard itself (as Kernel's live focus does): its Enter key's label
    const ek = String(el.enterKeyHint || el.getAttribute("enterkeyhint") || "").toLowerCase();
    return {kind: t, ac, numeric, ek: ["enter", "done", "go", "next", "previous", "search", "send"].includes(ek) ? ek : ""};
  }
  // frames of the same site, with the offset of their box in the top page's viewport
  function docs(doc, ox, oy, depth, out) {
    out.push([doc, ox, oy]);
    if (depth >= 3) return out;
    for (const f of doc.querySelectorAll("iframe,frame")) {
      try { const d = f.contentDocument; if (!d) continue; const r = f.getBoundingClientRect();
        if (r.width && r.height) docs(d, ox + r.left + f.clientLeft, oy + r.top + f.clientTop, depth + 1, out); } catch (e) { /* another site's */ }
    }
    return out;
  }
  const boxOf = (el, ox, oy) => { const r = el.getBoundingClientRect(); return [Math.round(r.left + ox), Math.round(r.top + oy), Math.round(r.width), Math.round(r.height)]; };
  function activeDoc() {   // the focused element and the offset of its frame
    let doc = document, ox = 0, oy = 0;
    for (let d = 0; d < 4; d++) {
      const a = doc.activeElement;
      if (!a || (a.tagName !== "IFRAME" && a.tagName !== "FRAME")) return [a, ox, oy];
      try { const r = a.getBoundingClientRect(); if (!a.contentDocument) return [a, ox, oy]; ox += r.left + a.clientLeft; oy += r.top + a.clientTop; doc = a.contentDocument; }
      catch (e) { return [a, ox, oy]; }
    }
    return [doc.activeElement, ox, oy];
  }
  function focusedField() {
    const [a, ox, oy] = activeDoc();
    // a frame of another site has the focus: what is in it cannot be read from here; the page offers its keyboard button, without opening it
    if (a && (a.tagName === "IFRAME" || a.tagName === "FRAME")) return {id: idOf(a), rect: boxOf(a, ox, oy), kind: "text", ac: "", numeric: false, ek: "", frame: true, empty: true};
    if (!editable(a)) return null;
    return {id: idOf(a), rect: boxOf(a, ox, oy), ...fieldKind(a), empty: !(a.isContentEditable ? (a.textContent || "").trim() : a.value)};
  }
  // every field on screen a touch would type in, and the native controls: the phone decides at the touch itself whether its keyboard
  // opens (a focus() inside the touch's own handler, which Android needs), without waiting for the server
  // a captcha on screen (Alibaba's nc_ and baxia, Taobao's punish frame, geetest, recaptcha, hcaptcha): the take-over sends sharper frames,
  // and a sideways finger is a slider drag, not a scroll
  const FIELD = "input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=reset]):not([type=image]):not([type=checkbox]):not([type=radio]):not([type=range]),textarea,select";
  // a box that matches the captcha selector but holds a field that is not the captcha's own answer (a phone number, an account, a list of
  // country codes) is the form a captcha sits in, not the captcha: Taobao's login box is « login-content nc-outer-box ». A box whose only
  // fields ask for a code (an image or text captcha: <img><input name=captcha_code>) is the captcha (review of 2026-11-22)
  const CODE = /captcha|code|验证|校验|verif/i;
  const formHost = el => [...el.querySelectorAll(FIELD)].some(f => !CODE.test([f.name, f.id, f.getAttribute("placeholder"), f.getAttribute("aria-label")].join(" ")));
  const CAPTCHA = '[id^="nc_"],[class^="nc_"],[class*=" nc_"],[class^="nc-"],[class*=" nc-"],[id*="baxia"],[class*="baxia"],[id*="captcha" i],[class*="captcha" i],[class*="geetest"],' +
    'iframe[src*="_____tmd_____"],iframe[src*="punish"],iframe[src*="captcha"],iframe[src*="recaptcha"],iframe[src*="hcaptcha"],iframe[src*="geetest"]';
  // a captcha's own document (Taobao's /_____tmd_____/punish frame): told by its host and path only, never its query string (task 874's
  // login page carries « _____tmd_____ » in its redirect_url: the whole page counted as a captcha)
  const capDoc = doc => { try { return /_____tmd_____|\/punish|captcha/i.test(doc.location.hostname + doc.location.pathname); } catch (e) { return false; } };
  // the boxes of what is a captcha on screen, in the top page's viewport: a finger that starts in one drags (a slider) even when the
  // take-over page is zoomed in, where a finger elsewhere moves the zoomed image
  function captchaBoxes() {
    const out = [];
    for (const [doc, ox, oy] of docs(document, 0, 0, 0, [])) {
      if (capDoc(doc)) { out.push([Math.round(ox), Math.round(oy), doc.documentElement.clientWidth, doc.documentElement.clientHeight]); continue; }
      for (const el of doc.querySelectorAll(CAPTCHA)) {
        if (out.length >= 12) return out;
        if (formHost(el)) continue;   // the form a captcha sits in, not the captcha
        const b = boxOf(el, ox, oy);
        if (b[2] > 20 && b[3] > 10) out.push(b);
      }
    }
    return out;
  }

  // ---- the page's width against the tab's (remote.py lays a page out at the width it needs) ----
  // What the screen cuts: past the right edge (scrollWidth over clientWidth) and left of the left edge: the leftmost visible box that the
  // edge cuts (a layout centred with left:50% and a negative margin, or a flex centring wider than the screen, starts at a negative x
  // that no scroll reaches: Taobao's 1688 login, 762 px, started at -157 on a 448 px phone). A box hidden on purpose far to the left
  // (right edge at or before 0), an invisible one, or one clipped by an ancestor that hides its overflow is not content cut by the screen.
  function clippedLeft(el, x) {
    for (let a = el.parentElement; a && a !== document.body && a !== document.documentElement; a = a.parentElement) {
      const st = getComputedStyle(a);
      if (st.overflowX !== "visible" && a.getBoundingClientRect().left > x + 0.5) return true;
      if (st.position === "fixed") return false;
    }
    return false;
  }
  function layout() {
    const de = document.documentElement, body = document.body;
    // in the document's own coordinates (+ scrollX): what a horizontal scroll put left of the screen can be scrolled back, only a negative x
    // of the document cannot
    let left = 0, n = 0;
    const sx = scrollX;
    if (body) for (const el of body.getElementsByTagName("*")) {
      if (++n > 8000) break;
      const r = el.getBoundingClientRect(), x = r.left + sx;
      if (x >= left - 0.5 || r.right + sx <= 0 || !r.width || !r.height) continue;
      if (el.checkVisibility && !el.checkVisibility({checkVisibilityCSS: true})) continue;
      if (clippedLeft(el, r.left)) continue;
      left = x;
    }
    const vp = document.querySelector("meta[name=viewport]");
    // t0: the document itself (performance.timeOrigin): a new page is a new document, an address changed by replaceState is not
    return {t0: performance.timeOrigin, href: location.href.split("#")[0].slice(0, 600), sw: de.scrollWidth, cw: de.clientWidth, iw: innerWidth, left: Math.floor(left),
            resp: /width\s*=\s*device-width/i.test(vp ? vp.getAttribute("content") || "" : "")};
  }
  function fieldMap() {
    const vw = innerWidth, vh = innerHeight, out = [];
    for (const [doc, ox, oy] of docs(document, 0, 0, 0, [])) {
      for (const el of doc.querySelectorAll("input,textarea,select,[contenteditable]")) {
        if (out.length >= 60) break;
        const k = editable(el) ? "t" : kindOf(el) ? "c" : "";
        if (!k) continue;
        const b = boxOf(el, ox, oy);
        if (b[2] < 4 || b[3] < 4 || b[0] > vw || b[1] > vh || b[0] + b[2] < 0 || b[1] + b[3] < 0) continue;
        if (el.checkVisibility && !el.checkVisibility({checkOpacity: false, checkVisibilityCSS: true})) continue;
        const f = k === "t" ? fieldKind(el) : {kind: kindOf(el), ac: "", numeric: false, ek: ""};
        out.push([...b, k, f.kind, f.ac, f.numeric ? 1 : 0, f.ek]);
      }
    }
    // the tab's size in CSS px (the page maps a touch onto these boxes) and its zoom: a desktop page shrunk on the phone (below 1) keeps the
    // wait for a double tap, which zooms the capture instead of clicking twice
    const caps = captchaBoxes();
    return {f: out, a: focusedField(), w: vw, h: vh, z: self.visualViewport ? Math.round(visualViewport.scale * 100) / 100 : 1, cap: caps.length > 0, caps};
  }

  // The form the human has to look at, in the tab's viewport ([x, y, w, h], or null when nothing stands out): the button the task named
  // (`label`: « Publish »), else the focused field, else the biggest field, then the widest parent that is still one block of the page.
  // The take-over page zooms on it when a desktop page is shown scaled down on a phone.
  const seen = el => !el.checkVisibility || el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true});
  function formBox(label) {
    const vw = innerWidth, vh = innerHeight, want = clean(label, 60).toLowerCase(), fields = [];
    const inside = b => b[2] >= 8 && b[3] >= 8 && b[0] < vw && b[1] < vh && b[0] + b[2] > 0 && b[1] + b[3] > 0;
    let btn = null;
    for (const [doc, ox, oy] of docs(document, 0, 0, 0, [])) {
      if (want) for (const el of doc.querySelectorAll("button,[role=button],input[type=submit],input[type=button],a")) {
        const said = clean(el.tagName === "INPUT" ? el.value : el.innerText || el.getAttribute("aria-label"), 60).toLowerCase();
        if (said !== want && clean(el.getAttribute("aria-label"), 60).toLowerCase() !== want) continue;
        const b = boxOf(el, ox, oy);
        // two of the same name (X's « Post » in the menu and in the composer): the one in a dialog, or in the form that has the fields
        const rank = (el.closest("dialog,[role=dialog],[aria-modal=true]") ? 2 : 0) + (el.closest("form") ? 1 : 0);
        if (inside(b) && seen(el) && (!btn || rank > btn.rank)) btn = {el, ox, oy, b, rank};
      }
      for (const el of doc.querySelectorAll("input,textarea,[contenteditable]")) {
        const b = boxOf(el, ox, oy);
        if (editable(el) && b[2] >= 40 && b[3] >= 14 && inside(b) && seen(el) && (el.type || "") !== "search" && el.getAttribute("role") !== "searchbox" &&
            !el.closest("[role=search]")) fields.push({el, ox, oy, b});
      }
    }
    const [a] = activeDoc();
    const from = btn || fields.find(f => f.el === a) || fields.sort((x, y) => y.b[2] * y.b[3] - x.b[2] * x.b[3])[0];
    if (!from) return null;
    const wide = Math.max(620, vw * 0.7);
    let box = from.b, block = null;
    for (let p = from.el.parentElement; p && p !== p.ownerDocument.body; p = p.parentElement) {
      const b = boxOf(p, from.ox, from.oy);
      if (b[2] > wide) break;
      if (b[2] >= box[2] && b[3] >= box[3]) { box = b; block = p; }
      if (p.matches("dialog,[role=dialog],[aria-modal=true],form") && b[2] >= 200) break;
    }
    if (block) {   // without the block's own margins: what it shows
      let l = Infinity, t = Infinity, r = -Infinity, d = -Infinity, n = 0;
      for (const el of block.querySelectorAll("*")) {
        if (++n > 1500) break;
        if (!editable(el) && !/^(BUTTON|SELECT|IMG|VIDEO|CANVAS|SVG|LABEL|H[1-6])$/i.test(el.tagName) && (el.childElementCount || !(el.textContent || "").trim())) continue;
        const b = boxOf(el, from.ox, from.oy);
        if (b[2] < 2 || b[3] < 2 || !inside(b) || !seen(el)) continue;
        l = Math.min(l, b[0]); t = Math.min(t, b[1]); r = Math.max(r, b[0] + b[2]); d = Math.max(d, b[1] + b[3]);
      }
      l = Math.max(l, box[0]); t = Math.max(t, box[1]); r = Math.min(r, box[0] + box[2]); d = Math.min(d, box[1] + box[3]);
      if (r - l >= from.b[2] && d - t >= from.b[3]) box = [l, t, r - l, d - t];
    }
    const near = fields.filter(f => f.ox === from.ox && f.oy === from.oy && f.b[2] <= wide);
    if (btn && near.length && !near.some(f => f.b[1] >= box[1] - 4 && f.b[1] + f.b[3] <= box[1] + box[3] + 4)) {   // the button alone in its bar: with its fields
      const all = [box, ...near.map(f => f.b)], l = Math.min(...all.map(b => b[0])), t = Math.min(...all.map(b => b[1])) - 28;
      const u = [l, t, Math.max(...all.map(b => b[0] + b[2])) - l, Math.max(...all.map(b => b[1] + b[3])) - t];
      if (u[2] <= wide) box = u;
    }
    const x = Math.max(0, box[0] - 12), y = Math.max(0, box[1] - 12);
    const w = Math.min(vw, box[0] + box[2] + 12) - x, h = Math.min(vh, box[1] + box[3] + 12) - y;
    return w > 60 && h > 20 ? [x, y, w, h].map(Math.round) : null;
  }

  self.jevCtl = {
    formBox: label => formBox(label),
    v: V,
    // the text fields and native controls on screen, and the focused field (the relay of the phone's keyboard)
    fields: () => Object.assign(fieldMap(), {pg: pageKey(), d: performance.timeOrigin}),
    // how much of the page the screen cuts, and whether the page follows the device's width
    layout: () => layout(),
    // the document in the tab (performance.timeOrigin): a drag is a touch only on a page loaded while the tab claimed to be a phone
    doc: () => performance.timeOrigin,
    field: () => focusedField(),
    // what Ctrl+C copies on the PC: the selection of the focused field, else of the page
    selection: () => { const [a] = activeDoc();
      try { if (a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA") && a.type !== "password") return a.value.slice(a.selectionStart, a.selectionEnd).slice(0, 20000); } catch (e) {}
      return String(a && a.ownerDocument ? a.ownerDocument.getSelection() : getSelection()).slice(0, 20000); },
    // the control under (x, y): a description, or null. A field with suggestions is never taken: a touch there focuses it, the phone
    // keeps typing in it (its suggestions come from the « Suggestions » button, see activeInfo)
    hit: (x, y) => { const c = controlOf(at(document, x, y, 0)); return c && kindOf(c) !== "list" ? describe(c) : null; },
    // the focused control, small (id and kind) or whole; 0 / null when none
    activeId: () => { const c = controlOf(activeEl(document, 0)); return c ? idOf(c) : 0; },
    activeInfo: () => { const c = controlOf(activeEl(document, 0)); return c ? {id: idOf(c), kind: kindOf(c)} : null; },
    active: () => describe(controlOf(activeEl(document, 0))),
    describeId: id => describe(known(id)),
    // whether the focused control has its native list or picker open right now: only then is a key (Escape) sent to close it
    openActive: () => { const c = controlOf(activeEl(document, 0)); if (!c) return false; try { return c.matches(":open"); } catch (e) { return false; } },
    // the choice: a select takes an option index, the others a value; native setter, then input and change
    apply: (id, change) => {
      const el = known(id);
      if (!el || !kindOf(el)) return {ok: false, error: "gone"};
      if (el.tagName === "SELECT") {
        const i = Number(change.index), o = el.options[i];
        if (!(i >= 0) || !o || o.hidden || optionOff(o)) return {ok: false, error: "bad option"};
        Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "selectedIndex").set.call(el, i);
      } else {
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(el, String(change.value == null ? "" : change.value));
      }
      el.dispatchEvent(new Event("input", {bubbles: true}));
      el.dispatchEvent(new Event("change", {bubbles: true}));
      return {ok: true, ...read(el)};
    },
    read: id => { const el = known(id); return el ? {ok: true, ...read(el)} : {ok: false, error: "gone"}; },
  };
})();
