# Which way a task leaves: proxy or home

- A task's way out is decided at its first read or step (`egress.py`), from `--sites`, the domains in the goal and the
  URLs of the call; a command with no URL (`admin exec`, `admin image`) on a task that names no site decides nothing
  (`egress_used: "attente"`, a provisional copy of the profile). A site the profile has an account on is **scouted**:
  the first page alone on the blank proxied browser, then the rest in parallel (a scout note in the timeline); a
  page that asks to log in, or keeps a captcha on every new IP, sends this task to the logged-in profile by itself
  (`switched: home`, nothing to redo, nobody asked).
  Stays home from the start: an action (`--mode act`, `admin jev --keep`), a goal about the profile's own account or an
  action in its name (« mes annonces », « mon compte », « poster », « connecté ? », or in English « my account », « my listings »,
  « am I logged in »: the rule reads those French words and the common English phrases, so for any other wording say it
  yourself with `bin/admin task egress N home`). A goal that needs the account
  without saying so (the profile's saved searches, prices only members see): `bin/admin task egress N home` before the
  first read. The user asks for the proxy or for parallel reads and the task left from home (`"egress_used": "home"`):
  `bin/admin task egress N auto` (it drops the home copy; the next read scouts the proxy), never a reply that it
  cannot. Check the sites the goals name before splitting.
  A proxy error on the first pages (`net::ERR_PROXY_*`, 407) sends an automatic task home by itself and the read goes
  on there (`switched: home` in the output, nothing to redo); on a `--egress proxy` task it fails with a message saying the proxy is failing:
  tell the user, do not retry.
  A profile made with `--proxy residential` stays on the proxy in every case above (account, learned login site,
  `--shared`); only `--egress home` on the task takes a blank copy of it out. To know which way a step really left,
  read the timeline's measured exit note (the IP the browser itself was seen with), not the exit note that states the
  decision.
