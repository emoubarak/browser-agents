"""The account a page is signed in as, only where the site says it itself. Stdlib only: bin/browser-attach and signing.py both read it.

An @name elsewhere on a page may be the one you write to. Two different ones, or none: nothing is claimed."""

# (base) => '@name' | 'me@site.com' | ''   `base`: the form being signed, whose own words do not count
WHO_JS = r"""((base) => {
  const flat = (v) => (v || '').replace(/\s+/g, ' ').trim(), who = new Set();
  const within = (box, e) => { for (let x = e; x; x = x.assignedSlot || x.parentNode || x.host) if (x === box) return true; return false; };
  const SAID = /^(?:google account|compte google|(?:signed|logged) in as|connecté(?:e|\(e\))? en tant que)\b.*?([\w.+-]+@[\w-]+(?:\.[\w-]+)+|@[\w.]{2,40})/i;
  const tag = document.querySelector('meta[name=user-login], meta[name="octolytics-actor-login"]');
  if (tag && tag.content) return ('@' + tag.content.replace(/^@/, '')).slice(0, 80);
  const all = (r) => r.querySelectorAll('*').forEach((e) => { if (e.shadowRoot) all(e.shadowRoot);
    if (base && base !== document.body && within(base, e)) return;
    if (e.matches('[data-testid="SideNav_AccountSwitcher_Button"] [data-testid^="UserAvatar-Container-"]')) who.add('@' + e.dataset.testid.slice(21));
    const act = e.matches('button, a, [role=button]');
    const words = act ? flat(e.getAttribute('aria-label') || e.title) : '';
    let m = words.match(SAID);
    // a line of the page's own frame that says it (« Signed in as @lea »): never inside what people write
    if (!m && !e.closest('article, main article, [role=article], [role=feed], [role=log], textarea, [contenteditable]') && (e.closest('header, nav, aside, footer, [role=banner], [role=navigation]')) &&
      [...e.childNodes].some((n) => n.nodeType === 3 && n.nodeValue.trim()) && flat(e.innerText).length < 80) m = flat(e.innerText).match(SAID);
    if (m) who.add(m[1]); });
  all(document);
  return who.size === 1 ? [...who][0].slice(0, 80) : ''; })"""
