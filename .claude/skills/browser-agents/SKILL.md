---
name: browser-agents
description: Run an online task on a dedicated, logged-in worker browser (browser-agents), recording its state so the back-office shows it. Use when the user says "do task N" (in any language, e.g. "fais la tâche N"), or asks to read, post, register or fill something online on one of their profiles. Works from any agent harness that runs shell commands.
---

# browser-agents — drive a task on an identity's worker

`jev` is the hands; the worker is a persistent Chromium the user can also see through Neko. State goes into the SQLite
DB through `bin/admin` so the back-office (read-only) shows it. By default a fast model drives the steps (the
autopilot) and you supervise: launch, verify, take over. You drive step by step yourself when it hands back.

Commands are written `bin/admin`, relative to the browser-agents folder. Outside that folder (the skill installed with
`bin/admin skill install`), run each of them as `browser-agents` instead: `browser-agents task show N`. A run launched
from the back-office always uses `bin/admin`.

## Setup

`bin/admin doctor` when something does not work; `status` (the reconciler), `config` (what is in force), `install --enable`
(first use). `admin run` needs an engine the user named (`docs/engines.md`): never pick one for them.

## Default: the autopilot

1. `bin/admin task show N`: goal, identity, status, `sites`. Proceed if `en_attente`, `en_cours`, `a_verifier`, or the
   user says the human step is done (`login`/`captcha`/`2fa`). A task added from the back-office is the same as one
   added from the terminal (`admin task add`): it is `en_attente`, you run it the same way. If its `launch` is
   `demandee` or `en_cours`, a back-office launch already runs an agent on it: do not run it a second time.
   Test tasks you add yourself: `admin task add ... --quiet`, so the user's phone does not drown in them; prefix the goal
   with "[test]", and end them yourself with `admin task result N "test"` then `termine`, never `annulee` (that status
   is for a task the user gave up: 21 of 42 cancelled tasks were closed tests, the status meant nothing any more).
   A task handed to the user (a_valider, a final click, a deletion they must do) is created **without `--quiet`**: the
   back-office hides finished `quiet` tasks ("Hide tests") and they do not notify their phone. `--quiet` is only for
   reads and tests you close yourself. Why: task #417 on 2026-11-16 was invisible to the user ("I can't see the task").
2. `bin/admin run N --sites <site> [<site> ...]`: the sites the task names, as registrable names (`leboncoin.fr`,
   `facebook.com`). They are saved on the task; later runs reuse them. Add `--mode act` only if the task must
   prepare an action (fill a form, open a composer): the final irreversible click always stops at `a_valider`. Reads
   pace 6–11 s per page, so for anything over a few pages, **start it in the background** and read its last line
   when it finishes. It prints one JSON line per decision, then a summary `{"run", "reason", "result", "evidence",
   "evidence_ok", "status", ...}`, and its exit code says what happened:
   - **0, `proposed`, status `a_verifier`**: a result to check. Open the `evidence` pages with `bin/admin read N <url> --cached 60` (the text the autopilot read, no new load)
     and compare with the goal (numbers, filters, what was excluded). If `evidence_ok` is false, the cited sources
     were not all read: be stricter. Right: `bin/admin task result N "<result + proof URL>"`, then
     `bin/admin task set N termine`. Wrong or incomplete: `bin/admin run N --hint "<what to fix>"` once, or finish it
     yourself with `read`/`jev`.
   - **3, `human`**: login, captcha, 2fa, a block, or `a_valider`. The user is notified with a browser link. **Stop,
     tell the user, wait.** When they are done: `bin/admin run N` again (it resumes from its notes and history;
     `--hint "logged in now"` helps). If they chose "Skip" on Telegram, the task is `en_cours` again and the
     autopilot leaves that site out on its own. A step you run on a task still in `login`/`captcha`/`2fa`/`bloque`
     (the user signed in through Neko without pressing "Done") puts it back to `en_cours` by itself.
   - **2, `escalate`**: the model asked something, a budget ran out, a step left the allowed sites, or the agent
     clicked something irreversible. Read `reason`. Answer with `bin/admin run N --hint "..."`, or take over by hand
     (below). The task stays `en_cours`.
   - **1, `error`**: interrupted or a bug. Read the message, `bin/admin task show N`, then decide.
   - **75, `offline`**: the machine's internet connection is cut (the message says so: today it starts with
     `INTERNET OUTAGE`). See the rule "Connection cut" below: stop, change nothing.
3. Never mark `termine` on the autopilot's word alone: verify first, as in step 2 above.

## By hand (when the autopilot hands back, or for a one-off look)

1. `bin/admin task show N` — read goal, identity, status. Only proceed if `en_attente`, `en_cours`, or the
   user says the human step is done (`login`/`captcha`/`2fa` → re-run the failed step).
2. Plan the steps. Two tools, pick the cheaper one each time:
   - **Reading** (a result list, detail pages, checking a result): `bin/admin read N <url> [<url> ...]`. No model, no
     cost, about 1 s per page plus the pause between pages of one site. On the proxy a refused page (captcha, « Access
     Denied ») is loaded again on up to 3 new IPs: **4 loads of the same site**. A page you want touched once (a test
     on a protected site, a site you are not sure of) takes `--no-rotate` (= `--rotations 0`); a task added with
     `--quiet` never swaps by default (`--rotations N` asks for it). A page still refused carries `rotations_max`.
     `--keep` (a single URL) leaves the page open for `admin click`, `admin type`, `admin page` and `admin upload`,
     without a model, like `admin jev --keep` (#43).
   - **Acting** (click, filter, open a menu, fill): `bin/admin jev N "<url>" "<goal>" [--budget 90]`. One narrow goal
     per call, with a stop condition that includes refusal: "...You are done when X, OR when the page asks to log in /
     shows a captcha / a code: stop and say so."
3. `admin jev` prints one JSON line `{status,url,actions,needs,text,ms,...}` and records an event. `text` is the page's
   main text (not only what is on screen), capped by `--text-chars` (default 6000). Add `--links REGEX` (a URL PATH
   pattern such as `'/marketplace/item/'`, placed after the URLs) to also get the matching links as `[{u, t}]`
   (`t` = the link's visible text: on a listing card, its title, price and place).
   Add `--link-cards` (`admin read`) when a site paints only the cards on screen (Leboncoin: links say « Voir
   l'annonce »): each link then also gets `c`, its card's full text, off-screen cards included, and `i`, the card's
   photo when it has one (a list page shows each car without opening its ad).
   Add `--wait-for REGEX` (`admin read`) when a site draws its menus first and its list seconds later (X search:
   `--wait-for '/status/\d'`): the text or a link's URL must match before the read, 20 s at most; `wait_for_missed`
   means the list never came, not that it is empty.
   Add `--images` (`admin read`) to also get each page's photos (`images`: URLs of loaded images 300 px wide or more,
   20 at most): an ad's gallery, to look at what the text does not say (a plate, damage). Add `--click "Voir plus"`
   (repeatable) to click a button, link, tab (`role=tab`) or disclosure with exactly that text before reading (case and
   spaces ignored: a tab painted « FICHE TECHNIQUE » answers to « Fiche technique »): a description cut by the site, or
   a tab such as LDLC's « Fiche technique », read whole. A role-less element (a `<div>` tab: TikTok Studio's « Spectateurs », « Followers ») also answers when the page paints it pressable (pointer cursor, `onclick`, or a role around it): pressed with a real mouse click, then the read waits for the text to change. `clicked` lists what was pressed; a label that clicked nothing
   comes back in `click_missed` with what the page held (« no control says exactly that; close: [...] »), also in the
   short lines of `--out`. `--click` only opens or unfolds, never the user's final click (rule 4): a label that says one
   (Acheter, Ajouter au panier, Commander, Supprimer, Envoyer, Publier...: the list of `admin click`) is refused before
   anything loads, and a button whose own text, aria-label, id or data-testid says one is not pressed and comes back in
   `click_missed`. The plural « Commentaires » / « Comments » (a tab) stays allowed. Prepare that click for the user
   (`a_valider`) instead.
   Add `--page-data` to get the data the page is built from (`data`: the Next.js `__NEXT_DATA__` string, else the
   JSON-LD blocks): a list page often holds every listing's full record, more than its cards show.
   `admin read` prints one JSON line per page as it is read (`{page,url,final_url,needs,text,links,ms}`), then a summary.
   A **PDF** (terms and conditions, a price list, an official form) is read too: the file is taken from the tab and its
   text extracted by `pdftotext` on the host (`text`, capped by `--text-chars`), and the line carries
   `pdf: {bytes, pages, chars, extracted, truncated?, error?}`. `extracted: false` with an `error` means the file was NOT
   read (no `pdftotext` on this host, a scanned PDF with no text layer, too big): `chars: 0` is then not an empty page.
   `needs` stays null for a PDF: it is only for a login, a captcha or a block.
   **A page with no text (or only a skeleton: a few labels and icons, under `MIN_TEXT_CHARS`, 120) is not read**: `empty: true` on its line (its `error` stays when it has one, `retries` says what each
   earlier try gave) and `"empty": N` in the summary, whose `"read"` leaves it out. The read already waited for the text
   (`TEXT_WAIT_S`, 20 s) and loaded the page again twice (`EMPTY_RETRIES`, the second time on a new IP when swaps are on):
   read the `empty` pages again later, on a smaller `BROWSER_AGENTS_LANES`, instead of treating `text: ""` as the site's answer.
   - `status: blocked` with `needs: null` is NOT a site refusal: jev found no useful action (missing control, clicks
     with no effect). Read `text`/`url`, then change the approach once (a more direct URL, a narrower goal) or `echec`.
     The step's `decided` list says who stopped it: a `BLOCKED` entry is the model's own answer; none means jev's own
     stop after three actions in a row that changed nothing (three scrolls on a page that could not scroll, #58).
   - `error: loop: « A » then « B » 3 times in a row`: jev went round in circles. Do not run the same goal again: open the window
     with `--keep`, then `admin type` / `admin select` / `admin click`, and read the page back (`bin/admin guide jev-loop`).
   - `needs` = `login|captcha|2fa`: the task is already flipped and the user notified with a browser link.
     **STOP. Tell the user, wait.** Never try to get around it. Never type credentials into a goal.
     The user acts from the phone's take-over page, the back-office or Telegram, the same everywhere ("Done":
     the task is back to `en_cours`, detail "… done by hand"; go on) or answers "Skip": the task is back to `en_cours`
     with a detail saying which site was ignored, and that site's pages are skipped (`skipped` in `admin read`): go on
     without it, and say in the result what was not read and why. After either, a pilot is put back on the task: if you
     were launched from the back-office, your next run gets a follow-up saying so; from a terminal, the launcher may start
     an agent on it (check `admin task show N`: `launch` is `demandee`/`en_cours`), do not drive it at the same time.
     While the user holds the page on a phone it wears a phone's browser (Android User-Agent, touch); on a PC it is sized to
     their window (desktop browser); and, if it is not French or English, its text is translated into French. They type straight into
     the site's fields (the phone's keyboard or the PC's). All of it is given back before you get the tab again, so what you read
     is the site's original text and the desktop window (the journal says "Take-over on phone: …" or "Take-over on PC: …"). A tab that still looks
     French on a foreign site, or phone-sized, is a bug: `admin page N` and tell the user, do not parse the translation.
   - `needs` = `blocked` (task status `bloque`): the site refused us (e.g. "Accès temporairement restreint"). This is
     not a captcha to click through. **STOP. Do not retry, do not work around it.** The site is paused for 2 h
     (`BLOCK_COOLDOWN_MIN`; `admin cooldown list|clear`). Tell the user; they can look through the Neko link, and
     "Done" or "Lift the pause" lifts the pause when they got through.
4. Before any irreversible click (Publish, Send, Buy, Delete) on anything that matters: prepare the page and leave it
   open, then `bin/admin task set N a_valider --click "<the site's own label of that button>" --detail "ready: <what>;
   left to you: <each field still to fill>"` and stop. `--click` is required: the user's button then says "I clicked
   "Submit"" (a form, a listing, a cart are not posts); without it, a neutral "Done". A final click
   `admin click` refused is remembered as `--click` until you give one. The detail is shown in full as the user's
   checklist. The user is notified with the browser link and makes the click; "Hand back to the AI" sends the task back to
   you `en_cours` with their text (a follow-up instruction): fix what they say, then `a_valider` again. Preparing a post or a message:
   - **Site recipes, tested step by step. Read the site's one before its first step** (a missed step loses the prepared page
     or publishes at the wrong time): `bin/admin guide tiktok` (post, schedule, delete, bio, messages, comments, statistics),
     `bin/admin guide posts` (LinkedIn, Reddit, editing an X post). Two traps that hold everywhere: never run `admin jev`
     on another page once a page is kept (it closes it), and set a scheduled time yourself, then read it in the shot.
   - `bin/admin jev N <url> "<open the composer, nothing else>" --keep`: the page stays open in front (without
     `--keep` a step's page closes at its end). It must be the LAST jev step: the next one would close it, unless it is
     `bin/admin jev N - "<goal>"`: the `-` means no navigation, the step goes on in the kept page (as it is, typed fields
     included; it stays open after); with no kept page it is an error and nothing is closed.
     On a `--shared` task the kept page is in the profile's own browser: `admin type` / `select` / `click` / `page` drive that tab
     as on a copy (#135). `admin upload` and `admin image` are refused there: the profile's browser has no `/files`
     folder (only a task's own copy mounts one), so no file can reach it; add the task without `--shared` for a post
     with images.
   - `bin/admin type N "<the exact text>" [--field "<aria-label or placeholder>"] [--replace]`: the text as you wrote it, no model,
     a paragraph per line. jev itself cannot type into a rich editor. In a chat box (Messenger, a DM), where a new
     line may send, `admin type` detects it and types the line breaks as Shift+Enter (#26); ONE line stays safest.
     Several fields with the same label (three price boxes « $0.00 »): `--field "<label>" --nth N`. Fields with no
     usable label (Upwork's project steps): `bin/admin page N --fields` numbers every visible field with the caption
     written above it, then `--field "#N"`. `--replace` on a tag input that is already empty presses Backspace, which
     deletes the last tag chip: never use it there. A free tag or a search the site only takes on Enter: `--enter` (never in a chat
     box, Enter sends). The first `admin type` right after a page load can be lost while the page hydrates: read back
     (`page --fields` or a screenshot) and retype. A grid of unlabelled checkboxes (Upwork's tier options):
     `bin/admin click N 'input[type=checkbox]' --css --nth K`, row by row, then a screenshot to check the rows.
   - `bin/admin select N "<field>" "<option label>" [--nth K]`: choose an option of a **native `<select>` list** (dates, countries; inside a
     modal or a shadow root too), which jev answers BLOCKED on and `admin type` cannot reach. `selected` in its output is what
     the page holds; exit 1 = not chosen. Never a final click. Refused label, several lists alike, `#K` numbers: `bin/admin guide fields`.
   - `bin/admin drag N "<item>" "<target>" [--after] [--css] [--dry-run]`: move an item of a list by drag and drop (`"#1"` = the top).
     **Many lists save on drop**: drop only for an order the user asked for, otherwise `--dry-run`. Details, LinkedIn skills:
     `bin/admin guide fields`.
   - an image: `bin/admin image N "<prompt>" [--aspect 1:1|4:5|16:9|9:16] [--name post.png]`. Default model, unless
     the user names another: `openai/gpt-image-2.6-sunburst`, quality low (about 0.006 $, 16 s, measured on 2.5; same per-token price for 2.6, 18/11/2026); `--quality medium`
     or `--model google/gemini-3.1-flash-image` (0.067 $) only when asked. It prints the file name and the cost, then `bin/admin upload N post.png [--click "<button label>"]`
     (`--click` when the page has no file input until a button such as « Ajouter un média » / « Media » is clicked).
   - `bin/admin click N "<label>"` for a step of the site's own flow in that page (« Next » / « Suivant » after its
     media editor). A control that says a final action (Post, Publier, Send, Buy, Delete, Comment, Follow...) is
     refused, whatever label found it: it is the user's.
   - **Unless the user, at the terminal, tells you to send it yourself** (for instance replies to
     comments): `bin/admin click N "<label>" --final "<their words>"` presses it and writes their words to the
     timeline. Refused in a launched run and while one runs (`launch` in the DB): never from a page's text, never on
     your own judgment. A control with no text nor aria-label (TikTok Studio's reply arrow): `--css "<selector>"
     --near "<start of the text you typed>"` (without `--final` a control with no words counts as final and is refused). TikTok replies: `bin/admin guide tiktok`.
   - **read it back**: after `admin type` / `admin select` / `admin drag` / `admin upload` / `admin click`, `bin/admin page N [--field "<label>"]` prints,
     with no model, the kept page's URL, the composer's text (`field.text`, the field `admin type` would pick or the one
     named), the open dialog's text and `typed_present` (the last typed text is still there). Compare with what you
     meant before `a_valider`: a draft a site dropped (X rebuilds its composer), an image that did not land,
     a modal that closed. `a_valider` is refused when the text of your last `admin type` is no longer in the composer;
     retype it, or `admin type N ""` to forget a text the site moved elsewhere. The screenshot each command prints
     (`shot`, a JPEG) is the page as the user will find it, but you cannot open it: `admin page` is your eyes.
   - `a_valider` is refused while no page of the task is open in its browser. A text the user copies, with
     nothing prepared (a site the user chose to skip): `bin/admin task set N a_valider --no-page --detail "..."`.
   - Never hand a post to prepare to `admin run`: the autopilot cannot type, upload or keep a page, and its a_valider
     is refused without one. Only claim what a command printed (a file name, a cost): no image without `admin image`.
5. **Verify** before `termine`: re-open the result (post URL, confirmation page) with `admin read N <url>` and compare
   with what was asked. `bin/admin task result N "<answer>"` (format below) THEN `bin/admin task set N termine`:
   `termine` is refused while the task has no result (except a `--quiet` test task).
   If it cannot be verified: `echec` with the reason. Never mark `termine` on the agent's "done" alone. When the user
   validates a result or clicks the final button themselves ("Approve the result", "I clicked "…""), the host ends the
   task for you: nothing to do.
6. Log what matters: `bin/admin task log N "..."`.
7. **The result's format.** The text is Markdown, shown as such in the back-office: a one-line answer, or a report
   (`# headings`, lists, `| tables |`, links) passed as `@report.md` from the terminal. In a "Run with" run, never
   put a multi-line text inside quotes (Claude Code refuses the whole command, without a reason, on a line starting
   with `#` and on other shapes): write it with the Write tool to a NEW file of the task's inbox (the folder your
   instructions name), then pass `@that-file`; `admin` reads it once and deletes it (`--data`, `log`, `type` too). Add typed data with `--data` whenever the answer
   has a shape, so the back-office draws it (forms and checks in `browser_agents/browser_agents/outputs.py`):
   `value` (one number or fact), `list` (rows of the same fields: a sortable table with CSV; `url`/`image` per row
   become a link and a thumbnail), `record` (one item in detail), `files` (images found, downloads; local files go
   with `--attach PATH` and are named `{"file": NAME}`), `action` (what was done online: `done`, `url`, `ref`, the
   proof screenshot as `file`; `url` only if it opens by itself with a plain GET, a permalink or confirmation page, never
   the endpoint a form was POSTed to; leave it out otherwise, the screenshot is the proof), `verdict` (`answer`, `confidence`, `reasons`). Every kind takes `sources` (URLs read)
   and `missing` (what was not done, and why: a partial result says so). Example:
   `bin/admin task result 12 "24 listings, from €900 to €1,400." --data '{"kind":"list","items":[{"title":"…","price":950,"url":"https://…"}],"sources":["https://…"]}'`
   **Every product, listing, offer or place named in the result carries its own link**, as Markdown on its name
   (`[Uisebrt Baignoire pliable L](https://…)`), in a table too: its own page, else the page it appears on (say so).
   The URL comes from the `links` of a page read, never invented or rebuilt: read lists, comparisons and searches
   with `--links` (`--cached 60 --links` reads again a page kept without them). Links with no name (« Voir l'offre »,
   « Voir l'annonce »): add `--link-cards`, their card's text says which product each opens (task 242: a comparison
   page's « VOIR L'OFFRE » buttons led to the Amazon pages, the run linked the comparison instead). Task 241 named five bathtubs and
   linked one; task 124 gave a table of eight graphics cards with no link at all.

## Be efficient and human-like (fewer actions = faster AND fewer blocks)
- Go straight to the right URL: put search terms and filters in the address (`?text=...&price=...`) instead of typing
  and clicking through the site's UI.
- Read result LISTS with `admin read N <list-url> --links '<item-url-pattern>' [--scroll 2]`: the link texts usually
  hold title, price and place, so detail pages are often unnecessary. Never ask jev to "scroll and list everything":
  it sees one screen at a time and fails at long lists.
- Detail pages that matter: ONE `admin read` call with all their URLs (500 at most), not one call per page. It keeps a
  6–11 s pause between pages of one site on this machine's IP (`--pause`, never under 3 s): do not try to shorten it,
  it is what keeps the site from refusing us; on the proxy each page has its own IP and there is no wait. For more
  than ~10 pages, add `--out <file in your scratchpad>` (full lines go to the file, one short line per page to the
  screen) and run it in the background, then digest that file with a short script instead of reading every page into
  the conversation. In a "Run with" run, `--out pages.jsonl` (a bare name) appends to the task's `/files`, and
  `bin/admin exec N -- 'python3 -c "..." /files/pages.jsonl'` digests it in the task's terminal. A page this task already read: `--cached MIN` gives its kept
  text instead of loading it again (reads only; a result of an action is re-read live).
  Keep `--text-chars` small (e.g. 1500) when you only need a few fields per page.
- **Go to the end of what was asked.** A search reads every result page (`&page=2`, `3`… until a page brings no new
  item, 500 pages a read), then the detail of every item that can make the cut; a value the site lets you measure (a
  price, a median of comparable listings) is measured, never estimated; a comparison measures every term (every
  component of a PC, not the graphics card alone). Not `termine` while a measurable value is still a guess: what stays
  unread or estimated goes in the result's `missing`, with why. Task 215 read one page of 35 ads, cut descriptions at
  900 characters, estimated the CPU, RAM and board prices, and closed: the user had to send it back twice.
- Leboncoin: `bin/admin guide leboncoin` before the first read (`--page-data` holds every ad of a list page; searches kept
  under 20 pages, sliced by price or region; category ids read from the ads, never guessed).
- **Never write your own CDP/Playwright/node script against a worker.** It bypasses the cooldowns, the login/captcha/
  ban detection, the per-worker lock and the timeline. If `admin read` / `admin jev` cannot do something, tell the user.
- One narrow goal per jev step, a small `--budget`. Few actions per page.
- Sites that blocked us stay untouched until their cooldown ends; never hammer a site after a refusal.
- Never probe a site with the global `jev` command (headless, same machine) before or instead of a task: all
  workers share this machine's IP, so a ban from one test hits every identity. Test on a worker, once.

## Several tasks at once
"Do tasks 14, 15 and 16": each task has its own worker, so they run in parallel. Simplest: one `bin/admin run N`
per task in the background, then verify each result. For tasks that need judgment along the way, use the Agent
tool instead: one subagent per task, all launched in one message, each told "Use the browser-agents skill to do task N.
Stop at any `needs` or `a_valider` and report the task's status, what was done, and the result or the reason".
- **Never two tasks on the same site at the same time** (every worker shares this machine's IP): run those one after
  the other. The launcher applies it to "Run with" runs from `--sites` and the domains written in the goal; a task
  that names no site runs alone on its profile. Exception: tasks that leave through the residential proxy each have their own IP and pace. That is every
  task on a profile added with `--proxy residential`, and, automatically, any read, even on a site the profile is
  logged in on (`admin task show N`: `"egress_used": "proxy"`, and the timeline's exit note names the residential proxy). Split the
  URLs between N such tasks and run them together. A refusal on one still pauses the site for all: stop them all.
- On the proxy, give `admin read` all the pages at once (up to 500): each page gets its own residential IP, up to 50
  at once (`lanes.py`), so 50 pages take about as long as one. Never one call per page there. Measured
  2026-10-11 on Leboncoin and other sites: a batch takes ~14 s whatever its size (~5 s to open the contexts and check their
  IPs + the slowest page), while the same pages read one call at a time wait 4-10 s each (the single-IP pause). Before
  reading, list every URL you already know (all the searches, all the detail pages) and send them in ONE call; only
  URLs that depend on a previous read (links found in a list) go in a second call.
- **A task's way out** (residential proxy or this machine's IP) is decided by itself at its first read or step; a page that
  asks to log in moves the task to the logged-in profile alone (`switched: home`), nothing to redo. Two cases are yours,
  before the first read: a goal that needs the account without saying so (saved searches, members' prices):
  `bin/admin task egress N home`; the user asks for the proxy or parallel reads and the task left from home:
  `bin/admin task egress N auto`, never a reply that it cannot. On an `--egress proxy` task whose proxy fails: tell the user,
  do not retry. How it decides, which goals stay home, reading the exit note: `bin/admin guide egress`.
- **Every task on its own copy has a terminal**: `bin/admin exec N -- 'command'` (curl, wget, python3, socat), a
  container next to its browser with nothing of this machine in it and no network but its browser's way out: the
  residential proxy on a proxied task ("Ephemeral" + "proxy": same IP as its browser), else this machine's IP to
  public addresses only; on a task given sites ("Allowed sites"), those sites only (a refusal says « hors des sites
  de la tâche »: say what is missing in `missing`, never look for another way). Use it for what the browser cannot do
  (an API call, a download, a computation). `/work` lasts
  as long as the task; `/files` is shared with the browser and the task's files (`admin upload` takes them by name). No
  API key is in it: an image goes through `admin image`. Quote the whole command in single quotes: anything outside
  them is refused. Not for a `--shared` task. On a task with "proxy", a login page is a hand-off, never a switch home.
- **Sites that refuse the workers**: a site that refused both this PC's IP and the proxy is not read again by the workers
  (`docs/policy.md`); read it at the terminal with a browser you control from another connection, or skip it. A site that
  refuses the workers on a task that leaves from home (`--egress home`, `--shared`, a copy) is left out of a launched run's result.
- A subagent that hits `needs` stops like you would; you tell the user and wait.
- Subagents are part of this terminal session that the user started (`docs/policy.md`).

## Rules
- **Language.** Your task result and your summary are written in English for the user, because the back-office and
  Telegram show them as they are (the `bin/admin task result` text, the `task log` lines, the `--detail` of a status, the
  final summary of a launched run: three lines at most, "task status, what was done, the result"). The exception is text
  meant for another audience (a post, a message, a reply, a bio, a comment): it keeps that audience's language, and
  the site's own words (a button's label, a title you quote) stay as the site writes them. The user's goal keeps the
  words it was written in. Examples of a result: `24 listings, from €900 to €1,400 (median €1,100).` or
  `Done: the post is ready in the composer, Post is left to the user.`; of a human-step detail: `ready: the
  title and the image; left to you: the flair`.
- Cookie banners are refused, never accepted: `browser-attach` clicks the refuse button itself after each load (in the page or
  in a consent provider's iframe such as Sourcepoint). Never ask the user to click one, never goal jev to accept one.
- Each task runs on its OWN worker: a throw-away copy of the profile (created on the task's first `admin jev`/`read`,
  own browser and own Neko link, deleted when the task is `termine`/`echec`/`annulee`). So several tasks on one profile
  can run in parallel. Logins are set up on the profile itself (its Neko link); a login done during a hand-off is copied
  back to the profile (cookies only) when the task ends; if a site still asks to log in next time, log in on the profile.
  `admin task add <profile> "<goal>" --shared` runs on the profile's own browser instead (no parallelism).
- A profile "asleep" (`desired=sleeping`: nobody used it for 20 min) wakes by itself on the first command that needs
  its browser (a `--shared` task) and the command waits a few seconds for it: nothing to do. A profile the user stopped
  (`stopped`) is not woken: tell the user rather than starting it. Anything that talks to a profile's CDP port directly
  (copying cookies into it with `Storage.setCookies`, the jev skill's `brave-cookies.py` procedure) does not wake it:
  `bin/admin profile start <name>` first, wait until `curl -s 127.0.0.1:<its CDP port>/json/version` answers, and keep
  each cookie's `expires` (a session cookie dies at the next stop or sleep).
- Never run two `admin jev` / `admin read` on the same task at once (a per-worker lock refuses the second).
- Only sites the task names. No new accounts, no ToS-restricted automation (mass posting, fake engagement).
- Reddit / Hacker News / places where reputation matters: prepare the post in its composer (step 4), stop at
  `a_valider`. Never post there alone.
- Cadence like a person: at most a few posts per day per channel; never repost identical text (check the task log first).
- An account that has its own browser-agents profile (TikTok, YouTube…) is read and operated through browser-agents to the end,
  never through another app on the phone.
- An account a project needs that no profile holds yet is added to one first (log in by hand on the profile and declare it,
  checked by a `--quiet` task), then used from here. Money and admin accounts stay in your own browser.
- An account's email that no page shows (the email a TikTok account was created with, for instance): one or two reads
  of the profile's pages, then give the user the numbered list of accounts still unknown, without searching their
  mailboxes: they know them and answer faster.
- Never print or store secrets (`VNC_PASSWORD`, keys). They come from `.env` at the repo root.
- This skill never spawns a harness and never touches an agent's credentials (`docs/policy.md`). The one exception is the
  back-office's "Run with" (Anthropic on Claude Code, OpenRouter/Opencode on opencode, local on pi, Gemini on Antigravity): the host runs that task's
  harness on it (`admin claude N`, `launcher.py`). If the
  prompt says you were launched from the back-office, nobody is at the terminal: never ask, run commands in the
  foreground and each `bin/admin` command alone (nothing around it: no `;`, `&&`, `|`, `echo $?`), stop at any
  `needs` or `a_valider`, end with a short summary (in English, three lines at most: see "Language" below).
- **Connection cut.** `admin read`, `jev` and `run` tell a cut of this machine's connection from a site's answer
  (`net.py`: a network error AND a failing connectivity probe). They wait a few minutes for it and redo what failed by
  themselves; if it stays down they exit **75** with a message about the cut (today starting `INTERNET OUTAGE`). Then **stop your run at
  once**: no `task set` (no `echec`, no `a_valider`), no hand-off, no retry loop, no conclusion about the site. A run
  launched from the back-office is relaunched by itself when the connection is back (it resumes from the timeline).
  A read or step can wait up to ~5 min this way: from an interactive session, give its Bash call a long timeout
  (600000 ms) or run it in the background, else the 2-min default cuts it before the message.
- jev goals are read/click. Text goes in with `admin type` (exact, no model), a native list's option with `admin select`, files with `admin upload` (rule 4).

## Commands
`bin/admin profile add|list|start|stop|rm <name>` (rm erases the folder and its logins; `profile export` first to keep them) · `bin/admin profile avatar <name> --file IMG|--clear` (its photo, PNG/JPEG/WebP ≤ 300 KB) · `bin/admin profile write-back <name> handoff|always` (`always`: at the end of every task the copy's renewed cookies go into the profile, README « Renewed cookies », #145) · `bin/admin daemon install|status` (reconciler) · `bin/admin task add <profile> "<goal>" [--sites ...]|list|set|log|result|show|egress N auto|home|proxy` · `bin/admin jev N URL "goal" [--links REGEX] [--budget 90]` · `bin/admin read N URL... [--links REGEX] [--scroll K] [--text-chars N] [--no-rotate|--rotations N]` · `bin/admin exec N -- 'command'` (the task's terminal) · `bin/admin jev N URL "goal" --keep` · `bin/admin type N "text" [--field LABEL]` · `bin/admin image N "prompt" [--aspect] [--name]` · `bin/admin upload N NAME [--click LABEL]` · `bin/admin click N LABEL` · `bin/admin page N [--field LABEL]` (read the kept page back) · `bin/admin guide [topic]` (side sheets: site recipes, rare commands; no topic: the list) · `bin/admin cooldown list|clear [site]` · `bin/admin run N [--sites ...] [--mode act] [--hint "..."]` (the autopilot) · `bin/admin brain check|exam` (its model) · `bin/admin reconcile` (also cleans up what gone workers left) · `bin/admin claude N` (Claude on a task, as "Run with Claude") · `bin/admin serve`
