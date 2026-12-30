# Undercover (proxy) or home: decided page by page

- **Why the proxy**: it keeps this machine's IP from being blocked, and it is faster: undercover, up to 50 pages load at the
  same time; at home, one page at a time, 6 to 11 s apart. So give all the pages of a site in ONE `admin read`.
- A task has up to two browsers: the copy of its profile (home IP, accounts) and a blank one undercover, opened when a page
  needs it. Every `read` / `jev` picks the side for its own pages (`egress.py`), nothing to do: an action (`--keep`,
  `--mode act`) or a goal about the profile's own account stays home; a site the profile has an account on stays home, except
  5 pages or more at once (undercover, the first page alone as a scout); any other site goes undercover.
- **Say it when you know better**: `--public` (nothing of the account is needed: undercover, faster) or `--account` (the
  page shows something of the account: saved searches, prices only members see) on `read` and `jev`. The rule only reads the
  usual words for an account goal (« mes annonces », « mon compte », « poster », « my account », « my listings »).
- A page that asks to log in undercover sends its site home; a public page refused on one side is tried once on the other
  (`switched` in the output: nothing to redo, nobody asked). Refused on both, the task stops for the human.
- The choice of the user (`egress` on the task): `home` Never, `backup` If blocked, `auto`, `proxy` Always. Never loosen
  it on your own. The user asks for the proxy or for parallel reads on a task set to Never: `bin/admin task undercover N
  auto`, then read again, never a reply that it cannot. `task undercover N never|if-blocked|auto|always`.
- A command with no URL (`admin exec`, `admin image`) on a task that names no site decides nothing (`egress_used:
  "attente"`). `exec` runs next to the browser in use, with that browser's `/work`: what both sides need goes in `/files`.
- A proxy error (`net::ERR_PROXY_*`, 407) or the monthly limit reached: the task goes on at home by itself, except on Always,
  where it fails with a message: tell the user, do not retry.
- A profile made with `--proxy residential` stays on the proxy in every case above (account, learned login site,
  `--shared`); only `--egress home` on the task takes a blank copy of it out. To know which way a step really left,
  read the timeline's measured exit note (the IP the browser itself was seen with), not the exit note that states the
  decision.
