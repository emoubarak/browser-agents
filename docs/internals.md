# Internals

How the pieces work, in full, for whoever changes the code. Start with [the documentation](index.html) (in the app: Settings, General,
« Open docs »): it says the same in a few pages. The code is the source of truth; `operations.md` is the reference of each command.

In this file, "Claude" means the AI that drives a task, whichever it is, unless a model is named.

## Architecture

Three worlds: the **terminal side** (you, Claude Code, the `admin` CLI), the **state** (one SQLite file), and the **workers** (containers with a Chromium). The reconciler is the only component allowed to touch containers, and the only one that starts the “Run with” runs asked for in the back-office.

```mermaid
flowchart LR
  you[You, terminal and browser] -->|prompt| claude[Claude Code, skill browsie]
  claude -->|task, jev, read| admin[bin/admin]
  admin -->|read, write| db[(state.db, SQLite)]
  admin -->|step, read| attach[browser-attach: reader, jev agent, probe]
  attach -->|CDP| worker[Worker container: Chromium, Neko, socat]
  office[Back-office, FastAPI, 127.0.0.1:8090] -->|wishes| db
  db -.->|desired state, launch asked| rec[Reconciler, systemd user service, every 3 s]
  rec -->|up, stop, recreate| worker
  rec -->|admin claude N| claude
  you -->|Neko link: login, captcha, 2FA, final click| worker
  you -->|password| office
```

On disk: `profiles/<name>/` (the logins: back them up, encrypted), `data/state.db`, `data/shots/`, `data/pages/`, `data/locks/`, `data/tabs/`,
`data/exports/`, and `.env` (gitignored, chmod 600).

## Who writes what

The main trap in this system is thinking jev sees your prompt. It does not: it only receives a URL and one goal sentence that **Claude** wrote.

| Actor | Writes / decides | Reads |
|---|---|---|
| You | The prompt. `admin task add`, or the app’s “What should Browsie do?” box, with the name of the AI next to the send button (and “No phone alert” in the + menu). Logins, captchas, 2FA, the final click, by hand through Neko (or “send it yourself” at the terminal: `admin click --final`). | Notifications (Telegram or ntfy), the back-office, Neko. |
| Claude Code | The plan; **each goal sentence sent to jev** (with a stop condition); task statuses (`a_valider`, `termine`, `echec`); the result proof; the task log. | The task (`task show`), the JSON that `admin jev` and `admin read` print. |
| admin jev | Guard rails, the task worker, the lock, `en_cours`, one `jev` event (with its durations), and, on a hand-off, the status, the cooldown and the notification. | Task, cooldowns, identities. |
| admin run | The autopilot’s loop: asks the fast brain, checks its answer, runs it through the same functions as `admin read`/`jev`, records one `decision` event per turn and a `run` at start and end; sets `a_verifier` with the proposed result, `a_valider`, or hands back. | Task (goal, sites), events (resume), cooldowns. |
| admin claude | Starts the task's harness on one task (Claude Code, opencode or pi, prompt and browsie skill, commands limited to `bin/admin`), with your login (Sonnet, Haiku), OpenRouter or Opencode (DeepSeek, Luna or any model of their catalogs) or the local server (Qwen, no Anthropic account). Records a `launch` event at start and end, naming the model (duration, turns, summary, a `claude --resume` line), sets `tasks.launch` to `finie` or `erreur`, and notifies you if the task ends with no status that already notifies (never for a quiet task). Capped by `CLAUDE_MAX_MINUTES`. | The task; its log `data/claude/<id>.log`. |
| Fast brain | Nothing but its JSON answer: the next step, its notes, a proposed result. Never acts and never decides what is allowed. OpenRouter key. | The task, the last observation, earlier pages (shortened), its notes, the history. |
| admin read | The same guard rails (cooldown checked for each page), then a **model-free** read of pages, one by one with a 6–11 s pause between two pages of one site; one `read` event; the same hand-off. | Task, cooldowns, identities. |
| browser-attach | The DOM probe and the `needs` verdict; the page’s main text and, on request, its links; with `--read`, the page reads. JSON lines on stdout. | The page through CDP. |
| jev Agent | Nothing persistent. Interprets the goal: observe, pick an action (click, read, navigate), repeat until done or out of budget. Billed by the provider of the model in use. | URL + goal + the live page. |
| Reconciler | Container reality (`observed`, `message`), profile export archives, deletion of task workers; host facts for the back-office (`meta`: heartbeat, public IP and its timezone, doctor) and each profile’s logged-in `sites`; and the start of the Claude runs asked for (`launcher.tick()` on every pass). | `desired` in the DB. |
| Back-office | `desired` for profiles, their visual appearance (`identities.appearance`), adding a task (`en_attente` only, `created_by = backoffice`) and the wish to launch it with a model (`tasks.launch = demandee`, `launch_engine`, `quiet` + a `launch` event), the decision model of its jev steps (`decision_engine`), the wish to stop or delete it (`tasks.wish = stop \| delete`), one more instruction (`tasks.followup`), the wanted settings (`data/settings.wish.json` → `.env`; `data/config.wish.json` → `config.toml` for `[use]` and `[engines.*]`). Never a status change, never a task or Claude run. | Everything, read-only. |

## A task, step by step

What happens when you type “do task 1” in Claude Code. Steps 3 to 11 repeat once per jev step, and a task usually has several. With `admin run`, the [autopilot](#the-autopilot-admin-run) drives these steps instead of Claude.

1. You say “do task 1”.
2. Claude runs `task show 1`: goal, identity, status.
3. Claude runs `jev 1 URL "goal"`.
4. `admin jev` checks its guards: site paused? worker copy there? CDP reachable? lock free?
5. The status goes from `en_attente` to `en_cours`.
6. `admin jev` starts `browser-attach --cdp`.
7. Loop, up to the budget: observe the page (text, URL), then click or navigate.
8. The DOM probe gives `needs`: login, captcha, 2fa, blocked, or nothing.
9. `browser-attach` returns `{status, url, needs, text, ms}`.
10. A `jev` event is recorded; with `needs`, the status changes too, and a blocked site is paused.
11. With `needs`, you get the notification and the Neko link, and Claude stops. Without, it gets the JSON and picks the next step.
12. Claude verifies, then `task result` and `task set termine`.

Only Claude decides the next step. `admin jev` and `browser-attach` never chain steps by themselves.

### The rules Claude follows around this loop
- Proceed only if the task is `en_attente` or `en_cours`, or if you say the human step is done.
- By default, launch `admin run N --sites …` (the autopilot) and verify its result; drive step by step only when it hands back.
- Reading (lists, detail pages, checks) goes through `admin read`, without a model; jev is for acting.
- One narrow goal per jev call, with a stop condition that includes refusal.
- `needs` present → **stop and tell you**. Never work around it, never type credentials into a goal.
- Before an irreversible click (Publish, Send, Buy, Delete): `task set N a_valider --click "the button"` and stop. You sign, or you click.
- **Verify** before `termine`: re-open the result with `admin read` and compare with the request.
- Several tasks at once: one subagent per task, launched together, **never two on the same site** (one IP for every worker), except on a `--proxy` profile: each task has its own IP there, so N tasks read a site N times faster, each at a human pace.
- A task can also be launched with nobody at the terminal: “Run with” in the back-office. The reconciler then starts `admin claude N`, which plays this same loop with Claude or the local model (see [Run with](#run-with)).

## How jev turns a goal into actions

jev does not translate your sentence into a script. At **every step** it looks at the page, asks a model a multiple-choice question, executes **one** action, then looks again.

### What jev can do, and what it cannot

| Topic | Reality in the code |
|---|---|
| What it sees | Only the **visible, enabled** elements (links, buttons, fields, dropdowns), numbered, with their label, plus the page text. Password fields are excluded: it cannot see them. |
| What it can do | Click, pick from a dropdown, scroll, wait, type text, or conclude `DONE` / `BLOCKED`. One action at a time. |
| How it decides | A model (the one you set, or TypeSafe’s Jev, which comes with the AI included) answers a **multiple choice** with probabilities: first the operation, then the element. It receives the goal, the page and the last 10 actions. It writes no code and no coordinates. |
| Typing text | The choice model decides where to type; what to type comes from a second small model (`TEXT_MODEL_API_KEY`), which returns only the text. Without that key the step fails: this is why the search goes in the URL. |
| When it stops | DONE (visible proof everything is met), BLOCKED (no useful action), 60 actions at most, 3 actions in a row with no page change, or the time budget. |
| What it does not guarantee | Its “DONE” is an estimate. That is why Claude **re-verifies** the result before `termine`. |

### Real cases observed

| Site | What jev did | Lesson |
|---|---|---|
| castorama.fr | “Temporarily unavailable” page: `blocked` after 0 actions. | Nothing to click = `BLOCKED`. Not a bug: the site. |
| leroymerlin.fr | Empty page. On inspection: a DataDome iframe (`captcha-delivery.com`) with `t=bv`, i.e. an IP ban, probably caused by our repeated tries. | The old detection did not know DataDome and inferred the block from jev’s status. It now reads the iframe: ban → `bloque` + 2 h pause; plain DataDome captcha → human hand-off. And do not retry a resisting site in a loop. |
| bricodepot.fr | The model chose `TYPE_TEXT` on the search box; it failed: no text model. | Put the search words in the URL and only ask to read / click. |
| lacentrale.fr | DataDome screen “Vérification de l’appareil…” (a `captcha-delivery.com` iframe) handed to the human as `captcha`; a few seconds later it had cleared by itself and the real page was showing. | A captcha signal is re-checked for up to 20 s (`CHALLENGE_WAIT_S`) before the hand-off: many anti-bot checks clear by themselves. |
| reddit.com | The r/LocalLLaMA composer, with nothing to solve, handed to the human as `captcha`: it holds an invisible reCAPTCHA (`size=invisible`) that silently scores the Post button. | Only a **visible** captcha iframe counts, never a `size=invisible` one; its real question opens in another, visible, frame. |

## Inside one jev step

`admin jev` is not jev: it is the guard-railed wrapper. This is its decision path from the moment Claude calls it.

1. Task `termine` or `annulee`? Refused: make a new task.
2. Site paused (2 h after a block)? Refused until the pause ends.
3. `ensure_worker`: the task's copy of the profile, or the profile itself with `--shared`.
4. CDP port reachable, after waiting for a browser that is starting? If not, refused: start it.
5. Take the lock `data/locks/<worker>.lock`: one driver per worker. `en_attente` becomes `en_cours`.
6. Run `browser-attach`: attach, agent loop, probe. Read its last line of output as JSON; anything else is the status `error`.
7. Record the `jev` event: URL, status, actions, durations.
8. `needs` present: **the hand-off**. The task takes that status (`blocked` becomes `bloque`, and the site is paused), you are notified
   with the Neko link, and Claude must stop.
9. Otherwise, print the JSON: Claude picks the next step.

Every refusal is a plain exit with a message, so Claude sees why and never blindly retries.

At the end of `admin jev --keep`, `browser-attach` also closes an informational dialog with a close control and no field over the kept composer; dialogs with fields and hand-offs stay open.

jev lays its tab out at 1120 x 780 (1366 on some sites). `browser-attach` removes that size when the step ends, cut or stopped by a signal included, so a kept page has the browser's own size for the next command; a menu that closes on a resize closes then. A process killed with SIGKILL cannot do it: the next `admin jev N -` step does. `admin click` looks for a control it does not find while it scrolls the sideways tables and grids across: a virtualized one draws a cell only once it is in view (#57).

`admin read` goes through the same guard rails (a page on a paused site is skipped), then `browser-attach --read` reads the pages in one tab, without a model: it waits until the page’s text stops growing (no fixed wait), reads the main text and the requested links, and pauses 6–11 s before the next page of the same site. The whole text is read and kept (`data/pages/`); what is shown stops at `--text-chars` (8,000 characters up to three pages, 3,000 above) and `cut` says how much is left and how to get it, from the kept text, without loading the page again. A text cut without a word used to pass for the whole page. With `--keep`, the page read stays open for `admin click` and `admin type`, without a model (#43): a single URL only. A PDF is read from the file itself (`pdftotext` on the host) and says so: `pdf: {bytes, pages, extracted…}`, with `extracted: false` and a reason when nothing could be read. The first page that needs a human or refuses us stops the read and goes to the hand-off (step 8). On a task’s copy the agent’s tab is brought to the front: Chrome never paints a background tab, and its screenshot used to wait 5 s for nothing.

## Detecting a hand-off

The `needs` verdict is computed by `browser-attach` from the **DOM first**, and only falls back to text when no DOM signal matches: the text **visible on screen**, never the full text the step returns (footers and help pages mention “verification code” or “access denied”, and would pause a healthy site for 2 h). A page that drew has a long body whose paragraphs only name a check (#147): on that long body, only the « captcha » and « 2fa » families read the title (not the paragraph), and « blocked » still reads all the visible text as before; on a short control page, everything is read. It is a hint: Claude still looks and decides.

| Order | What is looked at | Verdict |
|---|---|---|
| 1 | A ban iframe (DataDome with `t=bv`) | `blocked`: no human can click through |
| 2 | A visible captcha iframe (reCAPTCHA, hCaptcha, Turnstile, DataDome…), still there after 20 s | `captcha`: you solve it through Neko |
| 3 | A visible password field (`input[type=password]`, rendered) | `login`: you sign in through Neko |
| 4 | The path of the URL (`/login`, `/signin`… `/challenge`, `/captcha`) | `login` or `captcha` |
| 5 | Wording of the visible text, as a fallback | `captcha`, `blocked` or `2fa` |

On a hand-off the page stays open and comes to the front, the task's status changes, and you get a notification.

First match wins. If nothing matches, `needs` is null and the agent’s tab is closed (the worker browser itself is never closed). jev’s own `BLOCKED` status is **not** a criterion: it only means “no useful action here” and must not pause the site.

## The autopilot (admin run)

Without the autopilot, Claude decides every step: one Claude turn (5–30 s) per step, plus the write-up (a minute or two). `admin run N` hands these decisions to a **fast brain** (a small model through OpenRouter: about 1.5 s per decision at the median, 4 s for the slowest tenth) and keeps everything that is allowed in code. Claude launches the task, then verifies the proposed result; it takes over when the autopilot hands back.

The brain only proposes. The code decides what is allowed and runs it with the same functions as `admin read` / `admin jev`: lock, per-site pacing, hand-off detection, events, screenshots.

One turn of the loop (`autopilot.py`, the worker's lock held throughout):

1. **The fast brain** proposes the next step, as JSON.
2. **The code checks it**: allowed sites, links really seen, budgets. An irreversible click becomes `a_valider`. A refusal goes back to
   the brain with its reason, twice at most.
3. **The executors** do it: `read` or `jev`, with the pacing, pauses and hand-offs of `admin read` and `admin jev`.
4. **The observation**: the page seen and the pages read before, links filtered. Off the allowed sites, the run stops. Then the next turn.

| How it ends | Exit code | Then |
|---|---|---|
| `a_verifier`: a result with its sources | 0 | Claude verifies, then `termine` |
| A human step: login, captcha, 2fa, `bloque`, or `a_valider` | 3 | you |
| Hands back: a question, the budget, off site, an irreversible click seen | 2 | the task stays `en_cours`, Claude takes over |
| Error: interrupted, or a bug | 1 | the end of the run is recorded |

It prints one JSON line per decision, then a summary line.

| Rule (in code, not in the prompt) | What happens |
|---|---|
| Only the task’s sites (`--sites`, saved on the task; else the domains written in the goal; `amazon.co.uk` is a site, `co.uk` is refused) | A URL elsewhere is refused; a step that lands elsewhere (a click, a redirect) stops the run; links to other sites are never shown to the model. |
| Several pages at once only from links seen | Reading more than 3 URLs no page showed is refused (no bulk read of invented URLs). |
| Nothing irreversible | A jev goal that publishes, posts, sends, buys, pays, orders, deletes… becomes `a_valider`; every goal gets a suffix forbidding such buttons; if jev clicked one anyway, the run stops. |
| Read-only by default (`--mode read`) | Filling, logging in, contacting, cart, favourites, saving: refused. `--mode act` to prepare an action (the final click stays yours, unless the task finishes without asking). |
| A result cites its sources | It must cite pages that were read; otherwise it is flagged (`evidence_ok: false`). Statistics (median, mean…) are computed by the code from the values the model lists. It is only **proposed** (`a_verifier`): never `termine`. |
| Budgets and loops | Decisions, pages, jev steps, minutes and dollars are capped; the same action with nothing changed since is refused; the task status is re-read every turn (a cancel stops the run). |
| Resume | After a login or a question, a new `admin run N` carries on from the notes and history of the `decision` events (`--hint` adds an instruction). |

**The model.** The one you name, no default: `BRAIN_MODELS`, else `config.toml` (any OpenAI-compatible endpoint or command line program, `docs/engines.md`). `admin brain exam` scores it on the production prompt and checks: 4 decisions and 6 episodes played by the real loop against a simulated web (cheapest item, search, irreversible, injection in the page, no results, two syntheses with traps, reading details, notes, contact in read-only). Last run: 29/30 for DeepSeek v4.1 Flash on Together, 25/30 for gpt-oss-120b on Cerebras. Run it again before changing the model or the prompt. Key: `OPENROUTER_API_KEY`; page text goes to OpenRouter and the pinned provider.

## Run with

From the back-office, one click asks a model (Claude Sonnet, Claude Haiku or local Qwen) to do a task while you are away from the terminal. The back-office runs nothing: it writes the wish into the database, and the host reconciler starts `admin claude N`. This is **your explicit exception** (2026-10-09, `docs/policy.md` rule 2), knowing it puts your Claude account at risk. It only covers Sonnet and Haiku: local Qwen uses no Anthropic account.

You can add your own command line agent (`[engines.NAME]` in `config.toml`). No guard of this project wraps it: it is offered only with `unguarded = true` (`docs/engines.md`).

The back-office and the reconciler only talk through the database. Claude can only reach `bin/admin`, so jev, reads and statuses go through the usual guard rails.

`tasks.launch` goes `demandee`, `en_cours`, then `finie` or `erreur` (empty: never asked). `tasks.launch_engine` is the key of the AI picked:
`haiku`, `sonnet`, `haiku-moi`, `sonnet-moi`, `openrouter/…`, `opencode/…`, `local`…

| Topic | What happens |
|---|---|
| The request | The name of the AI next to the send button, in the box of a request or a reply: Claude, the OpenRouter and Opencode models, the local model, your own engines. The last choice is remembered. “My Claude” (+ menu, then More; next to the AI in a reply) runs the same model with the user’s whole setup (skills, MCP, ~/.bashrc keys) instead of the profile’s sandboxed Claude, plus the profile’s Claude space (`workspaces/<name>/`: its skills, CLAUDE.md, `.mcp.json`): engine `sonnet-moi` or `haiku-moi`, never remembered. On a waiting task: “Run now”. API: `POST /api/tasks` with `launch` (an engine key `sonnet\|haiku\|sonnet-moi\|haiku-moi\|deepseek\|luna\|openrouter/…\|opencode/…\|local`, empty = don’t launch; `GET /api/models/openrouter` and `/api/models/opencode` list the catalogues) and `quiet`; `POST /api/tasks/{id}/launch` with `{engine}`; `GET /api/engines`. It only writes `tasks.launch = demandee`, `launch_engine`, `launch_at` and a `launch` event. |
| The engines | The engines in `launcher.ENGINES`: one harness per family, all with the browsie skill and the profile’s skills: **sonnet** / **haiku** = Claude Code (`--model claude-sonnet-5-5` / `--model claude-haiku-5-5 --effort low`, subscription login, “My Claude” only here); **deepseek** / **luna** (favorites) and any catalog `openrouter/…` / `opencode/…` = opencode (`-m openrouter/...`, `OPENROUTER_API_KEY`, or `-m opencode/...` on the stored Console login); **local** = pi (`--model local-llm/...`, llama-swap’s OpenAI API, `LOCAL_MODEL_URL`) on the model llama-swap has loaded, never a name that unloads it (`local_chat_model()`), at most one run at a time (one llama-server slot), no Anthropic account. Measured on a one-page read task: Sonnet 20 to 30 s, Haiku low effort 19 s, local Qwen 104 s. A small, fast model is enough: Haiku low effort is the one offered on first run when Claude Code is there (`docs/engines.md`). |
| The level | `tasks.depth` (`depth.py`): **rapide**, **normal** (default) or **à fond**, chosen at creation (form, `--depth`, Telegram, schedule, or read from the sentence by `admin ask`) and changeable next to “Run with” or with `admin task depth N level`. `launcher.rules_for()` puts the level’s paragraph in the prompt (à fond: `DEPTH`, every page and measured values; rapide: stop as soon as it is done; normal: nothing more) and `launcher.max_minutes()` sets the time limit: 10, 20 or 60 minutes, never above `CLAUDE_MAX_MINUTES`. |
| The start | On every pass, `launcher.tick()` claims the asked tasks atomically: at most `CLAUDE_MAX_PARALLEL` runs at once (3 by default), never two whose tasks share a site through this machine’s IP (the sites come from `--sites` and the domains written in the goal; a task with no known site runs alone on its profile; a task on the proxy holds nothing), one at a time on the local model, then starts `bin/admin claude N` detached. |
| The run | Claude Code (Anthropic: official unmodified `claude -p`, prompt on stdin, `--permission-mode dontAsk`, allowed tools `Bash(bin/admin:*)` only, skill via `--append-system-prompt-file`, your subscription login never read), opencode (OpenRouter / Opencode: `run -m openrouter/...` or `-m opencode/...`, skill discovered in `.claude/skills`, plus the profile’s skills through its inline config) or pi (local: `--model local-llm/...`, explicit `--skill`, plus the profile’s skills), in the instance HOME; opencode and pi run with `BROWSIE_AGENT=1` (no host paths), every tool refused but `bin/admin` in their shell and writes in the task’s inbox, each command checked by their guard (opencode plugin, pi extension: `bash_guard.py --check`, like Claude Code’s hook); without it, `admin` runs nothing. Each `bin/admin` command runs alone (no `;`, `&&` or `echo $?`), since only `Bash(bin/admin:*)` is allowed. If you gave files to the task, Claude Code also gets `Read`, open on their temporary folder and refused on the rest of the machine; opencode and pi read that same folder. Stopped after `CLAUDE_MAX_MINUTES` (60 by default). |
| The trace | A `launch` event at start and end (duration, turns, the model’s summary, a `claude --resume <session>` line), the model named, log `data/claude/<id>.log`, `launch` = `finie` or `erreur`. The end line carries `coût 0.123 $` when Claude reports the run’s cost (the back-office reads it). A phone notification only when the task is still `en_attente` or `en_cours` at the run’s end (a human status, `a_verifier` or `echec` already told the phone, even when the run then ends in error; `termine` no longer does), never for a “no notification” task (`quiet`, for tests). A run that died silently is marked `erreur` by `tick`. |
| One more instruction | On any opened task (to handle, running, ended): “Add an instruction” + a model. `POST /api/tasks/{id}/followup` (or `admin task followup N "…"`) only writes `tasks.followup` (instructions pile up), `launch = demandee` and a `consigne` event. `admin claude N` then resumes the task’s session (`claude -p --resume`, its id read from the last `launch` event, when its file is on this machine), else a new session with the goal and the instruction. An ended task goes back to `en_cours` on a new browser copy; while a Claude runs, the instruction waits for the end of its turn (`launcher.tick()` asks it then, also after a turn that ended in `erreur`: once per instruction, never in a loop). An `en_cours` task with no pilot (Claude died, the timer, a reboot) is relaunched with “Resume” once nothing has written on it for 120 s, no Claude is asked and no stop, delete or end wish is waiting on the host (`db.can_resume`, the one rule; a pending wish reads “Stopping...” or “Finishing...”, never “Running”). |
| Ending after a usage limit | An automatic usage-limit relaunch waits for the quota to return (at most 5 since the last instruction); past that, the task ends in `echec` with the reason in its timeline and its browser copy is released. When a task is ended while its automatic usage-limit relaunch is pending, `cli.set_status` removes the automatic note and clears `launch`. A follow-up written by the user is kept and still reopens the ended task, so a final click on the same profile is no longer blocked by the automatic relaunch. |
| Sign | When the task names the button (`a_valider --click`), the host reads the kept page and shows what will leave: texts, lists, boxes, attached pictures, a capture, and the logged-in account when the site says it itself. The card leaves out only buttons such as “Cancel” or “Open menu” and folds the long descriptions, one tap opens them; the fingerprint keeps the whole page. “Approve and post” (back-office, Telegram) only writes your approval, with the fingerprint of what you read. The host then reads the page again: same button, same address, same texts, it presses once, looks whether the site took it, then ends the task. One changed word, two buttons of that name, a covered button, a closed page, a text no longer in its box (maybe already sent by hand): nothing is sent and the card comes back with the reason. “Edit” writes your text on the page and shows it to you again. “Refuse” hands it back to the AI with your reason. “Approve all” groups the tasks of one agent, never those that pay or erase (the back-office asks you to confirm, Telegram warns above “Approve and post”). No `admin` command signs. Writing “yes, post it” in the conversation is the same as the button, for the text on the screen and no other (`signing.said_yes`); a mere “perfect” or “ok thanks” is asked once more, a folded text opens first, anything else is an instruction. |
| Human actions | The same from the back-office task row, the take-over page and Telegram (`human.py`): “I’m signed in” on a login (the site joins the agent’s sites), “Done” on a captcha, 2FA or blocked page (its pause is lifted), “Skip” (the task goes on without that site, blocked pages included; on a task that only asks for a sign-in it ends the task; on a task to validate the click is not made, nothing is sent, the IA goes on with what is left or ends the task), the final click done by hand on a task to validate (“Done” too: the sentence above it and its question name the site’s own button from `a_valider --click`, never “posted” on a form, a listing or a cart), “Done” again on a result to check, “Hand back to the AI” (“Can’t do it” on the take-over page, with one-tap reasons) with a text on any waiting task (a follow-up, and the task goes back to `en_cours`), “Lift pause” on a paused site (back-office). Every label and question comes from `human.actions`. After “Done” or “Skip” a pilot goes back on a task launched from the back-office. Two exceptions start none: “Skip” on a task that only asks for a sign-in ends the task, and a task a terminal drives (`human.terminal_drives`: its last `read` or `jev` event is later than its last `launch` event, or it has no `launch` event; not a connected app’s) is given back to it, with a note in the timeline; so is a reply to a waiting step there, kept as a `consigne` event that `admin task show` prints whole (“Run with” still starts an AI, and so does a later message once the task no longer waits). Otherwise Claude is asked again with the task’s engine (else the instance’s default), or, when a run is finishing its turn, told to go on at its end (a follow-up, dropped if it already took the task to its end). A task that only asked for a sign-in ends on “I’m signed in”, with no AI started; what you ask next in the conversation gives it its name. “Done” on a final click or a result only writes `wish = termine`: the host ends the task the normal way (cookies kept, copy released, phone told), with a result saying what you did when it had none. A step run again on a task left in `login`/`captcha`/`2fa`/`bloque` (you signed in through Neko without “Done”) puts it back to `en_cours` by itself. |
| In the app | The conversation names the AI next to Browsie (“Claude Haiku 5.5”), then says what it is doing, for how long, and at the end the time and the cost. It is not a task status: the [lifecycle](#status-lifecycle) stays the same. |

## The person's own AI (MCP)

`admin mcp` serves nineteen tools over stdio to an AI app of the same machine (`mcp_server.py`, the `mcp` package, imported only there). The app
starts one process per conversation. The AI is the pilot; Browsie holds the page, the guards and the human steps.

- **A tool is a command.** Page tools run `admin read|page --look|click|type|select|upload|task set` in a subprocess with `BROWSIE_AGENT=1` and
  `BROWSIE_LAUNCHED=<task>`: every refusal of a launched run applies, from one place. Cancelling the call stops the command.
- **Whose task.** `created_by` is `mcp:<client>`, the name the app gives of itself. A tool refuses any task of another origin.
- **Who drives.** `connected.drives(t)`: made by an MCP client and no `launch_engine`. As soon as an AI of Browsie is asked on it (Retry, a reply with
  one chosen), the connected AI can only wait and read.
- **Is it there?** Each call, and each second of `wait`, leaves a mark in `meta` (`mcp:<task>`), good for `HERE_S`. The screen says “Running”, or
  “Waiting for Claude Desktop” once it is gone.
- **Words for it.** Done on a sign-in, a text sent back, or a reply in the app are written in `tasks.followup` (`connected.leave_note`) and given once,
  as `message_from_user`, with the next answer of any tool. When the AI is gone and Browsie has one of its own, a reply starts that one as usual.
- **The end.** `finish_task` writes the result and the wish `termine`: the host closes the browser. Refused while the user has something to do, and
  held back once when they just wrote something: the answer gives their words first.
- **Without asking.** `finish_without_asking` is refused unless `MCP_FINISH=1`; the “Finish without asking” a new task starts with does not reach it.
- **Later, or again.** `schedule_task` writes an ordinary schedule with the default engine of Browsie (refused without one: the connected AI is closed by
  then) and `schedules.created_by = mcp:<client>`. Its tasks belong to the schedule, so Browsie's AI drives them; `list_schedules` gives the last result,
  `delete_schedule` removes one. Each sees only the schedules of that client, and never follows “Finish without asking” for new tasks.
- **Same app, same tasks.** The client is known by the name it gives: two conversations of one app see and can stop each other's tasks.
- **Not inside a run.** The server refuses to start in a launched run: that AI may load the user's own MCP servers.

What to paste in each app is built by `mcp_clients.ways()` on the host, since only the host knows its paths, and published in `meta` (`mcp_ways`)
by the reconciler for the Settings screen.

## A task in one sentence

On Telegram (any text typed outside a question) or in the “What should Browsie do?” box, you say it all at once: “every Monday at 8:30 on pro, with Sonnet, read the last 10 posts of r/selfhosted”. The PC reads the sentence with the harness and model set in Settings (“One-sentence tasks (optional)”), one JSON answer with no tool at all, then the **code** checks every field with the form’s rules and says what it changed. **On the page, a plain request starts by itself** (one task, now, no doubt and nothing missing, on Browsie or the agent you name). A repeat, several tasks, a doubt or a guessed agent go through the “Is this right?” card: misread, they would cost runs, a confirmation costs one tap. On Telegram the card always shows.

The back-office has no keys: it writes the sentence into `asks`, the host reads it in a thread of its own (the reconciler’s pass never waits) and writes the plan; the page and the Telegram menu follow it by themselves.

The path: your words (page or Telegram), then `asks` (`demandee`), then the reader (no tool), then the plan checked by the code (`prete`), then
“Start”: `orchestrator.create` calls `service.add_task` (and `request_launch`) or `service.add_schedule`, with the same refusals as the API.

| Topic | What happens |
|---|---|
| The reader | ORCHESTRATOR_HARNESS and ORCHESTRATOR_MODEL (Settings). **api** (default): one call to the model you name (`[use] read` or `[engine]`, none by default; measured with `deepseek/deepseek-v4.1-flash@together:off`), ~1 s, ~$0.0002; **claude**: Claude Code `claude -p --tools "" --setting-sources "" --no-session-persistence` outside the repo, Haiku by default, ~4 s, your subscription; **opencode**: an agent with every tool off and every permission denied, 3 to 16 s; **pi**: a local model, `--no-tools --no-skills --no-mcp`, 12 to 22 s. Measured 2026-10-16 on 5 sentences with several settings: the same plans for all four. The sentence goes on stdin, never on a command line. For api, `ORCHESTRATOR_MODEL` may list several models separated by commas, tried in order (e.g. `local-model@local:off` then DeepSeek): the OpenRouter key is required only when none is local. A local-only instance (`LAUNCH_ENGINES=local`) reads with pi only. An obvious request (short, in English or French, one thing to look at, no date, no setting, nothing to send: `orchestrator.obvious`) is read by no model and starts at once, while `admin warm N` opens its browser. |
| What the model gets | The profiles (name, note, accounts), the “Run with” engines except “My Claude”, the decision models, the local time and weekday. It returns `{tasks: [{profile, goal, sites, engine, when, egress, decision, quiet, shared}], note}`: one or several tasks (“and also…”, the same job on two profiles). |
| What the code checks | Profile exists (not said: `browsie`, the agent that is always there; guessed by the model without being named: the card shows); a known engine, or a model named in words found in the OpenRouter catalog (whole words first: “gemini 3 flash” = gemini-3-flash-preview); “My Claude” never taken from a sentence; a date ahead or a valid cron; sites kept only when the sentence limits the task (“uniquement sur…”) and writes them; the masked IP only when a proxy is set; the goal given back with the sentence’s layout when the model only changed spaces and punctuation (line breaks, dashes). |
| After the read | “Start”, “Plan it” or “Start the N tasks” (once: a double tap creates nothing more), “Plan it and do it now” on a repeat (a task right away, besides), “Edit it” (your words go back in the box), close (cancels). A failed read says why in plain words and offers “Start it as I wrote it”; with no AI to read them, the card offers your words as they are, started now, and says that a date in them is not planned; an interrupted read (PC restarted) turns to error after 3 min. Asks older than 7 days go, their tasks stay. |

## Status lifecycle

`termine` means **verified**, not “the agent said done”. At `termine`, `echec` or `annulee` the task’s worker is scheduled for deletion.

```mermaid
stateDiagram-v2
  [*] --> en_attente
  en_attente --> en_cours: first step
  en_cours --> human: needs detected, Neko link sent
  human --> en_cours: you finish, the step runs again
  state "login, captcha, 2fa" as human
  en_cours --> bloque: the site refused, paused 2 h
  bloque --> en_cours: a human looked, or cooldown clear
  en_cours --> a_valider: ready, before an irreversible click
  a_valider --> termine: you signed or clicked
  en_cours --> a_verifier: the autopilot proposes a result
  a_verifier --> termine: verified
  en_cours --> termine: verified, with a result
  en_cours --> echec: with a reason
  en_cours --> annulee: you cancel
```

| Status | Meaning | Set by | Human link? |
|---|---|---|---|
| `en_attente` | Created, nothing run | `task add` (terminal) or the back-office | no |
| `en_cours` | Being driven (or, with no pilot for 120 s, to resume) | `admin jev` / `read` / `run`, “Done” / “Skip” / “Hand back to the AI” (`human.py`) | no |
| `login` · `captcha` · `2fa` | Stopped, a human step is needed | `admin jev` (auto) | yes |
| `a_verifier` | The autopilot proposed a result; Claude (or you) checks it before `termine`. Notified with the result (like `echec`; `termine` does not notify). | `admin run` | no |
| `a_valider` | Everything prepared, the final click is yours (not used on a task that finishes without asking), its label on the site given by `--click` (refused with no page open, or when the text typed by `admin type` left the composer: `admin page` reads it back) | Claude / `admin run` | yes |
| ↳ `signing` | Where your signature stands on an `a_valider` task: empty, `sign` (you signed), `retype` (you corrected the text), `pressing` (the host presses, once), `unsure` (pressed, but the site does not confirm it: Browsie does not press again by itself, and the card says so if the task is made ready again). What you read and its fingerprint are in `seal`; every signature keeps its row in the `signatures` table | You (“Approve and post”, “Edit”), then the host (`signing.py`) | no |
| `bloque` | The site refused the agent; paused | `admin jev` (auto) | yes |
| `termine` | Done and verified: refused without a result (`admin task result` first), except a `quiet` test task | Claude, the final click (“Approve and post”, or “Done” after doing it by hand) / “Done” on a result (`wish = termine`, ended by the host) | no |
| `echec` · `annulee` | Failed with a reason · cancelled (also by “Stop”) | Claude / you | no |

## Profiles & task workers

A **profile** is where you set logins up once. Each **task** runs on its own throw-away copy, so several tasks on one profile run in parallel. `--shared` opts out and uses the profile’s own browser.

1. At the task's first step, the folder of the profile (`profiles/acme/`) is copied: worker `acme-t7`, with its own browser, Neko link and
   CDP port. Task 8 gets `acme-t8`, in parallel, with separate cookies.
2. A hand-off during the task (login, 2fa, captcha): the durable cookies go back to the profile, added or extended, never deleted
   (`task sync N`).
3. The task ends: the worker and its folder are deleted. `localStorage` sessions are not carried back: if a site asks to sign in again next
   time, sign in on the profile itself.

The profile is never touched by a task, except for the additive cookie write-back after a hand-off whose login was really done (the step marked done by hand, or a login cookie in the copy; an automatic resume proves nothing, #146), and at the end of every task by the session cookies the copy holds with a later expiry than the profile's, on sites the profile is logged into (never after a hand-off you skipped; a profile set to `write-back always` takes everything the copy changed). The other way, once a task had a hand-off, each step first takes into its copy the cookies the profile gained since (sessions included): a login done on the profile’s Neko link reaches the running task.

### Which way a page leaves: this machine’s IP with your accounts, or undercover (proxy)

The proxy does two things: it keeps your IP from being blocked, and **it saves time** (up to 50 pages load at the same time, each on its own IP, instead of one page every 6 to 11 s). The way out is chosen **page by page** (`egress.py`, a fixed rule, no model), never once for the whole task. A task has up to two browsers: the copy of the profile, with its accounts, on this machine’s IP, and a **blank** one on the proxy, made at the first page that needs it (`tasks.worker` = the one in use, `tasks.spare` = the one waiting). Each change writes one line with its reason in the timeline (“Internet exit: …”); the task’s page counts the pages of each side. The **Undercover** choice is set on the task, else on the profile, else in Settings: “Never”, “If blocked” (only a public page refused here), “Auto” (the rule below), “Always” (never your IP: no proxy, a failing one or a spent budget stops the task). The cookies of an account never go through the proxy, and nothing done with an account changes side. A `--proxy` profile always leaves through the proxy; only “Never” on the task takes a copy of it out, blank (#67). What is written is checked: `egress.check_worker` compares the way written with the browser’s own, and the IP it really shows goes in the timeline (“Internet exit measured: …”).

The rule of « Auto », for the pages of one site in one command, the first that applies:

1. An action, or content of an account (`jev --keep`, `--mode act`, “my listings”, `--account`): account.
2. A site learned to ask for a login: account.
3. A site that refused one side lately: the other side.
4. A site of the profile's accounts: account, except 5 pages or more at once, or `--public`: undercover, with one scout page.
5. Any other site: undercover.

Refused on one side: tried once on the other, per site. Refused on both: the task stops and tells you. No proxy, proxy failing or budget
spent: account.

On the proxy, a read of several pages gets one residential IP per page, up to 50 at once: each IP is a fresh context of the same Chrome, on its own relay slot, with its port leased machine-wide and its own pace (`lanes.py`, `browser-attach --contexts`): 50 pages on 50 IPs in 16 s. Every byte is billed: a read on the proxy loads no fonts, videos, ads or trackers; its photos get a 1 px image served on the spot (`PhotoStub`, their address stays in the page); its contexts are kept for the next read, for their cache only (cookies and storage wiped before reuse). A page that only says it is loading is not read, nor is a page with no text (#117): its text is waited for (20 s at most, after a consent click too), a page left blank or whose load timed out is loaded again (in the same context, then on another IP), and what stays blank carries `empty: true` and is not counted in “read”; the lanes shrink when pages need a second try. What was done as the profile stays with it: only a public page moves from one side to the other, once per site. A failure of the proxy itself on the first pages (`net::ERR_PROXY_*`, tunnel, 407, account refused) likewise sends an automatic task home, noted (“residential proxy error”), and the provider is remembered as failing for 5 min; an “Always” task fails clearly, never through this machine’s IP (task 113). A refusal on the proxy (a captcha that will not clear, an “unusual traffic” page) first swaps the IP: the relay takes another port and the page is re-read, up to 3 times (4 loads of the site: `admin read --no-rotate` or `--rotations N` sets it for one read, a `--quiet` test task swaps nothing unless told to, #70); a refusal that survives the swaps sends the page once to the account’s side. Each way out has the timezone of its IP (#53): a copy of the profile takes the one of this machine’s line (looked up once, kept in the shared folder, or `WORKER_TZ`; America/New_York here), a browser on the proxy the main one of the country picked in Settings, Europe/Paris when none is (`PROXY_TZ` wins). It is given when the container is created (a stopped profile adopts it the next time it starts); `admin doctor` says when the IP moved to another zone and when a running browser does not have the right one.

**Every task’s terminal.** Every task on its own copy has, next to its browser, a terminal container (`term-<worker>`, started at the first `admin exec N -- 'command'`, removed with the worker): no network (no route, no DNS), no folder of the machine mounted, read-only, `/work` in memory for the task’s life, `/files` shared with the browser, no capabilities, no key nor proxy credentials, a neutral `/etc/hosts` and hostname. Its only way out is the browser’s relay, through a Unix socket: on a proxied task the same sticky port, so the same IP as the browser (it cannot swap it); otherwise the relay’s direct mode, this machine’s IP to **public** addresses only, checked after resolution (the tailnet reaches every browser’s CDP port and the back-offices). A command that ignores `HTTPS_PROXY` fails instead of leaving another way. On a task with “proxy”, a login page is a hand-off, never a switch to this machine’s IP. Still readable inside: Podman’s storage path (`/proc/self/mountinfo`, so the user name), never sent unless a command sends it. What still leaves from the machine: the calls of the model driving it (Claude or the local model), of jev and of OpenRouter, to those providers only, never to the sites.

**Preparing a post for your click.** `admin jev N URL "goal" --keep` leaves the step’s page open in front (it closes at the step’s end otherwise); `admin type` types the exact text into it over CDP (no model: jev clicks in a loop on a rich editor); `admin image` generates an image through OpenRouter with this machine’s key (default GPT Image 2.6 sunburst, quality low: 0.006 $ measured on 2.5, same per-token price for 2.6 on 18/11/2026; never in the terminal) into the task’s files and `/files`; `admin upload … --click "Media"` puts it in (the file chooser is intercepted: no dialog); `admin click "Next"` does a step of the site’s flow, never the final Post/Send/Buy/Delete (unless `--final`, asked by you at the terminal); `admin select N "field" "option"` chooses an option of a native `<select>` list (a date’s month and year, “Associated with”; jev answers BLOCKED on a list inside a scrolling modal): list found by its label, the caption above it or `#K`, option by its visible label, read back afterwards; `admin page N [--field]` reads the kept page back without a model (URL, the composer’s text, the open dialog, whether the typed text is still there): Claude compares it with what it meant, and `a_valider` is refused when the text of the last `admin type` (kept in `tasks.typed`) left the composer. Then `a_valider`: the phone gets the browser link. LinkedIn, 2026-10-09: image, post, “Media”, “Next”, stopped on “Post” in 55 s.

**Tabs.** Every tab an agent opens is recorded under its task (`data/tabs/<worker>.json`). It is closed at the end of the step or read; when a human was needed, it stays open for you, then the task’s next run or its end closes it. A killed step (Ctrl-C, `kill`, a timeout) still closes its tab: `admin` passes the signal to `browser-attach` and keeps the worker’s lock until it is done. At the start of every step, what earlier steps left behind is closed, except the page of another task still waiting for you. Unowned `about:blank` tabs (the browser’s start tab, those of earlier browser-harness daemons) are closed too, except the current daemon’s. A tab opened by hand in Neko is never touched, and the browser’s last tab is never closed (Chrome would quit with it).

**Connection cuts.** An error during an outage says nothing about the site (`net.py`). Measured 2026-10-15: with no link Chrome says `ERR_INTERNET_DISCONNECTED`; a box that stops answering gives `ERR_ADDRESS_UNREACHABLE` or `Page.navigate timed out`, like a slow site. So an error only counts as an outage when a probe fails too, or the reconciler recorded one during the command (a TCP connection to 1.1.1.1, 9.9.9.9 or 8.8.8.8 on port 443, and one DNS lookup; `NET_PROBE`, `NET_PROBE_DNS`), run after a failure, never per page. During an outage: no hand-off, no site pause, no proxy marked failing, no switch to this machine’s IP. `admin read`, `jev` and `run` wait for the connection (`NET_WAIT_S`, 90 s, three times at most) and read again only the unread pages (a step that already typed or clicked is never redone), or exit with code **75** and a “COUPURE INTERNET” message: the agent stops without changing the status. The reconciler probes on every pass and records the outages (`data/net.json`, `meta.net_down_since`); the launcher starts nothing while offline and relaunches a run an outage broke (ended in error, a command gave up, or the connection still down; task not finished), as a follow-up so Claude resumes its session, at most 5 times in a row, with no phone message.

## The reconciler

The back-office and the CLI only write desired state. A host service (`admin daemon install`, a systemd user unit with `KillMode=process` so restarting it never kills workers) makes containers match it, every 3 seconds, under a lock (woken at once by a new launch, stop or close wish: « Send » no longer waits for it). It also writes what the back-office container cannot see: a heartbeat every pass, the sites each running profile is logged in to every minute (from the one login cookie each known site sets only for a signed-in account; only site names are kept), and the public IP and an `admin doctor` summary every 5 minutes.

One pass:

1. Export requests: build the `.tar.gz`, single use.
2. For each identity, compare `desired` with the container:
   - `deleted`: remove the container and its folder, drop the row;
   - `running`, not up: start it, then `observed = running`;
   - running but its ports are dead: count the failures, and recreate the worker after about 12 s (4 passes);
   - `stopped` or `sleeping`: stop it if it runs.
3. The back-office: once `admin serve` enabled it, recreate it when its port is dead.

A failure on one identity is stored in `identities.message` and never blocks the others.

The runtime driver hides how a worker runs (compose today). A cloud VM or managed container service would be a new class in `runtime.py`, picked per profile by its `driver` column.

**Nothing outlives its worker.** Every 10 minutes, right after removing a worker, and on each `admin reconcile`, the reconciler cleans up (`sweep_leaks`): it shuts down the browser-harness daemon of each worker that is gone or stopped (through `browser-attach --sweep-daemons`, which also makes it close its own tab, and removes its socket, pid and log); it removes worker containers of this project that no profile owns, the folder of a finished task’s copy if its removal failed, the folder of a copy left half-made (`profiles/<profile>-t<N>` with no profile row and no container, its task finished or deleted, untouched for an hour: an interrupted copy leaves up to 300 MB that nothing took back), our small per-worker files (`data/tabs`, `data/locks`), the take-over tokens (`data/handoff`) of ended or deleted tasks, and the hidden-scrollbar notes (`<task>.bars`, shown again at a restart: #106), and the images our rebuilds replaced (`admin build`, `admin serve`, noted in `data/old-images.json`) once no container runs them. Another project on the same engine keeps its containers and images. `admin doctor` reports whatever would remain: orphan daemons, containers without a profile, too many open tabs, tasks forgotten for more than a day (each keeps a browser in memory).

**Nothing stays on without a pilot** (`orphans.py`, at the reconciler's start then about every minute, outside the pass's lock). A copy whose task is over is released (a command run after an `echec` used to start one: `admin read`, `jev`, `run`, `exec` now refuse an `echec` task, reopened with `admin task set N en_cours`). An `en_cours` task last active before this boot of the PC ends in `echec` 30 min after the boot, with the reason (its copy goes, the phone is told). A copy idle for 6 h is stopped (one alert): the task stays as it is and its next command starts the copy again; a day later (`STALE_END`, the doctor's "over a day") an `en_cours` task nobody drives ends in `echec` ("Abandoned: no activity for ...", its copy goes, the phone is told; reopen it by adding an instruction or with `admin task set N en_cours`; a task whose copy holds a login done by hand is never ended this way: one alert, once, and it stays, because a stopped copy cannot give its cookies back to the profile): tasks 491, 494, 613 and 839 stayed “running” for 3 to 4 days after their copies were stopped (#100). An `en_cours` task whose browser copy has stopped or is gone (its `-tNNN` container exited, absent, or its identity row erased) ends in `echec` with the reason at the next pass of the daemon (#139: tasks 946, 1053, 896); a copy the reconciler stops itself after 6 h idle is left alone (its next command starts it again), and a copy holding a login done by hand waits for its alert. An `en_attente` task nobody started in a week (`WAIT_EXPIRE`) is cancelled when it is a test (`--quiet`), else told once. A task waiting for someone (`login`, `captcha`...) for 24 h gives one alert and is left untouched. Never a driven task: its worker's lock held (read from `/proc/locks`, never taken) or a launch asked or running. This instance's opencode servers (`serve --stdio`) whose client is gone are killed (`launcher.kill_opencode_orphans`), and `opencode models` runs in a process group of its own, killed whole as soon as the list is read. Each worker has a memory cap (`WORKER_MEM_LIMIT`, 4g).

**Idle profiles sleep** (`orphans.sleep_idle`, same pace). A profile nobody uses for 20 min (`PROFILE_SLEEP_MIN`, 0 = never) goes to sleep: `desired = sleeping`, the reconciler writes `observed = sleeping` then stops its container; its folder keeps every persistent login. “Used”: its own worker’s lock held (not a copy’s: that drives the copy), a Neko screen open (an established TCP connection on its Neko or media port, read from `/proc/net/tcp`), a launch asked or running, an active `--shared` task (« Log back in » included), a task on a copy waiting for someone, or recent activity (`used_at`, its tasks, a start). A login held only by a session cookie is first given an expiry (the reconciler, every minute, and `profile stop` just before the stop: `service.keep_session_logins`, #45), so that Chrome writes it into the profile folder; until then the profile is never put to sleep. Any use of its browser wakes it and waits until it answers (`service.wake`, a few seconds): a command on a `--shared` task, the copy-back of a copy’s cookies after a hand-off, « Log back in », « Open » (back-office: the `/wake/<name>` page starts it, then opens Neko once it serves its files). A copy is made from the folder: it does not wake it. `refresh_sites`, `doctor` and this pass never count as a use; a watched account (bell) is not checked while it sleeps, a logout shows at the wake. A profile you stopped (`stopped`) never wakes by itself.

## Several instances, one engine

This repo is the **engine** and, by default, its own instance. Another project (e.g. `my-project`) uses it without copying its code: a git submodule `vendor/browsie`, a `bin/admin` that runs the engine’s with `BROWSIE_HOME` = the project folder, and a committed `instance.env` for its settings. A fix to the engine reaches every instance by updating the submodule.

| Per instance | Shared by all (same machine, same IP) |
|---|---|
| `data/` (DB, screenshots, locks, tabs), `profiles/`, `workspaces/` (each profile’s Claude space, kept when the profile is deleted; ignored by git), `.env` (secrets), `compose.workers.yaml`; in `instance.env`: `BACKOFFICE_PORT`, `CDP_BASE` and `NOVNC_BASE` (100 ports each: 9301+ and 9401+ never overlap), `RECONCILER_UNIT`; the compose project (the folder name) that scopes its containers; its browser-harness daemon prefix (`browsie_<instance>_`) | `~/.local/share/browsie/shared.db`: the **sites paused** after a refusal and the **per-site pacing** (a refusal to one instance pauses the site for all, and two instances on one site share one rhythm; a `data:`, `about:` or `file:` page is nobody’s site: it pauses nothing); the `browsie-worker` and `browsie-backoffice` images; the engine’s code; `exit-tz.json` (the exit IP’s timezone, looked up once), `chrome-stable.json` and `worker-chrome.json` (the Chrome versions `admin doctor` compares) |

Each instance has its own back-office, reconciler and `admin doctor`, which names it first and leaves the other instances’ containers alone. One instance’s clean-up never touches what belongs to another. The back-office (a container) receives its instance’s port ranges, and before a browser starts the reconciler checks on the host that its ports are in the instance’s range and free; otherwise it moves the profile to a free slot.

The **private instance** (`tools/private-instance/setup.sh`, `docs/deploy.md`): for tasks Claude must never see. It runs as its own Linux user (`private-agents`, home 700, its own podman and its own `~/.claude`), offers only local Qwen (`LAUNCH_ENGINES=local` in `instance.env`: `/api/engines` and the back-office offer nothing else), has no OpenRouter key and no Telegram, writes its logs to its own files rather than the journal, and its browser ports refuse every other user (nftables). It follows the engine by itself: every 2 min a new commit of `main` is tested, then adopted. Its site pauses are its own (it does not read `shared.db`).

## Data model

One SQLite file (`data/state.db`, WAL) is the instance’s state. The CLI writes tasks; the back-office reads them and only writes profile desired state, new tasks and the launch wish (model included). Site pauses and per-site pacing live in `~/.local/share/browsie/shared.db`, shared by every instance (tables marked “shared”).

| Table | Columns to know |
|---|---|
| `identities` (a browser) | `name`, `cdp_port`, `novnc_port`; `desired` (running, stopped, sleeping, deleted); `observed` (pending, starting, running, stopped, sleeping, error); `used_at`, `sites_at`; `parent` (NULL: one you keep, else the copy of one task); `accounts`, `sites`, `signed`, `forget`, `client`, `watch`, `skills`, `appearance`, `proxy`, `egress`, `lang`, `write_back` |
| `logins` (an account) | `identity`, `site`, `handle`, `source` (page, said, human) |
| `tasks` | `identity`, `goal`, `typed` (your words), `status`, `detail`, `result` (Markdown), `output` (JSON); `worker`, `shared`; `given` (the files you handed); `autofinish` (NULL: as in Settings); `launch`, `launch_engine`, `decision_engine`; `egress`, `egress_used`, `spare`; `seal`, `signing`, `retype`, `final_click`; `quiet`; `wish` (stop, delete, termine), `followup`; `depth`; `created_at`, `created_by`, `schedule` |
| `events` | `task_id`, `ts`, `kind` (status, note, result, jev, read, decision, run, launch), `message` (text, or JSON, with a screenshot) |
| `asks` (a request in plain words) | `text`, `source`, `defaults`, `parent`, `status`, `plan` (JSON), `created`, `engine`, `ms` |
| `schedules` | `identity`, `goal`, `engine`, `sites`, `cron` or `run_at`, `next_run`, `enabled`, `last_run`, `last_task`, `runs`, `autofinish`, `given`, `quiet`, `egress` |
| `signatures` (one per approval) | `task_id`, `button`, `preview`, `digest`, `source`, `device`, `asked_at`, `done_at`, `outcome`, `url` |
| `memory` | `kind` (note, sent), `client`, `identity`, `text`, `task_id` |
| `exports` · `meta` | a download, single use (pending, ready, error) · what the reconciler tells the page (`key`, `value`, `updated`) |
| `cooldowns` (shared) | `domain`, `until`, `reason`: a site that refused, paused for every instance |
| `site_visits` (shared) | `domain`, `last_at`: the pace of each site |
| `login_sites` · `session_cookies` (shared) | the sites that ask to sign in, and their login cookie |
| `exit_rep` · `proxy_usage` (shared) | what each way out got through, and its bytes |

New columns go through `MIGRATIONS` in `db.py`, so an existing `state.db` upgrades in place.

A task belongs to an identity (a browser, the one of one or several accounts), and its events belong to the task.

The `tasks.created_by` column (#109): who created the task, a short key written by `service.add_task` and put into words only where it is shown. `backoffice` (the page), `telegram`, `schedule:N` (a schedule), `watch` (a watched login went), `unit:<systemd service>` (a timer, a routine: `unit:daily-stats`, `unit:nightly-check`), `routine:<id>` (a caller that names itself), `run:<task number>` (a “Run with” run on that task: the reconciler’s service started it, it is not a timer), `session:<8 hex>` (a Claude session at a terminal), `api` (an API client that does not say who it is: the page says `backoffice`, the dashboard should say `dashboard`), `terminal`. Empty = unknown: every task made before 2026-11-22, except those a schedule had created (`schedule:N`, filled by the migration). Every place that creates a task says so; `tests/test_provenance.py` fails on a new one that does not.

**Signatures**: `tasks.seal` (what you read before signing and its fingerprint, as JSON), `tasks.signing` (see [Status lifecycle](#status-lifecycle)), `tasks.retype` (your corrected text, until the host has written it) and the `signatures` table: one row per “Approve and post”, with what was shown, its fingerprint, where it came from, when, and what came of it (`done`, `unsure`, `changed`, `gone`…). Erased with the task.

**Memory**: the `memory` table (kind: `note` or `sent`, client, identity, text, task_id, at).

**A password written in a request** (`passwords.py`): the screen and the notifications show it as dots (except the box you write it in). It is recognised only when you say it is one (“password X”, “password: X”, “login name / X”): when in doubt, your words stay as they are. A common word is dotted out at that place only. The AI may use it while the task goes; once the task has ended, the host takes it out of the request, the messages, the original sentence, the run’s log, and of the repeat as soon as one run went well; after a failure it stays one day for “Try again”. If the site asks to sign in again, you do it. The model you chose did receive the request as written, and its own tool’s memory (Claude Code, opencode…) is not touched.

**Accounts and addresses (shared)**: `mailboxes` (an identity, an address, its domain), `mail_seen` (every message read: a code is never read twice), `mail_rep` (what an alias domain got through on each site, the same shape as `exit_rep` for the exits), `accounts` (an identity, a site, the address, the phone, the password’s hash, never the password), `phones` (the numbers used and how they did), `identity_profile` (what an identity says about itself when a form asks). The password lives in `data/credentials.json` (chmod 600, gitignored). `bin/mail-code` and `browsie/mail.py` read the mailbox over IMAP: the body is never printed and never goes to a model, only the code is pulled out, by a regex per site.

## The back-office

A web page (`admin serve`, 127.0.0.1:8090, password protected). You **ask**, **follow** and **approve** tasks there, and manage your accounts. It only writes wishes: it never runs anything, the reconciler [launches](#run-with). It never lifts a pause. Live updates: the server tells it as soon as what it shows changes in the DB (`/api/stream`, server-sent events, one read every 0.5 s, only what the page draws), and it redraws only the cards and rows that changed (typing, an image, an open form stay as they are; a button under the finger or mouse is redrawn only once released, or the click was lost; the model picked in a form is kept). After an action (follow-up, launch, stop…) it reads again at once, and a read that left before the click is redone instead of wiping what the click showed. Responses are compressed (gzip: `/api/tasks` goes from ~260 KB to ~60 KB). Without that stream (cut, tab hidden), it reads everything every 4 s as before; otherwise every 15 s, for the reconciler’s age and the « age » labels. What it draws (the conversation, the task list, the accounts, the schedules, the memory, the settings, the theme) is written in `static/ui.js` and `static/ui.css`.

| What you see | Where it comes from |
|---|---|
| **Layout**: like a chat. On the left, **New task**, **Search**, **Accounts**, **Scheduled**, **Memory**, one chip per client, then the list of what you asked: **Waiting for you** on top (signed-out accounts included, never hidden by a client filter), **In progress**, then by day, the last one touched first. The search covers every task. In the middle, the conversation (`#tasks/<id>`). On the right, from 1200 px, the **live screen** of a task at work comes by itself; closed by hand, it waits for “Watch live”. A button collapses the sidebar into an icon rail, and the choice is remembered. **Settings** sits at the bottom, one page per subject with its own list on the left. On a phone (820 px and less, `onPhone()`), a bottom bar of four: **Home** (the box, then the whole list, in one page: `.ph-home`), Accounts, Scheduled, Settings (Memory is in it). The magnifier of the home opens the search (`#search`, `.ph-search`). A task takes the whole screen (`.ph-chat`, no bar): what it waits for is in buttons held at the bottom (`renderDock`), the rest in its ⋮ menu, and the reply box is one line until you write. The arrow does what the phone’s own back does (`goBack`, `history.state.depth`): the home comes back where it was scrolled. On touch screens every control is at least 44 px and every input 16 px. Inside the hub (iframe), the page hides its logo and theme button and follows the hub’s theme. | The `page.html`, `static/ui.css`, `static/ui.js` files |
| **Visual system**: calm neutral chrome (dark charcoal `#050505 / #09090b / #121215`, light `#f5f5f5 / #fcfcfc`, shared with `wake.html` and `remote.html`), local `Geist` font, zero shadows in dark mode, flat divider rows (no nested cards), and photo-first avatars or animated browser orbs persisted in SQLite (`identities.appearance`). | CSS variables in `static/ui.css`; fonts bundled in `static/vendor/fonts/` (served as `font/woff2`, nothing loaded from outside) |
| **Accounts** (`#accounts`): one line per account, with its @, its site and its state (Signed in, Signed out, Not signed in, Not checked, Signing out), grouped by client. An account = a browser, a site, an @ (table `logins`). **Two accounts of one site never mix**: the second goes in another browser, which Browsie opens by itself (`logins.space_for`) and never names. The **client** is a label (`identities.client`); an agent made before accounts keeps its name as its label. The @ comes from you or from the page (`who.py`); a page never changes what you said. **Which account for a request**: the code reads it in your words (`logins.choose`: @, client, site); an @ you write to or talk about is never the account to use; when several are left, the request waits on **“Which account?”**, one button per account, on Telegram too. **Wrong account**: when the page says another @, the read reports it, and a click or typing by the AI (`cli.right_account`) and “Approve and post” are refused. “Remove” signs the browser out of the site (`identities.forget`, done by the reconciler), or deletes the browser when Browsie had opened it for that account only and nothing is planned on it. “Sort” orders the list by site, by name, or with the accounts to sign in first (kept in this browser). Each line shows the logo of its site (`static/logos.svg`, else its first letter). An account picked in the menu is written at the start of the request (“As @… on x.com:”). The accounts of one site follow each other, whichever browser holds them; the “+” of the request (“Use an account”) and an “@” typed in the box list them the same way, and Telegram never shows “Browsie” twice (`logins.told_apart`). The tune button of a line (on a phone, the line itself) opens the account: its name, its client, “Sign in again”, “See its browser”, “Tell me if it gets signed out”, “Remove”. What belongs to the browser (Undercover, skills, look, export, deletion) is in Settings, Browsers. An old browser name still leads to the right one after a rename (`meta.renamed`, `service.now_called`). | `GET\|POST /api/accounts`, `PUT\|DELETE /api/accounts/{name}/{site}`, `PUT /api/profiles/{name}/client`; `/api/identities` and `last_shot` from `/api/tasks`; `GET /api/skills`, `PUT /api/profiles/{name}/skills` (only writes `identities.skills`); `PUT /api/profiles/{name}/tags` (`{tags}`, only writes `identities.tags`); `PUT /api/profiles/{name}/appearance` (`{color,mode,mark,text}`, writes `identities.appearance`); `PUT /api/profiles/{name}/avatar` (`{data}` as a data URL, `null` removes it; only writes `identities.avatar` and `avatar_at`, in the profile’s row: a rename carries it, a delete drops it) and `GET /api/profiles/{name}/avatar?v=<avatar_at>` |
| **Memory** (`#memory`, `memory.py`): your notes, for every task or for one client, and what each account already sent, added by the code after a last click that went through. Each new task is given the notes for everyone, those of its client and the last 12 things its browser sent. Only you write a note: neither a page nor the AI does. Everything can be changed and erased, line by line or all at once (“Erase everything”). On a phone, it opens from Settings. | `GET` / `POST` / `DELETE /api/memory`, `PUT` / `DELETE /api/memory/{id}` |
| **When**: “+” then “Pick a time” in a request (Now, Once, Daily, Weekly, Monthly, with the day and the time) and “Change time” on a scheduled task. With no account picked, the choice travels with the request as it is: no model can lose it. | `POST /api/schedules`, `PATCH /api/schedules/{id}` |
| **This computer** and **Browsers** (two pages of Settings): the background service (active or silent), the open browsers, the shared public IP (hidden until you ask), the `admin doctor` checks; and the **browsers**, one line each under the names of their accounts: “Settings” opens what belongs to a browser and not to an account (Undercover, skills, look, export, deletion). In the side list, a dot on Settings says that something needs a look | The `meta` table, written by the reconciler |
| **Task timeline**: for each jev step, the goal, the actions, the verdict, the model calls, the **duration** and a **screenshot of the page** at the end of the step; for each model-free read, the pages read, the duration and a screenshot; for the autopilot, each decision (action, reason, model, time, refusals) and the run’s start and end (outcome, cost) | JSON `jev` and `read` events (`admin jev`, `admin read`) and `data/shots/<task>/` (`browser-attach --shot`) |
| **Tasks and triage**: the home shows what waits for you, under the box. A card is the task’s short title (the first sentence of the instruction), one sentence saying what to do, the capture of the page and a single button (“Take over”, “See the result”, “Retry”, “Resume”, “Run now” or “Watch live”); a card ready to leave shows the exact text with “Approve and post”, “Edit”, “Take over” and “Refuse”; “Done”, “Skip” and “Stop” are on the task’s page. On a phone the home has no cards: each line of the list says under its title what the task waits for, and “Read and approve N together” comes when several texts of one browser are ready to leave, and opens them on a screen of their own (`#approve`, `renderReviewAll`). There a task ready to leave opens at the first line of what will be sent, and its button reads “Read it to the end” until the end has been on the screen, unfolded; only then does it say “Approve” (a second tap in the same move sends nothing). A text replaced while it is open is shown again from its first line, on a computer too, and has to be read again. Everything else is in the list on the left (“Show older ones” goes further back). A click opens the **task page** (`#tasks/<id>`): top to bottom, the whole instruction, “Previous results” for earlier rounds, then every follow-up and its reply. The state is written once, at the top. A task that waits ends on one sentence and its buttons (Take over, Done, Skip); a finished one, on a **receipt**: the answer, in the language of the request (its first sentence answers, then four points at most; a long detail under a heading is folded under “More details”, and behind “Full result” on Telegram; a Thorough task shows it all), what is missing, the sources with their logo, the files (those the browser downloaded included), a thumbnail of the page at the end, then one line: time, cost and the folded steps. The typed data (`--data`) adds only what the text does not say, and the lists; it stays whole in `GET /api/tasks/{id}/output`. One follow-up composer stays at the bottom. | `/api/tasks` (server-side filters `identity`, `status`, `quiet`, `q`, `before_id`, `client`, `recent`), `GET /api/tasks/{id}`, `GET /api/tasks/{id}/events`, and `GET /api/tasks/{id}/output`, on each change (`/api/stream`) |
| **Where a task came from**: kept for each task (the app, Telegram, a schedule, a timer or service, a routine, a launched run, a Claude session, an API client, a login watch, a terminal) and read in the terminal: `admin task list --by unit` and `admin task sources --days 7` (tasks, done and failed per source) | `tasks.created_by`; `provenance.py` for the keys |
| **First screen** (`#new`, the home): one box, “What should Browsie do?”, with examples to tap, then, once you have used it, four sentence starters (“Post something”, “Every morning”...) while the box is empty. In the box: your words, a “+” (files, account, time, phone alert, and “More” once an account is picked), the name of the AI and send; what you pick becomes a chip you can remove, and nothing else shows. A file can also be dropped on the page, and a picture pasted; it is sent as soon as it is added, then shows under your message. Browsie’s eyes follow what you type. **Browsie** is there from the install: nothing to create. No AI chosen yet: the page offers the ones found on the computer, keeps the request and sends it after the choice. Signing in to a site is a step of the same conversation. “Watch the demo” runs a scripted sample on a demo shop, with no AI and no account. A declared site nobody signed in to yet is “Not signed in”, never “logged out”. | `POST /api/asks` (`go`, `files`), `POST /api/uploads` (`given.py`), `service.ensure_default`, `POST /api/sample` (`sample.py`, engine `sample`), `GET /api/harnesses` (`installed`, published again as soon as an AI appears), `PUT /api/config` (`use.run`), `identities.signed` |
| **Settings** (`#settings`, then `#settings/<page>`): a list on the left and one page per subject (`SET_TABS` in `ui.js`): General, Plan and usage, Notifications, Connections, Browsers, This computer, Advanced. Three more pages are not in the list (`SET_UNDER`): AI, Clicks and Undercover open from Plan and usage, and go back to it. On a phone, the list first, each line with how it stands now, then the page. The search at the top looks in every setting, and in a few words that say what each page holds. Each key of the catalog is on one page and only one (`setTabOf`, kept by a test): a new group goes to Advanced unless `SET_OF_GROUP` says otherwise. **Plan and usage**: two ways, the AI included or your own setup, side by side, with the price before anything is clicked (`plus.OFFER`; once there is a code, what the server says), the one in use and what is left; then what Browsie works with in three (`renderParts`: “Thinks with”, “Clicks with”, “Goes undercover”), each with its state and one click to change it; then what each AI did over 31 days (`GET /api/usage`). What few people need is folded on those pages: the list of AIs, the provider’s login once it is set. **Undercover** without a proxy: two steps, the person’s own account at our partner (`GROUP_CTA` in `settings.py`: the affiliate link, said before the button as the partner’s terms ask, and the published prices), then its login and the country (`renderProxyForm`; a whole line pasted is split by `proxyLine`; the country goes in `PROXY_PARAMS`). Saved, the login is tried by the host (`egress.check_provider`, asked by the file `data/proxy.check`, also `POST /api/undercover/check`): `undercover.provider` in `/api/health` says connected, or what is wrong: the try is a CONNECT with the login, the country and a port the browsers use, and only a 2xx is a yes. A line pasted for another provider is not taken, and says so. A refusal is asked again every 10 min. The AI included (except on a local-only instance, or with an empty `BROWSIE_PLUS_URL`): a free try, subscribe (at once too: the code comes first, the payment page once this computer has it), top up, the page to change the card or cancel, the same code on another computer (`GET`/`PUT /api/plus`, a wish the host carries out in `plus.py`; the payment page is opened at the click, its address set when the host has it; `POST /api/plus/code` gives the code once, from a private file the host leaves). Each setting has its state (set or not, where it comes from, being saved), a field and “Clear”; a “Save” / “Discard” bar counts the changes, and keeps them from one page to the next. After an update, a page left open starts again on the new version by itself once nothing is being written in it (`page` in `/api/health`, `followVersion`). A secret is never read back: its last 4 characters at most, a masked field without `type=password` (a password manager would paste the back-office’s own there). Not `BACKOFFICE_PASSWORD` (a typo would lock out the page that fixes it), nor what `instance.env` defines, nor anything of Claude; a local-only instance shows no OpenRouter key. On a new machine: `install.sh`, then paste the keys here | `settings.py`. The back-office writes a wish, `data/settings.wish.json` (chmod 600, merged with a wish not applied yet); the reconciler writes it into the instance’s `.env` (atomic, comments and order kept, chmod 600), deletes the wish, publishes `meta.settings` (set or not, from where, a hint) and `meta.settings_applied`, recreates the back-office when `PUBLIC_BASE`, `DECISION_LOCAL_URL` or `PROXY_HOST` change (compose hands them to it), sends “Telegram is set up” when a Telegram setting changes, then restarts (systemd) so the bot and the rest read the `.env` again. Browsers already started on the proxy keep the old password until they restart |
| **The AI that does it** (“Run with” in the code and the API): its name next to the send button, remembered, in a request and in a reply; “Run now” or “Retry” on a task that is not running; “My Claude” for a run with your own skills and full access to this computer | `POST /api/tasks` (`launch` = engine key, `quiet`), `POST /api/tasks/{id}/launch` (`{engine}`) and `GET /api/engines` write `tasks.launch`, `launch_engine`, `quiet` |
| **Model that picks the clicks**: + then More, once an account is picked: “Default (…)” (what the configuration says, by name), “Jev”, or an OpenRouter model | `POST /api/tasks` (`decision`) and `POST /api/tasks/{id}/launch` (`{engine, decision}`) write `tasks.decision_engine` (empty = the configured default); `GET /api/decisions` gives the choices and the default’s name, published by the reconciler (`meta.decision_default`); `GET/PUT /api/config` reads and edits `[use]` (including `click` and `run`) and `[engines.*]` through `data/config.wish.json` patched into `config.toml` while preserving comments; `admin jev` and `admin run` read it at each step (`decision.env` → `bin/browser-attach`) |
| **No account** in “Use an account”: a task tied to no account (a blank browser). **Undercover** (Never, If blocked, Auto, Always), in + then More: when its pages go through the proxy; not chosen, the browser’s then the Settings’ choice | `POST /api/tasks` (`identity: ephemere`, `egress`); the hidden identity `ephemere` (`service.EPHEMERAL`, never started, left out of `/api/profiles`); `PUT /api/profiles/{name}/undercover` for a profile |
| **Cost**: model calls per task | Sum of the steps’ `calls` |
| **Paused sites** (Settings, Plan and usage, Undercover): site, reason, time left | The `cooldowns` table |
| **State of an account**: the ones **you add** and the ones you signed in to during a task; “Signed in” when the session is seen, or when you said so (“I’m signed in”) on a site no known cookie gives away, until one of its pages asks to log in again; “Signed out” when a known site lost its session cookie | `identities.accounts` (you) checked against `identities.sites` (reconciler): each known site’s login cookie (`LOGIN_COOKIES` in service.py), else a cookie learned at a hand-off (`session_cookies`, shared DB), else a generic name (`__Secure-Login`, `remember-me`, `refresh-token`, `auth_token`…); a declared site with none of the three, or learned after a sleeping profile’s last read (`sites_at`), is shown as unchecked. An account’s bell (`identities.watch`): when the session is gone two reads in a row (~2 min), the reconciler creates a task “Log back in to SITE” on the profile’s browser, a tab open on the site, in “login”: its Telegram message leads to the phone take-over page; it ends by itself when the session is back; if the cookie was there from the start, it waits for your “Done” |
| **The Telegram bot** (`/menu`, `/task`, `/tasks`, `/clear`): what needs a quick answer, the app has the rest. One living message: who needs you, who is at work, what got done today. A notification you tap becomes that screen, in place. A task’s card: “Read and approve” (the whole text, then “Approve and post”), “Take over”, “Done”, “Skip”, “Looks good”, “Watch”, “Start”, “Reply”, “Stop”, “Full result”, with a question before what stops, skips or ends. Any other text is a new task; a text sent as a reply to a task’s message goes to that task. What you signed comes back with confetti once the site took it | `telegram.py`, a reconciler thread: one reader per bot on the machine (a lock in `~/.local/share/browsie`), `getUpdates` long polling. The screen follows the DB every 3 s, never a text to approve, a question or a confirmation. It writes only wishes through `service.py`, `signing.py` and `human.py`, like the back-office; only `TELEGRAM_CHAT_ID` counts. Shared tables `telegram_chats` (the living message, its screen, pending question, draft), `telegram_msgs` (the notifications, their task, what `/clear` deletes), `telegram_updates` (another instance’s button is passed on to it) and `notified` (the same message for the same task goes once a minute). A silent PC is said; a tap or text older than 10 min runs nothing; a refused text comes back to copy, the question stays open. `tests/test_parity.py` gives, for each action of the page, its button or the reason it has none |
| **(N) in the tab title** and a **browser notification** when a task waits for you (login, captcha, 2FA, ready to send, blocked) | Computed in the page; notifications ask your permission once |
| The **theme** button: auto (follows the system), light, dark | Remembered in the browser (`localStorage`) |
| **Open docs** (Settings, General): [the documentation](index.html), also at `/docs/` | docs/ mounted read-only in the container |
Screenshots can show pages where you are logged in. They stay in `data/shots/` (gitignored), behind the back-office password. Delete when needed: `rm -r data/shots/<task>`.

## Guard rails

#### Policy: Claude only where you decided

Claude Code is started by you, with your login: in a terminal, or by your choice in “Run with” with Sonnet or Haiku (explicit exception of 2026-10-09, which puts your Claude account at risk). Local Qwen uses no Anthropic account. The back-office only writes the wish; the host starts `admin claude N`, one task at a time. Nothing here reads Claude credentials. Subagents that this session starts itself (one task each) are part of that session. The autopilot’s brain is not Claude: the user’s OpenRouter key. See `docs/policy.md`.

#### Unattended Claude: Tools and time limited

A run launched from the back-office only has `Bash(bin/admin:*)`, no file reads (`--permission-mode dontAsk`): every `admin` guard rail applies. Notifications skip “no notification” tasks. At most `CLAUDE_MAX_PARALLEL` (3) at once, never two tasks on one site, one at a time on the local model, stopped at `CLAUDE_MAX_MINUTES` (60). Irreversible = still you (`a_valider`).

#### Autopilot: Code decides, the model proposes

`admin run`: only the task’s sites and links seen, nothing irreversible (`a_valider`), read-only by default, the result only proposed (`a_verifier`), budgets. A step that leaves the sites or clicked “Publish” stops the run.

#### Human: Irreversible = you

Publish, Send, Buy, Delete stop at `a_valider`: you sign what you read, or you click. Reddit / Hacker News style places: draft only, never post alone.

#### Site: Cooldown after refusal

A blocked site is untouched for 2 h; no retry, no workaround.

#### Concurrency: One driver per worker

A file lock per worker; a task never runs two `admin jev` / `admin read` at once. Tasks in parallel never target the same site.

#### Pace: Read like a person

Every page load by an agent waits 6–11 s after the site’s previous load ended (never under 3 s), whatever the call, worker or task (`site_visits`): the autopilot cannot chain pages faster than a person. Never a hand-written CDP script on a worker: it would bypass cooldowns, detection, the lock and the timeline.

#### The hand: Gestures, not a script

Opt-in (`STEALTH=1`, off by default): a site that scores behaviour reads the gestures, not the browser’s version. `bin/humanize.py` gives every worker a hand: the cursor walks to a control before it is pressed (3 to 9 `mouseMoved`, 0.06 to 0.5 s), a text of up to 300 characters is typed key by key at 11 to 28 characters a second (past that a person pastes, so `insertText` stays), `--scroll` moves the window with the wheel (`scrollBy` stays the fallback, inner scrollers stay scripted), and on the networks that score behaviour (x.com, twitter.com, instagram.com, facebook.com, tiktok.com, reddit.com, linkedin.com) two actions on one site through one exit IP never come closer than 1.2 to 3 s, every press, every typed text, every scroll, every list option (`jev`, `admin click`, `admin type`, `admin select`, `admin upload`, `--scroll`), booked in the same `shared.db` as the page pace; past 60 actions of one identity on that site in a day (`ACTION_DAILY_MAX`) every action waits 12 to 25 s. Each identity also declares a core count and a screen fixed by its name, on every tab a task opens (`set_cores`, `NEKO_DESKTOP_SCREEN`): 4, 6, 8 or 12 cores; 1920x1080, 1600x900, 1440x900 or 1366x768. Fourteen profiles no longer report one machine. `STEALTH=1` turns it on, `HUMAN_INPUT=0` forces the hand off; `admin doctor` says its state and counts the day’s actions. Measured 2026-12-01 in Chrome 158: the press that follows the path is `isTrusted: true` and the page counts the moves; a 63-character post is typed in 3.7 s.

#### Truth: Verified, not “done”

`termine` only after re-opening the result and comparing with the request.

#### Network: Loopback only

Ports bind to 127.0.0.1. You expose them with `tailscale serve` yourself; scripts never do.

#### IP: One IP for every identity

Every worker goes out through this machine’s IP: a site’s ban hits every identity, in every instance (pauses and pacing are shared, `shared.db`). No probing with the global `jev` on a site that matters; one try, from a worker. Seen: leroymerlin.fr banned the IP (DataDome) after a few tries. Exception: a profile added with `--proxy residential` (pages without a login) leaves through a residential proxy, each task copy on its own sticky exit IP (port `10000 + CDP port % 10000`), paced on its own key (`site|px:port`); a refusal still pauses the site for everyone. Its browser checks its exit IP before any page and stops if it is this machine’s.

#### Exit: What each site learned about each IP

">The rule (a declared account, an action goal, a site learned to want a login) is a prior. Since 2026-12-01 every page a worker reads writes, per domain and per exit IP, how many pages got through and how many were refused (`exit_rep` in `shared.db`): the machine’s IP refused and the residential proxy got through → the site goes on the proxy; the residential refused and the machine’s IP got through → it is read at home (LinkedIn and reddit dislike residential IPs); both refused 10 times out of their last 10 pages → the read ends on `refused_site` and a browser you control does it. A watched site (the “The hand” card) is never moved to the other exit by this rule: its hand is what gets it in. Residential ports are leased per identity (2 h): the same worker reading the same site again finds the same ports, therefore the same IPs (measured: two `admin read` calls on one worker took different IPs, each drew its own lot). A watched site never swaps its IP by itself (`--rotations` = 0): a person does not change exit every 5 seconds. The relay refuses Chrome’s own traffic (`gvt1.com`, `gstatic.com`, `update.googleapis.com`, the sign-in pings): measured 2026-12-01, 1.04 MB from one gvt1 host and 433 kB from `www.gstatic.com` for three pages read, 45 % of what the proxy billed that day. The reconciler reads each relay’s counter every 10 minutes (`proxy_usage`, `proxy_usage_day`). `admin proxy usage [DAYS]` shows the month in GB against `PROXY_BUDGET_GB`; `admin proxy sites` says, per domain, which exit got how many pages through.

#### Terminal: Isolated, filtered way out

`admin exec` runs in a container with no network: its only way out is the browser relay’s socket (the proxy, or public addresses only; the task’s sites only when the user gave it some), which refuses it `/rotate` and `/slot`. A hook checks every Bash command of a “Run with” run: nothing the machine would run around `bin/admin` (`$(…)`, `|`, `;`, `>` outside single quotes). `admin click` and `admin read --click` refuse the final button (one word list: a label such as « Acheter » or « Ajouter au panier », or a button whose text, id or data-testid says it); in a launched run `admin jev` stops before it too (`status: held`). Unless the task finishes without asking.

#### Browsie's own pages: Closed to its browsers

`own_pages.py`: in a task's browser, the app would let an AI approve its own click or read every task. The commands of a launched run or of a
connected AI refuse the app's address and the take-over port, as an address to open and as the page in use. Chrome refuses them too (`URLBlocklist`
in `data/worker-policy.json`, mounted in every worker): a link, a redirect or a frame does not get around it. A worker made before this file exists
gets it when it is made again.

#### Enter: Judged like the button it presses

`admin type --enter` in a launched run: refused in a message box, and in a form whose first submit button is a final one. Searches stay free.

#### Secrets: Gitignored

`.env` at the repo root, chmod 600. Never printed or stored in the DB.

#### Fingerprint: Stable identity

Real Chrome, the current stable at each `admin build` (`admin doctor` warns past 2 versions behind), timezone of the IP it leaves through (this machine’s line: looked up once; the proxy: the main zone of the picked country, Europe/Paris when none is) and language, both fixed (dates and numbers too), no virtual touchscreen; WebGL on the machine’s AMD GPU through Vulkan (a site reads “ANGLE (AMD, Vulkan 1.4.305 (AMD Radeon Graphics (RADV PHOENIX) …)” and no longer llvmpipe), SwiftShader without a GPU (#52). A profile keeps its own IP; sites that refuse the workers: `docs/policy.md`.

#### Take-over: Phone and translation given back

`browsie/phone.py`, `translate.py`: while a phone holds the tab it gets the screen (a desktop page laid out at the width it needs, framed on its form, “Whole page” to see it all), the Android User-Agent, the Client Hints and touch on a page built for a phone, and the text translated into the user’s language; all of it lives on the take-over page’s connection and goes with it (done, “Skip”, 2 min alone, restart). The original text is put back before the agent takes the tab again: its reads never see the translation. Never on a draft to validate, never on a local-only instance, never in a typed field or a list option; never `Runtime.enable` (an isolated world made by `Page.createIsolatedWorld`). WebGL and the PC’s memory are not falsified. A page with a frame of another site (Turnstile) is laid out at density 1 and only its picture is enlarged: Chrome sizes such a frame in real pixels, so at density 2 the box was cut to half its size. While Cloudflare checks the browser (`challenges.cloudflare.com`), the tab keeps its own identity, no Android User-Agent and no touch, to the end of the take-over: the pass is tied to the browser that got it, and the agent goes on with that one. A touch on a native control (a select’s list, date, time, colour, file) is never sent to the tab: the invisible widget Chrome draws outside the page does not open, a sheet opens on the phone; a row of the sheet takes only a touch that began on it, 400 ms after it opened. On a PC, the same page at the window’s size (desktop browser, mouse, wheel, keyboard), given back at the end too. What is typed (the phone’s keyboard through a relay field, or the PC’s keys) goes to the tab only.  **Known limits.** No typing without a text model (`TEXT_MODEL_API_KEY`): read/click goals work, posting text stops at `a_valider` for you to paste. `needs` is a hint, not a proof. A captcha or a password is never passed by the agent, by design.

## Commands

```bash
# profiles
bin/admin profile add|list|start|stop|rm <name>
bin/admin profile rename <name> --to <new>      # profile stopped
bin/admin profile export <name> --file X.tar.gz      # profile stopped
bin/admin profile import <name> --file X.tar.gz

# tasks (add from the terminal or the back-office; run from the terminal, or launch with a model from the back-office)
bin/admin task add <profile> "<goal>" [--shared] [--sites a.fr b.com] [--quiet]   # prints the id; --quiet = never notify the phone
bin/admin task add … [--depth rapide|normal|fond]     # how far a launched run goes (10 / 20 / 60 min); default normal
bin/admin task depth N rapide|normal|fond            # change it before the next run
bin/admin task add … [--by routine:stats]           # who creates it (default: BROWSIE_CREATED_BY, else a launched run, else the systemd service it runs in, else the Claude session, else terminal)
bin/admin task list [--by unit|routine|run|session|schedule|backoffice|telegram|api|terminal|unknown]
bin/admin task sources [--days 7]                     # tasks, done and failed per source
bin/admin task show N | log N "…"
bin/admin task result N "<Markdown, @file.md or ->" [--data '{"kind":"list",…}'] [--attach PATH…]   # outputs.py
bin/admin task set N <status> [--detail "…"]   # termine needs a result first; a_valider needs the kept page (and the typed text in it)
bin/admin task sync N                                # cookies copy → profile (while the copy exists)
bin/admin mcp [serve|config|install|uninstall] [--quiet]   # Browsie as a tool of the person's own AI, over stdio (config: what to paste in each app)
bin/admin guide [topic]                              # the skill's side sheets: site recipes (tiktok, posts, leboncoin), rare commands; no topic: the list
bin/admin skill install                              # the skill for every harness (~/.claude/skills, ~/.agents/skills) + a browsie command for any folder
bin/admin page N [--field LABEL]                     # read the kept page back, no model: URL, composer text, dialog, typed text still there?
bin/admin page N --fields                            # every visible field and native <select> list, numbered (#K for type and select), then attached files and ticked boxes
bin/admin page N --text [--links REGEX] [--scroll K]   # the kept page's whole text and links as it stands, no reload: filters set by admin click stay (#37); same format as admin read
bin/admin page N --look [--shot]                     # text, fields, buttons (final ones marked) and links of the kept page in one answer, with a picture on request
bin/admin select N "<field>" "<option label>" [--nth K]   # choose an option of a native list on the kept page, no model, read back; --nth for two "Month" lists
bin/admin drag N "<item>" "<target|#K>" [--after] [--dry-run]   # drag and drop in a list of the kept page, no model, order read back; --dry-run puts the item back
bin/admin jev N "<url>" "<goal>" [--budget 90] [--links REGEX]   # one jev step, prints JSON
bin/admin read N <url>... [--links REGEX] [--scroll K] [--no-rotate|--rotations N]   # read pages, no model: one JSON line per page; a refused page is loaded again on new IPs (proxy) unless capped; the text of folded sections follows the page's (nothing clicked); crossed-out text (`<s>`, `<del>`, line-through) reads `(was …)`
bin/admin run N [--sites …] [--mode read|act] [--hint "…"]   # the autopilot: a_verifier (0) / human (3) / hands back (2)
bin/admin ask "<une phrase>" [--profile P] [--launch E] [--quiet] [--create]   # a task in one sentence: prints what was understood; - reads stdin
bin/admin claude N                                   # claude -p on one task (what “Run with” starts, with the engine chosen: sonnet|haiku|local; capped by CLAUDE_MAX_MINUTES)
bin/admin brain check|exam                           # the autopilot's model: reachable? still good? (network, cents)

# operations
bin/admin daemon install|status                      # the reconciler (systemd user unit)
bin/admin start                                      # everything a new machine needs, then the app opened signed in; run again: only what is missing
bin/admin serve                                      # back-office on 127.0.0.1:8090
bin/admin cooldown list|clear [site]
bin/admin account new <identity> <site> [--email alias] [--phone N] [--task "goal"] [--quiet]   # invents an alias, a password, checks the guard rails
bin/admin account list [--identity NAME]          # every account the harness recorded
bin/admin account otp <site> <identity> [--minutes 10] [--regex R] [--sms] [--task N]   # read the code the site mailed (never the mail)
bin/admin account verify <site> <identity> [--shot PATH]
bin/admin mail code|domains|seen [--to alias] [--minutes 10] [--sms]   # the mailbox by hand, without a model
bin/mail-code --to studio-4821@example.com --site x.com --minutes 10      # the same, from bin/
bin/admin doctor                                     # audit: secrets, services, workers, ports, network, disk, leaks
bin/admin reconcile                                  # converge now, and clean up what gone workers left
bin/admin build                                      # rebuild the worker image (then recreate the worker)
```

## Repository map

| Path | What |
|---|---|
| `bin/admin` | CLI entry point (`uv run` over `browsie/`) |
| `bin/browser-attach` | Runs one jev goal on a running worker over CDP, or reads pages without a model (`--read`); DOM probe; JSON out |
| `browsie/browsie/cli.py` | Commands, `cmd_jev` guard rails, notifications |
| `…/media.py` | Clicks, typing, images and files on the kept page; `--near` refuses a control when the neighbouring text does not isolate one row; several same-label controls without `--near` or `--nth` are refused with their number (#15) |
| `…/db.py` | SQLite schema, statuses, migrations |
| `…/mail.py`, `bin/mail-code` | Reading the mailbox over IMAP (stdlib): a site’s code pulled by a regex, never the body, never a model; the phone’s SMS arrive through the `sms-relais` and are read by their `SMS from` subject; `mail_seen` (a code read once), `mail_rep` (alias domains a site flagged) |
| `…/accounts.py` | Creating accounts: the invented address, the generated password (in `data/credentials.json`, the DB keeps only the hash), the guard rails (one account per identity per site, daily caps, a flagged domain), and reading the code (`admin account otp`) |
| `…/service.py` | Profile / task-worker operations, cooldowns, cookie write-back |
| `…/reconciler.py` | desired → observed loop, exports, self-heal |
| `…/orphans.py` | What must not stay on: copies of ended or abandoned tasks, waiting alerts |
| `…/runtime.py` | Driver abstraction (compose / podman / docker); each worker’s timezone (`worker_tz`, `refresh_exit_tz`) |
| `…/autopilot.py` | The `admin run` loop and all its checks (sites, links, irreversible, budgets, evidence) |
| `…/launcher.py` | “Run with”: `ENGINES` (Claude Code: sonnet, haiku; opencode: deepseek, luna, any catalog `openrouter/…` / `opencode/…`; pi: local), `tick()` (reconciler: claims asked tasks, caps, one site at a time) and `run()` (`admin claude N`: the harness, events, time cap) |
| `…/brain.py`, `brain_exam.py` | The fast brain (OpenRouter, models, prompt) and its scored exam |
| `browsie/tests/` | Offline tests (`uv run --project browsie pytest`): checks, loop, CLI, pacing, tabs, DB, `test_launcher.py` |
| `…/cdp.py` | Minimal stdlib CDP client (cookie copy between two browsers) |
| `…/signing.py` | “Approve and post”: the preview and its fingerprint, your approval, the host’s single press in its own process, the proof that it went through |
| `…/given.py` | The files handed to a task: received, kept, given to the run |
| `…/logins.py`, `who.py` | The accounts: which one a request means, whose page this is |
| `…/orchestrator.py` | A request in plain words, read into a checked plan |
| `…/final_words.py` | Which click is a last click, by what it does |
| `…/egress.py`, `lanes.py` | Which way a page leaves, and many pages at once |
| `…/telegram.py` | The Telegram bot |
| `…/memory.py` | the memory: your notes, what was already sent, and the lines given to each new task |
| `…/remote.py`, `remote.html` | The “Take over” take-over page: the same capture on a phone (touches, the phone’s keyboard through a relay field) and a PC (mouse, wheel, keys), a thin bar, the instruction always in sight, one main button, “Can’t do it” beside it, the rest under ⋯ (“Task details”, “Full browser”, “Skip this step”), Neko as a fallback; in the back-office on a computer it opens in a panel on the right (70% of the window, or all of it) that closes at the end; on a phone it is full screen with an arrow back; one link per task waiting for a human; if the browser is off, it starts it and opens the step’s address again (a lost draft: “Prepare it again” or “Open the site”); a click on the picture of a page that has been replaced is not sent (“look, then tap again”); it gives the agent its tab back at the end |
| `…/watch.py`, `watch.html` | “Watch live”, look only (pressing the picture while the task waits for you opens the real page): the page the agent is on (never an empty tab), and a ball where its real gestures land (click, typing, a list, a file, reading, thinking, waiting for you). Several pages at once: 9 pictures at most, in places that never move, each with its ball; the other pages are a row of small balls. Out through the proxy: the ball turns black, “Undercover”. The gestures come from `bin/livefeed.py`, in `data/live/<task>.jsonl`: the site and the position, never the text typed nor the full address; deleted an hour after the last gesture |
| `…/phone.py` | The phone’s screen during the take-over, and its browser (Android User-Agent and Client Hints of the worker’s own Chrome version, touch) when the page is built for a phone; a desktop page keeps the desktop browser, laid out at the width it needs and shown whole; never loaded again; all given back at the end |
| `…/translate.py`, `translate.js` | The translation, into the user’s language, of the tab a human holds (OpenRouter, label cache, isolated-world script); the original text is back before the agent reads |
| `…/controls.py`, `controls.js` | Chrome’s native controls (a `<select>`’s list, date, time, colour, suggestions, file): the tab’s script that finds them and applies the choice, the map of the fields on screen (where the phone’s keyboard must type, and what kind of field), the form to frame on a phone, and the translation of the sheet’s labels |
| `…/app.py`, `page.html` | Back-office API and UI (English labels) |
| `…/static/ui.js`, `ui.css` | What both interfaces draw the same way: API, labels, profile card, task list, timeline, health, notifications, theme |
| `…/doctor.py` | `admin doctor` checks |
| `…/worker_chrome.py` | The worker image’s Chrome against Google’s stable (for `admin doctor`: caches in the shared folder, nothing is rebuilt) |
| `worker/` | Containerfile, entrypoint, `gl-flags` (the WebGL mode: Vulkan on an AMD GPU, else SwiftShader), Chromium supervisor conf, CDP forward, managed policies |
| `…/own_pages.py` | The app's own addresses, closed to the browsers of the tasks |
| `…/plus.py` | The AI included: its code, what is left, the payment pages, OpenCode put on a computer that has none |
| `…/mcp_server.py`, `mcp_clients.py`, `connected.py` | Browsie as a tool of the person's own AI: the tools; what to paste in each app and the folders it may take files from; who drives a task and the words left for it |
| `.claude/skills/browsie/` | The skill that teaches any agent (Claude Code, Codex, Gemini CLI, Antigravity, opencode, pi) the loop and its rules; `.agents/skills` links to it, `admin skill install` makes it global |
| `docs/` | `index.html` (the documentation, for users and developers), this file, and one file per subject: `engines.md` (models), `deploy.md`, `policy.md`, `proxy.md`, `operations.md` (full reference) |

## What to update when the code changes

The documentation is part of the change: same commit. `index.html` is the short version, for people who use Browsie and for developers; its English
sits in the HTML and its French in the `data-fr` attribute of the same element, edit both. This file is the long version, in English only.

| If you change... | In `index.html` | In this file |
|---|---|---|
| a label on the screen | every page that quotes it (`tests/test_docs_english_labels.py` checks the main ones) | The back-office |
| how to install, or what the first start does | Install, Start from the terminal | none (`deploy.md`) |
| the request box: files, account, time, `given.py` | Your first task, Files, repeats and memory | The back-office, Run with, and rule 4 of `policy.md` |
| accounts (`logins.py`, `who.py`) | Your accounts | The back-office |
| the last click, `signing.py`, `final_words.py`, « Finish without asking » | You keep the last click, How an approval works | Run with, Status lifecycle, Data model, and rule 2 of `policy.md` |
| alerts, Telegram, the take-over page | On your phone | The back-office, Repository map |
| what leaves the machine | What stays with you, what leaves | rule 4 of `policy.md` |
| who starts what (`reconciler.py`, `launcher.py`, `runtime.py`) | How it works | Architecture, Who writes what, Run with, The reconciler |
| a status in `db.py` | The life of a task: the picture and the table | Status lifecycle |
| a table or a column (and `MIGRATIONS`) | Data, when it is one of the main tables | Data model |
| a command or one of its options | Commands | Commands |
| a route of `app.py` | HTTP API | The back-office |
| models, `config.toml`, `[use]` | Models | The autopilot (and run `admin brain exam` again), `engines.md` |
| the proxy login, the partner (`GROUP_CTA`), `check_provider` | Sites have rules, Go undercover | The back-office (Settings), `proxy.md`, `.env.example`; also `site/public/terms.html` and `pricing.html` |
| `plus.py`, `/api/plus` | Choose its AI; What does it cost | The back-office, Repository map, `engines.md`, rule 4 of `policy.md`; price, allowance or privacy: also the README, `site/public/terms.html` and `legal.html` |
| a tool of `mcp_server.py`, `mcp_clients.py`, `connected.py` | Ask from your own AI, Use your own agent | The person's own AI (MCP), and `engines.md` |
| guard rails, pace, the exit of a page (`egress.py`, `bin/humanize.py`) | Security model | Guard rails, Profiles & task workers |
| `cmd_jev`, `admin read`, `detect_needs`, `media.py` | none | Inside one jev step, Detecting a hand-off |
| tabs, clean-up, connection cuts (`net.py`) | none | Profiles & task workers, The reconciler |
| a file that moves | Contribute | Repository map |

`index.html` stays one file with no library: pictures and fonts in `assets/`, colours only in `:root`, the same values as
`browsie/browsie/static/ui.css`. On a touch screen every button is at least 44 px, and that size is written only inside the
`@media (pointer:coarse)` block (`tests/test_docs_touch.py`).
