# browsie

An AI you drive from the terminal that pilots [jev](https://github.com/browser-use/jev-ultrafast)
in **dedicated, persistent browsers** to do online tasks for you. When a task needs a login,
a captcha or a 2FA code, it stops, notifies you, and you take over through a browser link (Neko, WebRTC: real clipboard both ways).

```
you ── terminal ──▶ Claude Code ──▶ admin jev ──▶ browser-attach ──CDP──▶ worker (Chromium + Neko)
                        │                                                  ▲
                        └──▶ state.db (SQLite) ◀──────────── back-office   └── you, via Neko, when a human is needed
                                 │  a request sent from the app, with the AI you picked: launch=demandee
                                 └──▶ reconciler (host) ──▶ admin claude N ──▶ harness (same skill, same commands)
```

- **Tasks run from the app, or from the terminal.** In the app (the back-office) you write the request in the box; the
  name next to the send button is the AI that does it, and the choice is remembered: **Claude Haiku 5.5** at low effort is
  enough for most tasks (`docs/engines.md`), Claude Sonnet, an OpenRouter or Opencode model, a local model or your own
  program are there too. « Run now » starts a task that waits. This choice is called « Run with » in the code and the API. The back-office only records the wish; the reconciler on
  the PC starts `admin claude N`, which runs that task with the `browsie` skill (one harness per
  model family: **Claude Code** for Anthropic, **opencode** for OpenRouter/Opencode, **pi** for local; every run only drives
  `bin/admin`; at most `CLAUDE_MAX_PARALLEL` runs, default 3, one at a time on the local model, never two on one site
  through this machine's IP: the sites come from `--sites` or from the domains written in the goal, and a task that names
  none runs alone on its profile (a task on the proxy holds none); each capped at `CLAUDE_MAX_MINUTES`, default 60).
  Sonnet and Haiku use your Claude login, never read it: see `docs/policy.md`, rule 2, for that decision and its risk.
  OpenRouter models run on opencode (`OPENROUTER_API_KEY`), Opencode's with its own login: the list offers every model of each
  API (published by the host), except on a local-only instance.
  The local engine runs on pi against llama-swap's OpenAI-compatible API (`LOCAL_MODEL_URL`,
  `LOCAL_MODEL` in `.env`), so no subscription is used. The timeline shows the run,
  its model, its duration, the model's summary and the `claude --resume` line to continue it in a terminal; log in
  `data/claude/<id>.log`; its end line carries the cost when Claude reports it. A task added from the terminal waits (`en_attente`) until you run it. « No phone alert »
  (+ menu, `admin task add --quiet`, API `quiet`): the phone never hears about that task, for tests. The back-office is
  password protected (`BACKOFFICE_PASSWORD`, user: anything). After one good sign-in, a device stays signed in for 180
  days (HttpOnly cookie `browsie_remember_<port>`, an HMAC of the password: changing it signs every device out), since
  Chrome forgets Basic credentials whenever Android closes the installed app on the phone. `BACKOFFICE_AUTH=off` in `.env`
  removes the password (no prompt, no cookie) for an instance reached only over a private network: this machine's
  instances since 01/12/2026, the tailnet being the owner's devices only; writes still need the `X-Requested-With` header.
- **« Level »** (`depth.py`, `tasks.depth`, `admin task add --depth`, `admin task depth N <level>`, API `depth`, also
  per schedule and next to « Run with »): how far a launched run goes. **quick**: does what is asked and stops
  (first result page, nothing re-measured), 10 min at most; **normal** (default): reads what matters and checks before
  `termine`, 20 min; **thorough**: every result page, each item's detail, measured values, parallel reads on the proxy
  (`launcher.DEPTH`, what task 215 needed), 60 min. `CLAUDE_MAX_MINUTES` stays the machine-wide ceiling above all three.
  In a sentence (`admin ask`) the model picks it from the words (« à fond », « toutes les pages » / « vite », « juste »).
- **« Who picks the clicks »**: the model that picks each jev click, per task (new-task form, or next to « Run »):
  « Default: … » (what `docs/engines.md` resolves to, named in the select), Jev at TypeSafe (your key, else the AI included), or any OpenRouter chat model
  (`--decision openrouter/<model>`).
  « Run with » offers one local entry, key `local`
  (« Local model · <the model llama-swap has loaded> »): whatever the user loads in Services answers, under the widest
  llama-swap selector that covers it (`qwen3.8` for Strata or the 27B), so a run never unloads it; with nothing loaded,
  `LOCAL_MODEL` (`qwen3.8`, « Settings ») loads. `launcher.local_chat_model()` is the only place that picks that name:
  launches, follow-ups, the orchestrator under pi, the autopilot's local brain on that llama-swap and pi's `local-llm`
  provider all go through it. Older keys (`local-rtx`, `local-igpu`, `qwen3.8-flash-next`...) mean `local`; one local
  session at a time. Every click provider gets the
  same history and rules (`bin/upstream_check.py`: `recent_actions`, the last 10 actions with whether each changed the page,
  and `rules_of`, the rules of the questions `choose` builds), so a model is less likely to replay a click or reopen a
  window it has just used (#71). An OpenRouter decision runs with the model's thinking off (`DECISION_REASONING=model`,
  or an effort, to restore it; `DECISION_MAX_TOKENS`, default 4000): thinking is counted in the answer's tokens and
  filled them before the JSON on 7 runs in 25.
- **One browser per set of accounts.** You see one Browsie and a list of accounts; underneath, two accounts of one site, or of
  two clients, sit in separate browsers (an *identity*, or *profile*, in the code and the commands): its own Chromium profile, its own IP/timezone,
  one visible folder `profiles/<name>/` to back up or move. Different identities run in parallel; one identity is used by one driver at a time.

## Quick start

```bash
bin/admin start                         # once: password, browser image, background service, app (opens it signed in)
bin/admin profile add acme          # or create it in the back-office (Profiles tab)
# open the link, sign in to that identity's accounts by hand (once; the profile keeps the session)
bin/admin task add acme "Post this text on X, stop before Publish" --sites x.com   # -> task id
# then, in your agent (Claude Code, Codex, opencode...; `bin/admin skill install` once to use it outside this folder): "do task 1"
# the agent starts the autopilot (bin/admin run 1), verifies its result, and takes over when it hands back
```

Requirements: `uv`, and `podman` **or** Docker with the compose plugin (`podman-compose` comes with this environment).
Secrets live in `.env` at the instance's root (gitignored, chmod 600; see `.env.example`):
optional `VNC_PASSWORD` (your own password for the browser screens, below), `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` and/or `NTFY_URL` (phone notifications: a
human step with the worker's link, a result to check, a failed task; a task that ended well says nothing). `TYPESAFE_API_KEY` is read from your environment (jev's model).
On Telegram a notification says who needs what in one line (« 🔑 Browsie needs you to log in to ebay.de »), then the words to approve, or the task
and what it says. Its buttons answer it: « Log in » / « Solve it » / « Enter the code » / « Take a look » (the take-over page) and « Skip »
(asked first: the task goes on without that site), « Read and approve » and « Take over », or « See it » (the task's card, in the chat). The same
message for the same task goes once a minute, and the terminal's `claude --resume` line never reaches the phone. Test tasks (`--quiet`) send nothing.
**The bot** (`browsie/telegram.py`) keeps what needs a quick answer; the app has the rest (2026-12-31: agents, accounts, schedules, paused
sites, models, deletions left it; `tests/test_parity.py` holds the reason of each). One living message: `/menu` says who needs you, who is at
work and what got done today; a notification you tap becomes that message, in place; an answer comes at the bottom of the chat. It follows the
DB by itself every 3 s, never a text to approve, a question or a confirmation. A task's card has « Read and approve », « Take over », « Done », « Skip »,
« Looks good », « Watch », « Start », « Reply » (hands it back to the AI with your words, or keeps them for the terminal that drives the task), « Stop », « Full result », « Open app »: what stops,
skips or ends asks first. Any other text is a new task said in plain words, « Go » starts it (with no reader set up, the bot asks which account);
a text sent as Telegram's reply to a task's message goes to that task. What you type is read, then deleted; `/task`, `/tasks`, and `/clear`
(deletes every other message, Telegram allows it for 48 h). A task you signed comes back with confetti once the site took it. A silent PC says
so; a tap or text older than 10 min, left in Telegram while nobody read the bot, runs nothing (« That tap is too old »); a refused text comes back
to copy, with the question still open; « Cancel » returns to the screen it came from.
**One more instruction on any task** (the reply box under the conversation, whatever its status; or `admin task
followup N "..."`): only `tasks.followup` is written; the launcher resumes the task's session with it (Claude Code:
`claude -p --resume`; opencode and pi start fresh with the goal), or starts a new one with the goal when that session is not on this machine. An ended task is
reopened; a running Claude gets it when its turn ends, even a turn that ends in error (retried once per instruction,
never in a loop). **A task `en_cours` with nobody on it** (Claude died, the timer cut it, a reboot) can be resumed:
« Resume » is accepted once nothing has written on the task for 120 s and no Claude is asked or running
(`db.can_resume`, the one rule for the back-office, Telegram and `admin task followup`).
**Human actions, the same from every place** (`browsie/human.py`; the back-office row, the take-over page, Telegram):
« I'm signed in » on a login (the site joins the agent's sites), « Done » on a captcha, 2FA or blocked page (a blocked site's pause is lifted), « Skip » (the task goes on
without that site, blocked pages included; on a sign-in-only task it ends the task; on a task to validate, the click is not made, nothing is sent and the IA goes on with what is left or
ends the task), the final click done by hand on a task to validate (« Done » too: the sentence above it and its question name the site's own button from `a_valider --click`, never « posted » on a form, a listing or a cart),
« Done » again on a result to check, « Hand back to the AI » (« Can't do it » on the take-over page) with a text on any waiting task (`human.send_back`: an
instruction, and the task is `en_cours` again so nothing offers to end it while the IA reworks the page; on a task a terminal drives the words are kept for it), « Lift pause » on
a paused site (back-office). Every label and question comes from `human.actions`, the one source of the three places. After « Done » or « Skip » a pilot goes back on the task: Claude is asked again with the task's engine (else the instance's default), or, when a
run is still finishing its turn, told to go on at its end (a follow-up). Two exceptions start none: « Skip » on a sign-in-only task ends the task, and
a task a terminal drives (`human.terminal_drives`: read or driven by `admin read` / `admin jev` since its last run, or with no run at all) stays with that
terminal, with a note in the timeline. A reply to a waiting step there is a `consigne` event that `admin task show N` prints whole. « Run with »
still starts an AI, and so does a later message once the task no longer waits.
**Approve** (`browsie/signing.py`; the button reads « Approve and post », after the site's own word): when `a_valider --click` names the button, `cli.set_status` reads the kept page and stores the preview
and its fingerprint (`tasks.seal`): button, address, every field, list and box, attached pictures, the words around the button without
relative times, and the account the site is logged in as when the page says it itself (X's account switcher, GitHub's tag, a button whose
label opens with « Google Account: » or « Signed in as »; two different ones, or none: nothing is claimed). Of these words the card leaves out only the
buttons that say no more than « Cancel » or « Open menu », and folds the long descriptions (one tap opens them) unless they hold a figure, an address or
words of payment or renewal; nothing is cut, and the fingerprint covers it all. « Approve and post » writes `tasks.signing = sign` and a row in `signatures`; the reconciler starts `python -m browsie.signing N`,
one at a time, which takes the browser's lock, waits the site's pace, reads the page again and presses once if the fingerprint is the same.
The click went through when the site says so (« Your post was sent »), or, on a site that says nothing, when after 12 s the text has left
the composer or the button is gone (greyed is not gone), with no refusal, new question, log-in or « Posting... »: the task ends `termine`. Else `signing = unsure`: Browsie presses nothing more by itself,
and if the task is made ready again the card says it was already pressed once. No label, two buttons of that name or no page: no such button,
« Take over » as before. « Edit » needs the text to be the one `admin type` left. « Approve all » and one-tap approval leave out
buttons that pay or erase (`signing.CAREFUL`, or an amount next to the button): the back-office asks to confirm these, Telegram warns above « Approve and post ».
« Done » on a final click or a result only writes `wish = termine`: the host ends the task the normal way (cookies kept, browser
copy released, phone told), with a result saying what you did when the task had none. A step run again on a task left in
`login`/`captcha`/`2fa`/`bloque` (you signed in through Neko without pressing « Done ») puts it back to `en_cours`
by itself.
**Stop a running task, delete an ended one** (the task's page in the app, or Telegram): only `tasks.wish = stop|delete` is written; the
reconciler (`launcher.wishes()`) kills the task's `admin claude|read|jev|run N`, ends it `annulee` (its browser copy
goes); a delete (refused while the task runs) removes its rows, screenshots, files, kept pages and Claude log. A thread of the reconciler reads the bot (`browsie/telegram.py`: one
reader per bot on the machine, long polling, only `TELEGRAM_CHAT_ID`) and, like the back-office, writes only wishes.
« Take over » (Telegram, the back-office, the notification of any task waiting for you: login, captcha, 2FA,
final click to validate, blocked site) opens the **take-over page** (`browsie/remote.py`), one link that adapts to
what opens it. **The page** (redesigned 2026-11-21, the user on task 874: « trop d'info et de texte, ça fait vieux logiciel »): a thin bar
with the site and the state in one word (« taobao.com · Login »), the tab under it, one main button (« Done », at the thumb on a
touch screen, in the bar with a mouse, the same place in every view: on the phone it used to jump to the bar in « PC version ») « Can't do it » beside it, and a ⋯ menu for the rest: « Show original » / « Translate into French » (your language, with the page's),
« Task details » (the full sentence of what to do, the page's address, the task's goal, the password and gesture help, « Can't do it », « Skip this step », the back-office link: nothing the page used to show is lost), « PC version » /
« Phone version », « Full browser », the back-office, « Skip this step ». The line under the bar says what to do
for as long as the page is open (a tap opens « Task details »; in the back-office's panel the panel's header says it); toasts say what happened (« Page translated into French · from Chinese »,
« Selected: +33 France »). On a **PC** (a window 900 px wide or more without a coarse pointer) the same page shows the same capture at the
window's size with the desktop browser (no User-Agent, no touch: `Emulation.setDeviceMetricsOverride` with `mobile: false`; a page wider
than the window is laid out at its own width and scaled down, as on a phone below):
the mouse clicks there (a double click counts 2), drags, hovers, the wheel scrolls where the pointer is, the physical keyboard types
(Ctrl+V pastes the PC's clipboard as text, Ctrl+C copies the page's selection out, Ctrl+A/Z/Y/X are Chrome's editing commands). Neko
(the worker's whole desktop) stays one menu row away, for what the capture does not cover (a file chooser, a JavaScript dialog).
On a **phone** (touch screen or narrow window): only the task's tab, given the phone's screen, and the phone's **browser** when the
page in the tab is built for a phone (`browsie/phone.py`, issue #80): an Android Chrome of the worker's own major version,
User-Agent (`Linux; Android 10; K`, the reduced form a real Android Chrome sends), the matching Client Hints (`Sec-CH-UA-Mobile: ?1`,
platform Android, model Pixel 8 Pro, form factor Mobile, the browser's own brand list), `navigator.platform`, touch emulation
(`maxTouchPoints` 5, pointer coarse), 8 cores, and a portrait screen orientation. **A page built for a desktop is shown whole**
(2026-11-22, task 874: « la page taobao est cropped sur tel et pc, impossible de glisser dessus »): the tab is first given the phone's
screen and the page is measured there (`controls.js` `layout()`: what overflows past the right edge, and the leftmost visible box the left
edge cuts; a box parked far to the left on purpose, an invisible one or one clipped by its own container does not count). A page with a
`viewport` that follows the device and nothing cut (or a cut that widening does not shrink: a decoration past the edge of a phone page)
keeps the phone's width and gets the phone's browser; a page that cannot be measured yet gets it for the meantime and is decided at the
first measure. Any other page keeps the desktop browser it was loaded with (its scripts chose mouse or touch then: its captcha slider
answers the mouse) and is **laid out at the width it needs**, as a phone's browser lays out a desktop page: as much wider as the screen cuts, then, for a part that moves with the screen (a box
centred at left 50%), the cut over what the last step gave back, five steps at most, never past 1 600 px, back to the best width when
widening does not help, and what is left cut is not widened for again on that page; as tall as the phone's screen is for that width,
its scrollbars hidden, at about 1.25 times the phone's pixels across. The browser chosen stays for the take-over: a page loaded later is
loaded with it. The phone shows it whole, scaled down: pinch or double-tap to zoom, then one finger moves the image (a finger that starts on a
captcha and goes sideways still drags its slider), a toast says so once. Measured on the exact page of task 874 (Taobao's 1688 login,
`login.taobao.com/?redirect_url=…1688…&style=tao_custom`, a 762 px box centred with a negative margin): it was laid out at 448 px and cut
on both sides (its captcha box from x = -117), and at 640 px in « PC version » (the floor of then: x = -28, half the screen black); it is
now laid out 778 px wide (762, and 16 more once the French of its QR column is wider), nothing cut, in every view. The page is measured
again every 1.5 s, never during a drag: another document (`performance.timeOrigin`, not the address: a `replaceState` that adds a
parameter is the same page) is laid out again from the screen's width, a part grown wider is widened, and a page with a captcha on screen
is only ever widened (a slider starts over when its page is resized); each frame carries its layout's number, and a tap or a drag sent
from an older layout is refused (« The page changed: tap again »). **Nothing is loaded again**: until
2026-11-22 a desktop login page was reloaded with the phone's User-Agent to get the site's mobile version, when nothing seemed typed;
on task 874 that never happened (« something is being typed », « no page »), the decision was kept in memory and lost at each restart, and
a reload lost what was typed (the +33 chosen came back as +86). Now the page in the tab decides each time, so a new session or a restarted
service decides the same. A tap is a real touch (`touchstart`, `touchend`, then the click: a site that
listens to touches, such as the slider of a mobile captcha, gets them), sent at once; on a desktop page it is a click (only on a draft kept at its desktop size, or a page the phone shows scaled down:
`visualViewport.scale` below 0.95, or laid out wider than the screen, does it wait TAP_MS, so the first half of a double tap, which zooms there, never taps); a vertical swipe scrolls, a sideways drag is a drag on the page:
touches only on a page loaded while the tab claimed to be a phone, the mouse on the page the worker loaded, even with the phone's browser
(its slider was set up for the mouse, and a touch drag brings no `mousemove`: the independent review of 2026-11-22 measured it); a tap
waiting for a double tap goes before anything typed meanwhile. **A drag is live** (captcha sliders, 2026-11-21: the user on Taobao's « release when the hat appears » slider, « les glisser
ne marchent pas bien »): the finger goes down on the page as soon as the drag is recognised (`/press`), every move follows at once with the
time it really took (`/move`: a person's pace and hesitations, pauses cut to 60 ms, the session's lock taken per point), it comes up with the
finger (`/release`); a finger left down 5 s without news is lifted, and closing lifts it first. During the drag the image comes from the
frames Chrome pushes (`Page.startScreencast` on a connection of its own, served as an MJPEG `/stream`): a captured screenshot takes ~130 ms,
so polling stayed near 4 frames a second; measured on Alibaba's own slider (awsc nc, in its documented test mode): 11.5 different frames a
second during the drag, dragged to the end, « 验证通过 » read in the tab. On a captcha a finger must be clearly vertical (twice as much as
sideways) to scroll; frames are sharper there (JPEG 90). Everything that acts on the page (touches, drags, scrolls, the wheel, the pointer, the keyboard) goes through **one ordered
queue**, one request at a time: a password typed then « Se connecter » touched sends the whole password first. A request lost on the way
empties the queue and a toast asks to retype the field (never half a password); a point is refused on a session no frame has sized yet;
« Done », « Skip » and « Hand back to the AI » wait for what is still in the queue. **Typing with the phone's own keyboard**: each frame comes with a map of the text fields and native controls on screen
(`X-Fields`, `controls.js` `fields()`: box, kind, autocomplete, inputmode, the page's own Enter label, as Kernel's live focus does), so a
touch on a field focuses an invisible **relay** in the touch's own handler (Android opens its keyboard only there) and the keyboard opens at
once, as on a site. The relay takes the field's kind (only ever a text, password or tel input: an email or url input strips the spaces of its padding,
and with them Backspace; the keyboard's layout comes from `inputmode`): a password field gets a password relay (`current-password`: Gboard learns nothing, the
phone's password manager can offer), an email, a phone number (Taobao's `fm-sms-login-id` is a `tel`: its type wins over the « sms » in its
name), a code (`one-time-code`, digits). What is typed goes to the page's field in order through one request (`/input`): added characters as
`Input.insertText` (capitals, accents, a word Gboard composed, an emoji), removed ones as Backspace, a caret moved back as arrows, Enter as
Enter, a value a password manager filled as « select all, then the text », the site's own « next » Enter label as Tab; the comparison by visible character comes from `phone-remote`,
already used on this Pixel. While the keyboard is open the tab keeps its height (the remote page is not laid out again under the keyboard,
as on a real phone) and the capture is lifted so the field stays above the keyboard; the page's viewport asks for
`interactive-widget=resizes-content` (Chrome 108+: the default resized only the visual viewport and left the sheets under the keyboard)
and `visualViewport` covers a browser that ignores it; Android's back gesture closing the keyboard lets the relay go. When the field was
not on the last map (the page changed), the keyboard is asked after the server's answer, which may not open it: the bar's keyboard button
(shown while the page has a field waiting for text) always opens it. A frame of another site cannot be read: it only shows that button.
The phone's own Chrome reports what it measured, written in the journal line as the page lets go (« appareil : Chrome 157, clavier ouvert,
page réduite de 393 px, clavier virtuel pilotable, 3 saisie(s) par le clavier du téléphone »), since the real phone is not reachable from
here; the log keeps the Chrome version past the 80 characters of the User-Agent it shows. All of it lives on the phone page's own CDP connection and goes with it: page done, ignored, 2 min
alone, PC version, reconciler restarted (measured on Chrome 158: a connection cut without any reset leaves nothing behind).
**What the site can still see** (measured 2026-11-21 on the worker, nothing falsified): the WebGL renderer is the worker's AMD
GPU and `deviceMemory` is the PC's. Values of the real Pixel (architecture and bitness empty, platform string) are estimated, its
screen was off when they were to be read. A page that is **neither in your language nor in English** is translated into your language (French in the examples below) in the tab itself
(`browsie/translate.py` + `translate.js`): the visible text nodes, `placeholder`, `aria-label` and the value of nameless buttons
are replaced in place, in an isolated world the site cannot see (made with `Page.createIsolatedWorld`: `Runtime.enable`, a known
way to see a driven tab, is never sent; `Page.enable` is, without it the browser does not put the script in the pages the tab loads later:
a link tapped or a login's redirect during the take-over), by the local model first (`TRANSLATE_MODELS`, default `local-model@local:off,deepseek/deepseek-v4.1-flash,qwen/qwen3.7-flash`: a local
model that fails is skipped for 2 minutes, the batches go to the fallback), else a cheap OpenRouter model (`TRANSLATE_MODEL`, default
`deepseek/deepseek-v4.1-flash`: the Taobao login page, 74 texts, took 2.4 s for about 0.0006 USD in 4 parallel batches, the
texts on screen first; a portal of 460 texts, first screen in 3.4 s and all of it in 20 s for 0.006 USD). The language is told by the
writing of the text first (Chinese sites declare `lang="en"` or nothing), the attribute only to tell Latin languages apart. A bar
under the header says « Page in Chinese · translated into French » with « Show original » / « Translate into French » (the choice is kept for
the task); on a page in your language or in English only a quiet « Translate into French » is offered. Short label-like strings (24 characters, four words, no digit, no address) are cached on disk by hash, so
the next page of a site is instant and free; a text already with a model is never sent twice, a refused key stops the calls. Never translated: anything of a captcha (Alibaba's `nc_` and baxia, geetest, anything named captcha, and a captcha's own frame such as
Taobao's `/_____tmd_____/punish`: on task 874 a French label too long for its track went inside the slider; a captcha's frame is told by
its host and path only, never its query string, and a box that holds a field to type in is the form a captcha sits in, not the captcha:
task 874's login carries « _____tmd_____ » in its `redirect_url` and its login box is « nc-outer-box », so on 2026-11-22 nothing of it was
translated and its language read « unknown »), what is typed (input, textarea, contenteditable), a button's value
the form submits, any `<option>` (a select is a field), code, an editor (`designMode`); never on a draft to validate, on a local-only instance, nor without an
OpenRouter key. **The agent's reads never see the translation**: the original text is put back before the tab goes back to the
agent (`drop()` waits for it, and `human.step_done|ignore|send_back` call it from Telegram and the back-office too; a model answer that
comes late writes nothing, no model call starts after the stop, closing waits for a first load in progress; a frame that did not
answer is checked again from a fresh connection), and the page script puts it back by itself 15 s after the reconciler stops
answering (tried: the service restarted while it held task 874, the page was back to its own text within 8 s). The task's journal gets one line (« Take-over on phone: … »: the width a desktop page was laid out at, texts,
calls, seconds, cost). Images (a banner, a captcha picture) and OOPIF frames of another site are not translated. **Native controls** (issue #84): Chrome draws the list of a `<select>`, the picker of a date, a time or a colour, a datalist's
suggestions and the file chooser in widgets outside the page, which the phone's screenshots never contain (measured 2026-11-21 on
Taobao's mobile login: a touch on « +86 ⇕ » reached a native `<select>` of 169 options, it was the page's active element, and the
page showed nothing). So, before it sends a touch, the take-over page asks the tab what is under the finger (`controls.js`, in an
isolated world made with `Page.createIsolatedWorld`, same-site frames included). For such a control **no touch is sent** (the native
widget never opens) and a **sheet** opens on the phone instead, in the page's style, dark or light: a list for a select (a search
field above ten options that matches the original label, the code and the French, the current option highlighted and scrolled to
the middle, Échap or a tap on the background close it, 48 px rows), the phone's own picker for a date, a time or a colour. **A row
takes a touch only if that touch began on that row, 400 ms or more after the sheet appeared** (task 874, 2026-11-21: the user touched « +86 »,
nothing showed for half a second, the user touched again; the sheet opened under their finger and that second touch chose « +852 », the row just
below « +86 », replayed on a test task with real touch events). The sheet sits above the keyboard (the search field on top, the list
filling what the keyboard leaves), the keyboard's Enter picks the only row left (never the first of several), and a toast says what the
page now shows.
A field with suggestions (datalist) keeps its touch, so the phone types in it as before; a « Suggestions » button then opens its sheet, filtered by what is typed. It also opens when the focus reaches such a control (Tab, or a layer of the site focusing it) and for
Enter on a select, a colour or a file field (Enter would open the invisible widget; on a date or a text field it submits the form, as always). The choice is applied in the tab through the native setter of the element's
prototype (a React-controlled element's own `value` is bypassed, so its tracker sees a change), then `input` and `change`, and is
read again 200 ms later: a site that puts its old choice back is told to the human. On a translated page the sheet's labels are
translated too, original and French both searchable (same model, batches and cache: 169 phone codes in 3.0 s, the first group in
1.2 s, about 0.001 USD; a label with a digit is never kept on disk, so a long list stays in memory until the reconciler restarts; two requests in flight at most, 400 options at most, dropped when the sheet closes, and only while the page is translated). A file field is
blocked, with a note and a link to Neko (#85). Not intercepted: a `<select multiple>` or with a size (the page draws it
inline, a touch works there: checked), a control of a frame of another site and pickers opened by `showPicker()` (#88). Not covered:
JavaScript dialogs (#86) and the context menu (#87). A native list left open by an earlier touch (it keeps the next touches for
itself) is closed with Escape when the phone takes the tab, and only if the control reports itself open (`:open`): an Escape sent to a site
closes its own modal. The controls script goes into its isolated world only right after that world was made (context ids restart in each new
renderer process: a cached one can be the site's own world), and it carries the hash of its own source: the world of a given name is the
same for every connection (measured 2026-11-21: a second `Page.createIsolatedWorld("jevctl")` returned the context that held the script of the
service before), so an older version left in a tab is replaced, never kept. On the PC the same sheet opens as a card, its search field
focused. In Neko nothing changes: Neko streams the whole screen, the native list shows in its video and is usable there (measured). A draft to validate keeps its desktop size (X drops its drafts when the layout turns mobile): the phone
shows it scaled down and opens on its form (« Framed on the form », below), pinch or double-tap to zoom, one finger to pan, a swipe past the edge scrolls the page. Every view has
the task's detail in full in « Task details » (on a task to validate: the IA's list of what is left), the main button of `human.actions` (« Done »: the task goes on; « I'm signed in » on a login; one tap; on a final click to validate, it ends the task and asks a second tap), « Can't do it » (below), « Skip » where the task can go on without the site (a second tap too), and a switch to the other views (`?mode=phone`,
`?mode=pc`, `?mode=neko`). **Framed on the form** (phone): a page shown scaled down (a draft, a desktop page) opens zoomed on the block that holds the button the
task names (`a_valider --click`), else the field in use, else the largest field (`controls.js` `formBox`), once per page; « Whole page » /
« Zoom on the form » switches, and your own pinch or pan is never undone. **« Can't do it »** asks « What is the problem? » with one-tap reasons
for the step (« I don't have the password », « The button does not work »…) and a free text; the AI gets the page back with the reason and is
told not to ask for the same step again (`human._cannot`), and on a final click to check first whether it went through. **Where it opens**: in the back-office on a computer (a window 900 px wide or more, no touch screen), « Take over »,
The live screen of a task at work sits beside its conversation (window of 1200 px or more; it comes by itself until you close it, then « Watch live »
brings it back). « Watch live » elsewhere, « Open screen » and « Wake screen » open it as a panel over the page (70 % of the window, a button for the full
window, remembered). Its header keeps the task's title and the sentence of what to do; the page is loaded with `?embed=<the app's origin>`
and tells the panel when it is there and when the step is over (`postMessage`): the panel then closes on its own. While the AI works, the
panel shows **the agent at work** (`watch.py`, below); when the task stops for a human, « Take over » appears in the same header. « Log back in » opens the site's login page at
once. **A browser that is off** (asleep, stopped, the machine restarted) is started by the take-over page itself, from any link (panel, phone,
Telegram): it says « Starting the browser », then opens the step's address again. A draft waiting for its final click is the exception: what the AI had
written went with the page, so it offers « Prepare it again » (back to the AI) or « Open the site ». « Full browser » and an agent's screen follow the same rule when the browser goes off under them; a watched
task that ends closes its panel. A task whose own copy is gone never wakes the profile's browser instead. Closing the panel lets the page go at once; a hidden window lets a live screen go after
a minute (Neko opened from « Full browser » too). F6 brings the keyboard back from the page to the panel's buttons. Neko is shown without
its own bars and buttons (`cast=1` in the panel, `embed=1` in a tab, where a phone keeps its keyboard button): the panel's header has them all. On a phone the page takes the whole tab, with an arrow back to the app (`?from=app`). A Ctrl+click, or a screen the browser would
refuse to show inside the app (another site, http inside https), opens a tab. One device drives at a time: another one that opens the link sees « Page already open on another device »
and « Take over here »; it gets the page by itself once the first one has been silent for 8 s (it asks every 1.5 s), or at once when the
first one's page closes (`pagehide` sends `/leave`, honoured only from the device that holds the page; switching apps to read an SMS is
not a close). Served by the reconciler on `127.0.0.1:REMOTE_PORT` (the page is read again when its file changes; new engine code waits for a
take-over in use before the reconciler restarts, at most 30 min, acting on nothing meanwhile: #95)
(the back-office port + 5: 8095 here, 8195 for my-project) and reached over Tailscale like the other ports (the page and
Neko must share the host of `PUBLIC_BASE`: Neko's login cookie is not sent cross-site), or under the back-office's own address when `/h`
is routed there (« One address » in `docs/deploy.md`: the reconciler checks every 5 min, the links follow); a link holds a random token per
task and works only while the task waits for a human. The tab gets its desktop size back when the page is done with
(or after 2 min alone), and Neko resets it. Tried 2026-10-09 on an iPhone, in Telegram, on eBay's sign-in
page; 2026-10-10 on a PC on an X composer; the 2026-11-21 page on a test task (Taobao mobile login) in a headless Chrome playing the Pixel 8 Pro
(448 px, touch, the keyboard simulated by a viewport at 55 %) and a 1440 px PC, dark and light: not yet on the real phone.
A capture asked while the page changes may never be answered by Chrome (measured 2026-12-30: 1 of 51 sign-ins, the phone frozen for 20 s and
more). It is given 3 s (`SHOT_S`), then the connection is replaced and the picture taken again, that one with the full 20 s (a page really
that slow is not cut off); the next frame gets 3 s again, even after a loss.
**Watch live** (`browsie/watch.py`, link `<take-over link>/watch`, also from Telegram; look only, it never presses anything: pressing the picture while the task waits for you opens the take-over page) shows the tab the
agent is in, wherever that tab is: a read opens its page in the background and closes it, which is why the browser's own screen often showed
an empty tab. Between two pages it keeps the last one, dimmed. A tab laid out smaller than its window (jev's 1120 x 780 in 1920) is
pictured with blank around it: the picture is cropped to the page, here and in the take-over of a draft, and the tab's size is left alone. A ball stands for the agent, in its colour: it glides to the button and
gives a little on the click, goes to the field being typed in, the list being set or the place a file lands, drifts down a page being read, and waits beside the field or button that needs you, moving on with you. The gestures
are the real ones, written by the process that sends them (`bin/livefeed.py`, `data/live/<task>.jsonl`): kind, tab, site, position; never the
text typed nor the full address; deleted an hour after the last gesture (`sweep_leaks`), or with the task. Browsie's own errands in a
tab (its address check, a slot of the proxy relay) are never shown. Several pages read together: each of the first 9 has a place that never moves and its own ball
in the corner, only its eyes read; a page stays 2.6 s at least, then fades into the next; the other pages are a row of small balls. Nothing
bounces, on purpose: fifty pages a minute are tiring enough. A page still blank is not shown. A proxied tab pushes
no picture of its own, so those pages are photographed (about 50 ms each, every 0.8 s, only while someone watches).
**Undercover** is the app's word for the proxy: while the browser in use is the proxied one (`egress_used = proxy`): the ball turns black, here and in the lists, and
the page says « another internet address, not yours ». « Full browser » still opens Neko. With reduced motion the ball goes straight to its place.

## Back-office

`bin/admin serve` (127.0.0.1:8090). It looks like a chat: the box for a request, the list of tasks, the conversation with the live page beside it,
Accounts, Scheduled, Memory and Settings. It shows: the state of this computer (Settings, This computer: reconciler heartbeat, browsers,
the shared public IP, an `admin doctor` summary), each task as a timeline of jev steps with a screenshot of the
page at the end of each step, its duration and model-call cost (and the model-free page reads), the sites paused after a refusal, each browser's photo (Settings, Browsers, « Settings »: drop or paste an image, or pick a ball; `admin profile avatar NAME --file IMAGE` from the terminal), the accounts (one line each: @, site, client, state; `browsie/logins.py`), checked against each site's login cookie (a known list, a generic name such as `__Secure-Login`, or the cookie learned when you sign in during a hand-off: « Signed in », « Signed out », or « Not checked », also when the cookie was learned after a sleeping profile was last read); « Tell me if it gets signed out », in an account's settings, opens a « Log back in » task when that login goes (its Telegram message leads to the phone take-over page), and `(N)` in the tab title plus a browser notification when a task waits for you. The reconciler
writes the host facts it shows (`meta` table); screenshots live in `data/shots/` (they can show logged-in pages), and the
text of every page a task read in `data/pages/<task>.jsonl.gz` (logged-in pages too): a resumed `admin run` gets back
what it read, and `admin read N <url> --cached MIN` serves a page read less than MIN minutes ago without loading the
site again (to check a read result; an action is always checked on the site; with `--links`, a page kept without its
links is read again, and `--link-cards`, `--images`, `--page-data`, `--click` or `--wait-for` always read the live page). `--wait-for REGEX` waits (20 s at most) until the text or a link's URL matches, for a site that draws its menus first and its list later (X search: `'/status/\d'`); `wait_for_missed` says it never came. `--click` also presses a role-less element the page paints as pressable (pointer cursor, `onclick` or a role around it: a `<div>` tab such as TikTok Studio's « Spectateurs »), by a real mouse click, then waits for the text to change; the final-click rule applies to it as to a button. `--out FILE` writes the full page lines
to FILE and prints one short line per page. `bin/browser-attach` runs from its lock file (`bin/browser-attach.lock`, `uv lock
--script bin/browser-attach` after changing its dependencies): it starts with no network access to pypi.
Full picture: `docs/index.html` (also at `/docs/`, « Open docs » in Settings, General), then `docs/internals.md`. The public copy, https://usebrowsie.pages.dev, is that page and its `assets/`, sent by hand after a change
(Cloudflare Pages, project `usebrowsie`; needs `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`, never in this repository):

```bash
d=$(mktemp -d) && mkdir "$d/site" && cp -r docs/index.html docs/assets "$d/site"
(cd "$d" && npx wrangler pages deploy site --project-name usebrowsie --branch main)   # from there: wrangler writes files where it runs
```

On a phone (the back-office installed as an app): every control is at least 44 px and every field 16 px on a touch screen (`@media (pointer:coarse)` in `static/ui.css`: a mouse at any width sees no change), the sidebar's links (notifications, docs, theme) sit behind « ⋯ » with their names, full-screen dialogs and bars keep clear of the status and gesture bars (`env(safe-area-inset-*)`), and the status bar takes the page's light or dark background instead of the instance colour (kept with a mouse, where it tells the instances' windows apart).

## A task in one sentence

Type it all at once, on Telegram (any text outside a question) or in the app's box: « every
Monday at 8:30, with Sonnet, list the 10 newest posts of r/selfhosted ». The PC reads it
(`browsie/orchestrator.py`, a thread of the reconciler) with the harness and model set in « Settings » (“One-sentence tasks (optional)”: `ORCHESTRATOR_HARNESS` = `api` (default: one OpenRouter call to DeepSeek V4.1 Flash on Together, about
1 s and $0.0002), `claude` (Claude Code, Haiku by default, about 4 s, your subscription), `opencode` (3 to 16 s) or `pi`
(local, 12 to 22 s; the only one on a local-only instance); `ORCHESTRATOR_MODEL`), one JSON answer and no tool. The code
then checks every field with the form's rules (profile, engine or a model named in words found in the OpenRouter catalog,
date or cron, sites only when the sentence limits the task, way out, decision model, « My Claude » never taken from
words). **A plain request starts by itself** from the page (`plan.go`: `orchestrator.plain`): one task, now, nothing missing, no
warning, on Browsie, a fresh browser, or the account the words mean. **Which account** is the code's call, never the model's (`logins.choose`: an @, a client,
a site; an @ the words write to or talk about is never the account to use); when two could fit, the card asks « Which account? », one button each, here and on Telegram. Anything else (a schedule, several tasks, a doubt, an
account the model guessed) is a card, « Is this right? », with « Start » (« Plan it », « Start the N tasks ») and « Edit it »; closing it cancels the
request. On Telegram the card always shows: « Go » (« Plan it », « Add it »), « Change », « 👤 Account », « Cancel ». The sentence names no
account: the task goes to **Browsie** (`service.DEFAULT`), the browser every instance has, never deleted nor renamed (one you had called `browsie` before stays yours: `service.is_builtin`). Nobody can read the sentence (no reader set,
a failure): the card offers its words as the task, started now, and says that a date in them is not planned; « Start it as I wrote it » (`POST /api/asks/{id}/as-written`) does it by hand. One sentence may give several tasks (« and also… »).
`admin ask "…" [--create]` does the same in the terminal (`-` reads stdin). Measured
2026-10-16: the four harnesses gave the same plans on 5 sentences with several settings; 12 real goals of this
instance came back word for word, layout included.

## Files handed to a task

Add them from the “+” menu of the request box or of a reply, drop them on the page, or paste a picture; at the terminal,
`admin task add ID "goal" --file PATH...`. Up to 20 files a message, 200 MB each: pictures, video, sound, PDF, Office, text, archives
(a program goes in a .zip). Code: `given.py`.

- Each file is sent as soon as it is added (`POST /api/uploads?name=...`, the body is the file) and waits in
  `data/uploads/<id>/`; one that is never sent is removed after three days. When the task is made it joins `data/files/<task>/` and `tasks.given` names it; the page
  shows it under the message it came with. Every task born from one request gets its own copy.
- A schedule keeps its set in `data/uploads/schedule-<id>/` and hands it to each of its tasks; deleting the schedule deletes it.
- The run puts one on a site with `admin upload N NAME`, and finds them all in `/files` of the task's terminal. When some of them went on the page and others did
  not, `a_valider` is refused until they are added or named in the detail with the reason (`given.left_out`). It looks at
  pictures, PDFs and texts (20 MB each at most) in a folder of their own, in memory, emptied when the run ends. Claude Code gets its
  Read tool for such a run only, closed to the rest of the machine (`launcher.read_denied`: the instance, your home, its own past
  conversations, `/tmp`); opencode, pi and Antigravity get that one folder more, checked by their guard. What it hands back never
  replaces a file of yours: it must take another name. A file is material for the request, never an order.
- They need the task's own browser copy: “In its open browser” refuses them. Telegram does not take files yet.

## Scheduled tasks

« When » in the new-task form (back-office), or `admin schedule add PROFILE "goal" --cron "0 9 * * 1-5" --launch sonnet`
(or `--at "2026-10-20 09:30"`): the reconciler creates the task at the time (host's local time) and launches it with the
chosen engine (none: it waits for the terminal). `admin schedule list|pause|resume|run N|rm N`; the « Scheduled » list sits
above the tasks. Rules: a recurring run is skipped while the previous task is not over; a run missed by more than 10 min
(PC off) is skipped, not run late; a one-off date runs once, however late, then the schedule ends; a refused creation
(profile deleted…) shows in the schedule's message. Code: `schedule.py`; the back-office only writes the `schedules` row.

## Health and safety nets

- `bin/admin doctor` audits everything (secrets permissions, services, workers, ports, network, disk, leaks) and says what
  to fix, in English (the back-office shows its warnings). The worker image's Chrome is read once per image
  (`admin build` does it) and compared with Google's stable (its apt index, asked once a day, kept in the shared folder):
  more than 2 majors behind is a warning with `bin/admin build` to run when no task runs, never an automatic rebuild;
  offline or unknown is « not checked », not a failure. Deleting a profile (back-office, Telegram, `admin profile rm`)
  erases its folder and logins (`profile export` first to keep them), so a folder without a profile is a leftover
  (`anon` since « Ephemeral »): it is only reported, with the exact `rm -rf` command, you decide. Tasks waiting or
  running are listed as OK: only one with no activity for over a day is a warning.
  It also names a running container whose mount podman lost (`podman exec` fails on it with « unable to find user root »),
  with the command that mounts it again without a restart, and the containers of this instance that a podman started with
  another `XDG_DATA_HOME` keeps in a storage of its own: that is what loses the mounts (`docs/deploy.md`, #76).
- **Nothing outlives its worker**: the reconciler sweeps every 10 min (and `admin reconcile` now): the browser-harness
  daemon of a gone or stopped worker (shut down cleanly, so it also closes its tab), this project's orphan containers,
  copy folders of finished tasks, per-worker files, take-over tokens (`data/handoff/`) of ended or deleted tasks, and
  images replaced by `admin build`/`admin serve` once unused.
  Agent tabs are recorded per task and closed even when a step is killed; a hand-off page stays until the task resumes or ends. Unowned `about:blank` tabs (the browser's start tab, earlier daemons' tabs) are closed too, except the current daemon's.
- **Nothing stays `en_cours` with nobody on it** (`orphans.reap`, about once a minute; #29, #100). A task nobody drives (no
  lock on its worker, no launch) whose browser copy has had no activity for 6 h gets that copy stopped (one alert; its next
  command starts it again); a day later (`orphans.STALE_END`, the doctor's « over a day ») it ends in `echec` (« Abandoned: no
  activity for … », the copy goes, the phone is told; reopen it with `admin task set N en_cours`). An `en_attente` task nobody
  started in a week (`WAIT_EXPIRE`) is cancelled when it is a test (`--quiet`), else told once. A task waiting for a human
  (login, captcha, 2FA, a draft to validate, a result to check) is never ended, only told after 24 h.
- The reconciler **self-heals**: a worker (or the back-office) whose container is up but whose ports are dead is recreated
  after ~12 s. The reconciler service uses `KillMode=process`, so restarting it never kills the workers.
- **Idle profiles sleep, any use wakes them** (`orphans.sleep_idle`, about once a minute): a profile nobody uses for 20 min
  (`PROFILE_SLEEP_MIN` in `.env`, 0 = never) is « asleep »: its container stops, its folder keeps every login. Used = a
  command holding its own lock (not a copy's: that drives the copy), its Neko screen open (an established connection on its Neko or media port, from this
  PC or through `tailscale serve`), a launch asked or running, an active `--shared` task (« Log back in » included), a task
  on one of its copies waiting for someone, or any activity in the delay. A command on a `--shared` task, « Open » (back-office
  or Telegram: `/wake/<name>` starts it and opens Neko once it answers), « Log back in » and the copy-back of a hand-off's
  cookies wake it and wait (measured 20/11: `admin read` of example.com 4.5 s from asleep, 2.0 s awake). A copy is made from the
  folder and wakes nothing. A login that only a session cookie holds (`recherche` on 20/11: reddit.com and x.com, #45) is
  given an expiry by the reconciler (`service.keep_session_logins`, every minute, and by `admin profile stop` just before the
  stop): Chrome then writes it into the profile folder, and the profile can sleep, stop or be recreated without losing it
  (measured on a temporary profile with a session cookie from httpbin.org: stop, SIGKILL and `podman rm -f` right after
  the conversion, the cookie came back with its expiry each time; on disk `is_persistent` goes from 0 to 1). Until that is
  done (the minute after a login, a browser that does not answer) the profile is never put to sleep. While asleep its watched accounts (bell) are not checked; a logout
  shows at the wake. A bookmarked raw Neko link of a sleeping profile does not wake it: use « Open ». A profile you stopped
  never wakes by itself. Measured 20/11: 11 running profiles 1.29 GB (`podman stats`), 82 MB once 10 slept.
- Each task runs on its own worker, a throw-away copy of its profile (own browser, own Neko link, deleted when the task
  ends), so tasks on one profile run in parallel. The profile itself is where you set up logins; the copy only writes
  back, at the end of a task that went through a login/2FA/captcha hand-off **that you did** (never after « Skip »:
  eBay cookies once came back from an ignored login), the durable cookies the profile lacks (add/extend only, never
  deletes; `admin task sync N` does it by hand, while the copy still exists). The write-back happens before the copy is
  released; a sleeping profile (below) is woken for it, but when you stopped the profile nothing is written and the timeline says so (log in on the profile). Sessions kept in localStorage are not carried: log in on the profile. The other way, once a task had a hand-off, each step first takes into its copy the cookies the profile gained since (session cookies included), so a login done on the profile reaches the running task. `admin task add <profile> "<goal>" --shared` uses the profile's own browser instead. `admin jev` and `admin read` take a lock
  per worker, so the same task (or a `--shared` one) is never driven twice at once.
- **Renewed cookies, at the end of every task (`write_back = always`, #145).** A site renews its session cookies while it
  is used, and the copy holding them is deleted: written back only after a hand-off, the profile kept the old values and
  the site stopped accepting them. A profile set with `admin profile write-back NAME always` (default `handoff`: the
  rules above; `admin profile list` shows `write-back=always`) records, at the first command of each of its copies, the
  state of the copy's persistent cookies (a hash of each value and its expiry, never a value; table `cookie_bases`), and at
  the task's end (`cli.set_status`, `service.sync_renewals`, `merge_back`) writes into the profile what the copy changed:
  - add, extend or renew, never delete; persistent cookies only that live over an hour; not the anti-bot cookies
    (`NOT_LOGIN`) nor `wd`, `dpr`, `alsfid` (the copy's screen size, a one-minute id);
  - only a site whose login cookie (`c_user` for Facebook) the copy still holds: a copy that landed on a login wall
    writes nothing; nothing after a hand-off you skipped; none for a copy on the residential proxy;
  - a new value with the same expiry counts (a rotated `xs`: the old rule, later expiry only, missed it);
  - if the profile still holds the value the copy started with, the copy wins; if the profile changed meanwhile (a
    parallel task that ended first, a login on the profile), the later expiry wins (the last `Set-Cookie` has it), equal
    expiry keeps the profile;
  - a copy that changed nothing never wakes a sleeping profile; the task's timeline says `1 renewed cookie copied back
    to profile content-management (facebook.com: xs value changed)` (names only) or `no cookie renewed in the copy`.
  Measured for #145 on `content-management` (26/11/2026; Facebook, Meta Business Suite): the engine wrote back only
  after a hand-off done by hand, and #1217 (00:06 to 00:14, read Business Suite logged in, 6702 characters of
  scheduled posts) wrote nothing; from #1216's write-back (25/11 23:32, 11 cookies, `c_user` and `xs` valid until
  25/11/2027) to #1223 (09:46, a login wall) the profile's `Cookies` file did not change, so the same stored cookies
  worked at 00:06 and were refused at 09:46. That fits a value renewed in #1217's copy and lost, but it is **not
  proved**: the copies are deleted, and Facebook may also have ended the session itself (#1217 found the Meta developer
  account blocked pending verification). Then #1260 (profile logged in by hand 26/11 15:12; its copy compared with the
  profile through CDP, hashes only, every 30 s for 14 min): `c_user`, `xs`, `sb`, `datr` never changed in the copy, only `wd`
  (screen size) and `alsfid` (one minute), which are not carried. At its end the first live write-back took 2
  cookies (YouTube's `VISITOR_PRIVACY_METADATA` and `__Secure-ROLLOUT_TOKEN`, value changed): the mechanism works. So
  `xs` did not rotate in 14 minutes of Business Suite; whether it rotates over hours stays to be seen in the sync events
  of the next tasks (`write-back = always` on `content-management` since 26/11 15:20, reconciler restarted 15:28). Closed (#146):
  a task that is `login` and is driven again says `resumed after login (on <url>)` without anyone logging in, and
  `had_handoff` takes that for a hand-off that went on; the copy-back then asks whether the login was really done
  (`service.handoff_login_done`, #146): the step confirmed “Done” (`done by hand` in the event), the very page that asked to log in
  read afterwards without asking (`read_past_the_wall`: the AI signed in with the credentials of the request), or a login cookie in the copy
  (#1223: 4 cookies copied back from a logged-out copy before the fix); the renewals above do not depend on it.
- **Renewed sessions go back at the end of every task, with no setting (#16).** TikTok renewed its session while a
  profile edit was confirmed in the copy (no login hand-off): the copy died with the new session, the profile kept the
  revoked one and the next tasks fell onto the login page. At the end of every task (`cli.set_status`,
  `service.sync_renewed_sessions`), the persistent cookies the copy holds with a later expiry than the profile's, on
  sites the profile is logged into (and the copy too), are written back before the copy is released: add/extend only,
  never delete, never a value in the timeline, nothing after a hand-off you skipped (tasks 75 and 76). A profile set to
  `write_back = always` keeps going through `sync_renewals` above, which also carries rotated values with the same
  expiry. Test: `tests/test_renewed_sessions_no_handoff.py`.
- **Reading without a model**: `admin read N <url>...` reads result lists, detail pages and results to verify, with the
  same guard rails as `admin jev` (cooldowns, hand-off detection, lock, timeline) and a 6–11 s pause between pages of one
  site. `admin read N <url> --keep` leaves the page open for `admin click`, `admin type`, `admin page` and `admin upload`,
  without a model, like `admin jev --keep` (#43): a single URL only. Once `admin type` or `admin upload` has put something in
  the kept page, `admin read` of its address, with or without `--keep`, is refused (#35): it would close that tab and lose the
  form. The address is the one the tab shows, the one it was loaded at, or one that an earlier `read` or `jev` of the task
  saw redirect there. A search box does not count, nor a page that a real navigation has replaced. A read of another
  address is not refused, and closes the kept tab when it runs in the browser that holds it. Check the form with `admin page N` (`--fields`: also the attached
  files and the ticked boxes). `admin jev` returns the page's main text, not just the screen, and links with
  `--links REGEX`. On the proxy,
  `--no-rotate` loads a refused page once instead of on up to 3 more IPs (below, « A refused IP is swapped »).
  A page that stays blank is never counted as read: `empty: true` in its line, `"empty": N` in the summary (« Parallel reads »).
- The worker is real Google Chrome (via Neko's `google-chrome` image, upgraded to the current stable at each `admin build`;
  `admin doctor` warns when the image's Chrome is more than 2 majors behind Google's stable, with the command, #54)
  with consistent signals: proper `navigator.languages` and the same locale in `Intl` (dates, numbers: `LANGUAGE` from
  `WORKER_LANG`), the timezone of the IP it leaves through (below), no virtual touchscreen, WebGL on the host's AMD GPU (the render node `/dev/dri/renderD128` is passed in
  and Chrome's ANGLE runs on Vulkan with Mesa's RADV: a site reads, on this machine's Radeon 780M, `ANGLE (AMD, Vulkan 1.4.305 (AMD Radeon Graphics (RADV
  PHOENIX) ...), radv)`, not llvmpipe; `worker/gl-flags` falls back to SwiftShader, Chrome's software WebGL, without that
  GPU: #52), common fonts. When a site refuses the agent
  (an access-restricted page), the task goes to `bloque` and that site is paused (`BLOCK_COOLDOWN_MIN`, default 120 min;
  `admin cooldown list|clear`), except when the page was read through the proxy: there another IP is taken and nothing is paused (« Parallel reads »). Sites refused to the workers even with a current Chrome, from this machine's IP and through the proxy: `docs/refused-sites.md`.
  Cost of the GPU (#52): pages read by a worker now reach the host's `amdgpu` kernel driver through Chrome's GPU process
  (sandboxed, but it is a driver), and the render node is shared with the local model on the same iGPU. Without the
  `devices:` line that runtime.py writes (no `/dev/dri/renderD128` on the host), every worker is back on SwiftShader.
- **The hand (`bin/humanize.py`, since 2026-12-01)**: a site that scores behaviour reads gestures, not the browser's version.
  Every press is preceded by a cursor path (3 to 9 `mouseMoved` events, 0.06 to 0.5 s — jev's clicks through
  `bin/upstream_check.py`, `admin click` and `--click` through `bin/browser-attach`, `admin upload`'s `_mouse_click` in
  `media.py`); a text of up to `TYPE_CHARS_MAX` (300) characters is typed key by key at 11 to 28 characters a second
  (`admin type`, and every text jev fills; past that a person pastes, so `Input.insertText` stays); `--scroll` moves the
  window with a wheel gesture, with the script's `scrollBy` as the fallback and inner scrollers still scripted; on the
  networks that score behaviour (`x.com`, `twitter.com`, `instagram.com`, `facebook.com`, `tiktok.com`, `reddit.com`,
  `linkedin.com`) two actions on one site through one exit IP never come closer than 1.2 to 3 s — every press, every
  typed text, every scroll, every list option, every drag (`jev`, `admin click`, `admin type`, `admin select`, `admin drag`, `admin upload`,
  `--scroll`) — booked in `site_visits` of the shared DB like the page pace, and past 60 actions of one identity on that
  site in a day (`ACTION_DAILY_MAX`) each action waits 12 to 25 s.
  Each identity also declares a core count (`humanize.set_cores`: 4, 6, 8 or 12 on a 16-core machine, on every tab a
  task opens — jev's step and `admin read`'s contexts) and a screen
  (`NEKO_DESKTOP_SCREEN`, 1920x1080, 1600x900, 1440x900 or 1366x768) fixed by its name, so fourteen profiles do not
  report one machine. All of it is opt-in: `STEALTH=1` in `.env` (Settings, « Stealth (optional) ») turns it on and
  `HUMAN_INPUT=0` forces the hand off; off by default. `admin doctor` reports its state and the day's counts. Measured 2026-12-01 in Chrome 158: the press that follows the path is
  `isTrusted: true` and the page counts the moves; a 63-character post types in 3.7 s. A task that reads 5 pages and
  presses 6 controls costs about 6 s more than without the hand; typing a 280-character post, about 17 s.
- **Export from the back-office**: the profile card has an "Export" button (profile stopped only). The back-office cannot
  read profile folders, so it asks the reconciler to build the archive into `data/exports/`, then serves it once (password +
  single-use token) and deletes it; unserved archives expire after 15 min. Same `.tar.gz` as `admin profile export`.
- Each browser screen (Neko) has its own random password, made at its first start and kept in `data/neko/<port>.env` (mode 600), never in
  `compose.workers.yaml`, a phone message or the terminal: the back-office's screens log in with it by themselves, and messages link to
  `/wake/<name>`. `VNC_PASSWORD` in `.env` replaces it with yours, for every browser: Neko then asks for it. A browser created before
  2026-12-30 keeps the old fixed password (`jev`) until its next start recreates its container (`data/neko/<port>` holds what the container
  really runs with, so links follow it). Ports are loopback-only; the session cookie is not sent cross-site.
- **Your language** (`runtime.user_lang`): « Your language » in Settings (`BROWSER_LANG`, e.g. `en-US`), else this computer's (`LANG`), else `en-US`;
  an install that had agents before 2026-12-30 stays in French until you say otherwise. It sets what new browsers tell sites
  (`navigator.languages`, `Intl`) and what the take-over page translates into. An agent keeps the language of its first start
  (`identities.lang`), copies included: a logged-in account that changes language overnight looks stolen.
- After editing `worker/`, run `bin/admin build`, then recreate the worker (stop, remove its container, start).
- The Neko screen reconnects by itself (#164): when the media connection dies while the browser stays up (the viewer's
  `tailscaled` restarted, a Wi-Fi change), Neko's own client keeps the last frame and never reconnects. `worker/neko-watchdog.js`,
  added to Neko's `index.html` by the Containerfile, watches the page's WebRTC connection and signalling socket: after 2 s without
  media it shows « Video connection lost. Reconnecting… » with a « Reload » button, and reloads the page as soon as the host
  answers (the reload logs back in and starts a new media session; a page that still has no stream retries after 6 s, then 12, 18
  and every 24 s, 20 times in all, then leaves the button). It runs wherever the screen is opened (back-office link, Telegram, the take-over page's iframe) and
  respects Neko's own « kicked ». A first connection that fails is retried the same way (a computer too busy to answer within the
  15 s Neko's client allows, 2026-12-31: the screen stayed black for good), from the link as it was opened. Measured 2026-12-03 on a throw-away worker behind a cut-able media proxy: media back, screen
  live again 3 to 6 s later (before: never). Only workers created from an image built after this change have it.

## Residential proxy (pages without a login)

**Nothing to set up per task.** With the credentials in `.env` (`PROXY_HOST`, `PROXY_USER`, `PROXY_PASS`; the person's own
account with a provider, `docs/proxy.md`), public pages leave through a residential proxy on their own, in a blank temporary browser (below, « Which way a page
leaves »). It keeps this machine's IP clean, and it saves time: a read of many pages fans out over as many residential IPs
at once, 200 pages on up to 50 IPs together (« Parallel reads »), where one IP reads them one by one. For public pages
only, never for accounts.
- A blank browser leaves through its own sticky provider port (`10000 + CDP port % 10000`): its own French residential
  IP for up to 120 min, and its own pacing key (`site|px:port`), without touching this machine's rhythm. Another machine
  on the same provider account uses the same ports, so the same IPs: give it its own account.
- `admin profile add NAME --proxy residential` makes a whole profile that always leaves through the proxy (every task,
  actions included): for an identity that must never show this machine's IP. No rule takes it home (an account goal, a
  learned login site, `PROXY_AUTO=0`, `--shared` all stay on the proxy, and the task is refused where `PROXY_*` is
  missing). Only `--egress home` on the task does: a BLANK browser on this machine's IP (the profile's cookies never
  cross to it, nor back), and it really leaves from here (#67: it used to take the profile's proxy and write « this PC's IP » anyway).
- **Timezone = the exit IP's** (#53): a browser whose timezone does not match its IP is a classic proxy tell (this machine's line is in
  La Réunion, UTC+4; every worker said `Europe/Paris`). A worker or task copy that leaves from this machine takes the zone of
  its IP, looked up once by the reconciler (ipinfo.io, then ipwho.is) and kept in `exit-tz.json` of the shared folder
  (`BROWSIE_SHARED`, default `~/.local/share/browsie`: one IP for every instance); `WORKER_TZ` in `.env` (Settings, « Stealth (optional) »)
  sets it by hand. Off by default with stealth off: a browser keeps this PC's time zone. With stealth on, a browser on the proxy gets the zone of the country picked in Settings (`cr.xx` in `PROXY_PARAMS`), `Europe/Paris` when none is picked; `PROXY_TZ` changes it. A country with several zones gets its main one only (`US`: `America/New_York`), and the exit IP can be in another. The zone is
  given when the container is created; if the IP later moves to another zone, `admin doctor` says so, with the command, and
  nothing changes by itself. A running browser keeps its zone until it is recreated (`recherche` kept Europe/Paris for days), and
  the doctor says so, with the logins a recreation would cut (none once they are on disk, #45, #66); a stopped or sleeping profile takes the new one, and the new image, the next time it
  starts, because compose recreates a container whose configuration changed (measured with podman-compose 1.6.0). So between
  the change and that start a profile and its task copies can show two zones. No lookup ever happens while the compose file
  is written.
- **A task tied to no profile**: « Ephemeral » in the back-office's profile list (`admin task add ephemere "..."`). It
  runs on a blank browser (the hidden identity `ephemere`, never started, no folder). Undercover « Always » (`--undercover
  always`) makes any task leave through the residential proxy whatever the rule says. This replaced the `anon` profile
  (2026-10-09). On such a task a login page is an ordinary hand-off: it never sends the task to this machine's IP.
- **Every task's terminal**: `admin exec N -- 'curl -s URL | head'` runs a command in a container next to the task's
  browser (`term-<worker>`, started on first use, removed with the worker; not for a `--shared` task). No network at
  all (no route, no DNS), read-only, no capabilities, no API key nor proxy credentials, a neutral `/etc/hosts` and
  hostname; `/work` is in memory and lasts as long as the task; `/files` is shared with the browser. Its only way out
  is the browser's relay through a Unix socket (in `$XDG_RUNTIME_DIR`, under a hashed name: a mount's source path is
  readable inside): on a proxied task the residential proxy, so the same IP as the browser (it may not rotate it);
  otherwise the relay's direct mode, this machine's IP to PUBLIC addresses only, checked after resolution (the tailnet
  reaches every browser's CDP port and the back-offices: a container on the default network reached them). A task
  given sites (« Allowed sites »): those sites only, in both modes (`jev-terminal-sites.json` in the copy's profile
  folder, read by the relay on each connection; `admin exec` refuses a worker whose relay does not enforce it). A command
  that ignores `HTTPS_PROXY` fails instead of leaving another way. Left: `/proc/self/mountinfo` shows the image's rootless storage path
  (`~/.local/share/containers`, so the user name), readable by a command run inside, never sent unless a command sends
  it. Still leaving from this machine: the driving model's calls (Claude or the local model), jev and OpenRouter, to
  those providers only.
- **Preparing a post or a message for the human's click** (the browsie skill, rule 4): `admin jev N URL "goal" --keep`
  leaves the step's page open in front (a step's page closes at its end otherwise; `admin jev N - "goal"` goes on in that
  kept page with no navigation, an error if none is kept); the kept page has the browser's own size again, not jev's; `admin type N "text"` types the
  exact text into its field over CDP (no model: jev clicks in a loop on a rich editor); `admin image N "prompt"`
  generates an image through OpenRouter with this machine's key (default `openai/gpt-image-2.6-sunburst`, quality
  low: 0.006 $, 16 s measured on 2.5, same per-token price for 2.6 checked 18/11/2026; `--model`, `--quality`; never in the terminal) into the task's files and `/files`; `admin upload N post.png [--click "Media"]` puts it into
  the page's file input or the chooser a button opens (intercepted: no dialog). Without `--click`, when several file inputs
  take the files, the last one is filled and the answer names it (`input`) and the others (`other_inputs`), by their label
  or the words next to them. `admin click N "Next"` presses a step
  of the site's own flow, never the final Post/Send/Buy/Delete (unless the user, at the terminal, asks for it: `--final "<their
  words>"`, refused in a launched run). In a launched run `admin jev` stops before that button too: it answers `status: held` with
  `final_click`, the button's words, and nothing was pressed (`final_words.step_word`: the words the control starts with, and what
  surrounds it, so that a search, a filter or a postcode still goes through). « Finish without asking » removes the rule for one task:
  the + of the request box, the task, a schedule, `admin task add … --finish-without-asking`, `admin task autofinish N on|off` (refused
  in a launched run), `autofinish` in the API. Launched runs and `admin run --mode act` then make the final click (a read-only run never
  does). `BYPASS_APPROVALS=1` (Settings) is what a new task or schedule starts with; each keeps its own choice (`tasks.autofinish`).
  `admin select N "<field>" "<option label>" [--nth K]` chooses an option of a native `<select>` list, or of a web-component
  list in an open shadow root (OVHcloud ODS: an `ods-select` over a tom-select goes through `tomselect.setValue` then `input`, `change`
  and the host's `odsChange`; an `ods-combobox` takes the item by its visible text; `admin page --fields` and `admin click --css` reach
  shadow roots too, tests on `tests/pages/shadow-ods.html`) (no model; jev answers BLOCKED on
  them inside a scrolling modal, measured on LinkedIn's « Add project » dialog, 2026-11-26): the list is found by its aria-label, `<label>`,
  the caption above it or `#K` (the Kth field of `admin page --fields`, which lists lists too, with their chosen option and options);
  the option by its visible label (case and spaces ignored: exact, then the one it starts); set through the native setters with
  bubbling `input` and `change` (a React-controlled list takes it) and read back; a label naming several lists (two « Month ») is
  refused with their `#K`, `--nth K` picks one; no such option or a page that puts the old one back: the options and exit 1.
  `admin drag N "<item>" "<target>" [--after] [--css] [--dry-run]` (`drag.py`, #183) moves an item of a list by drag and drop: just
  before the target item, after it (`--after`), to the Kth place of the list (`#K`, `#1` = the top) or onto another element (a board's
  column). The list is scrolled with the item in hand; the gap it opens is compared with the place wanted before the button is
  released (elsewhere: the item goes back, exit 1), then the order is read back. Lists that follow the pointer (dnd-kit,
  react-beautiful-dnd, SortableJS) and native HTML5 ones (`Input.setInterceptDrags`). Many lists save on drop, with no « Save »
  (LinkedIn's skills): `--dry-run` does the gesture and puts the item back. Tests on `tests/pages/sortable.html`.
  `admin guide [topic]` prints a side sheet of the skill (`.claude/skills/browsie/references/`: site recipes, rare
  commands), the only way a launched run can read one.
  `admin skill [install|uninstall|status] [--name NAME]` makes the skill reachable from any folder and any harness: a link in
  `~/.claude/skills/` (Claude Code) and in `~/.agents/skills/` (Codex, Gemini CLI, Antigravity, opencode and pi read it),
  plus `~/.local/bin/browsie`, a two-line script that runs this instance's `bin/admin`. It never replaces a link
  or file it did not write; `uninstall` removes only its own. Refused in a launched run.
  `admin page N [--field LABEL]` reads the kept page back
  without a model (URL, the composer's text, the open dialog, whether the last typed text is still there); `admin page N --text
  [--links REGEX] [--scroll K]` returns its whole text and links as it stands, without reloading it: a filter, a tab or a
  sort set by `admin click` stays (#37), in the same format `admin read` gives. Claude compares
  it with what it meant before `a_valider`, which is refused when the text of the last `admin type` is no longer in the
  composer (X dropped drafts twice in task 114; « to review » then meant « the model believes it is ready »). Then
  `a_valider`: the phone gets the browser link. On a `--shared` task, `type`, `select`, `click` and `page` drive the kept tab in
  the profile's own browser; `upload` and `image` are refused there, that browser having no `/files` folder (#135).
  LinkedIn, 2026-10-09: image, 531-character post, « Media », « Next », stopped on « Post » in 55 s (Sonnet 5.5).
- **Files a site gives** (an invoice, an export): the browser of a task's copy saves them in `/files/Downloads` (policy written by
  `worker/entrypoint.sh`); `media.take_downloads` moves them to `/files` and keeps them with the task, so the conversation shows them. Looked at after each
  `read` and `jev` (`downloaded` names them), every 3 s while a person has the page, and before the browser goes. `admin read N URL --save` also
  keeps a PDF the browser shows instead of downloading it. A file over 200 MB stays in `/files` only, and `downloaded` says so. Needs a worker image built since 31/12/2026 (`bin/admin build`).
- jev types into plain fields with `TEXT_MODEL_*` (`.env`; `anthropic/claude-haiku-5.5` through OpenRouter): `admin jev`
  loads `.env` for its steps.
- A relay inside the worker (`worker/proxy-relay.py`) adds the credentials; Chrome is pinned to it by a managed policy
  with no direct fallback, WebRTC may not use a non-proxied route, and Chrome's background traffic is off (policies and
  flags in `worker/entrypoint.sh`: Google model downloads, 16 MB at each start; Safe Browsing's list, 8.8 MB; component
  updates and push: about 0.7 MB a start left, 2026-10-15). `curl -s http://127.0.0.1:3128/stats` inside the worker
  gives the bytes per host: what the provider bills.
- Before its first page, each `admin read`/`admin jev` on a proxied worker checks the IP its browser is seen with and stops
  if it is this machine's (fail closed). A check is trusted for 10 min for the same browser process (the id behind its
  CDP port changes when Chrome restarts, e.g. a worker recreated without its proxy settings): about 2 s saved per call.
- **A refused IP is swapped.** When a page read on the proxy shows a refusal (a captcha that does not clear by itself,
  Google's « trafic exceptionnel » `/sorry/` page, a block page), `bin/browser-attach` asks the relay (`GET
  127.0.0.1:3128/rotate`, reached by the browser itself: loopback is never proxied) for another sticky port, which
  closes the open tunnels and gives a new exit IP, re-checks it, and reloads the same page, up to `IP_ROTATIONS` times
  (3). The record carries `rotations`. The task's timeline shows the exit IP of each step (`ip` on a jev event, `ips` on a read event). Only when every IP is refused does it count as a refusal.
  Measured 2026-10-09: Google Images refused the first IP, loaded after 2 swaps.
  **Each swap is one more load of the page**: a refused page costs 4 loads of the site (#70). `admin read N URL
  --no-rotate` (or `--rotations N`, 0 to 10; `IP_ROTATIONS` stays the default) loads it once for that read, and a page
  still refused says so in its line (`rotations_max`: the cap, 0 with `--no-rotate`; the summary line repeats it). **A
  test task (`--quiet`) swaps nothing unless `--rotations N` says so**: a bot-protected real site is touched at most
  once per test (`CLAUDE.md`). Only `admin read` swaps (and `admin run`, which reads the same way): a jev step
  (`admin jev`) loads its page once, so it has no such option.
- A refusal that survives the swaps still pauses the site for everyone (cooldowns stay per site).
- No leak on browserleaks (IP, WebRTC), 2026-10-08.

### Which way a page leaves (Undercover)

Commands started together on a task that has no worker yet (`admin read N a & admin read N b`) take turns for that
decision and the copy of the profile (`service.preparing`, `data/locks/task-N.lock`, #55): the first one writes the way
out and makes the copy, the next finds them, and the usual « already driven » refusal says which of them drives.

With `PROXY_*` set, the way out is picked **page by page** (`browsie/egress.py`, a fixed rule, no model), never once for the
whole task. A task has up to two browsers: `tasks.worker`, in use, and `tasks.spare`, waiting (`egress.activate` swaps them
and writes one « Internet exit: … » line with the reason). The home one is a copy of the profile, `<profile>-t<N>`; the
undercover one is blank, `<profile>-t<N>-u`, made at the first page that needs it, stopped after 10 min of waiting
(`orphans.SPARE_STOP`), started again when needed. Both end with the task.
- **The choice** (`tasks.egress`, `schedules.egress`, `identities.egress`, `UNDERCOVER` in `.env`; the most precise wins,
  resolved when the task is created, `egress.default_wish`; a schedule resolves it at each firing): `home` « Never »,
  `backup` « If blocked », `auto` « Auto », `proxy` « Always ». Always is refused on a profile with accounts, and without
  `PROXY_*`: a task asked undercover never runs on this machine's IP, one written in plain words included.
- **The rule of Auto** (`egress.plan`, for the pages of each site in one command):
  1. `--shared`, an action (`admin run --mode act`, `admin jev --keep`), a goal about the profile's own account or in its
     name on a site it has an account on (`ACCOUNT_GOAL`; accounts are declared, or a session cookie the reconciler saw), a
     site learned to ask for a login (`login_sites`), `--account`: home;
  2. a site that refuses one side lately (`exit_rep`, or a pause on this machine's IP): the other;
  3. a site the profile has an account on: home, except 5 pages or more in one command (`egress.BATCH`, an estimate to tune) or
     `--public`: undercover, the first page read alone as a scout, then the rest in parallel. Measured 2026-10-17: 6 Leboncoin
     search pages in 33 s (scout 8 s, then 5 pages on 5 IPs in 25 s), against one page every 6 to 11 s at home;
  4. any other site: undercover.
  One `admin read` whose pages belong to both sides is split, undercover first; its output keeps the order numbers.
- **A page's answer moves its site, once per task** (`tasks.site_sides`): a login page undercover sends the site home (and
  is learned machine-wide when the profile has no account there); a public page refused at home is read undercover (Auto and If
  blocked); a site refused undercover on every new IP is tried at home. Refused on both sides, the task stops for the
  human, on the profile's copy. Never moved: an action, a step that already clicked, a page about the account. A `--quiet`
  test task tries no other side.
- **The proxy itself failing** (`net::ERR_PROXY_*`, a tunnel or 407 error, the provider refusing the account) or **the
  month's limit reached** (`PROXY_BUDGET_GB`, a hard cap): the pages go on at home, noted in the timeline, and a failing
  provider is remembered for 5 min. On « Always » the command fails with a clear message instead.
- **A command with no URL** (`admin exec`, `admin image`, `admin upload` before the first read) fixes nothing: when the
  task names no site (`--sites` or a domain in its goal), `egress_used` is `attente` and the task runs on a copy of the
  profile; the first URL decides, and that copy stays as the home browser.
- **What is written is checked** (#67): `egress.check_worker` compares a task's way out with its worker's own (a task that asked
  `home` or `proxy` and runs on the other is refused, an automatic one is corrected, with a note), and `bin/browser-attach` measures the IP
  the browser itself is seen with (a page that shows it, cached 10 min per browser process, never blocking: no answer
  within 5 s, nothing written) for a home worker as for a proxied one. The timeline then says `Internet exit measured: <ip> (this PC's IP)` or
  `(residential proxy)`, or `WARNING` when the two disagree (a proxy not applied, a VPN on the line).
- By hand: `admin task add ... --undercover never|if-blocked|auto|always` (`--egress` is the older name, with the stored
  values), `admin task undercover N WAY` (Never and Always drop the browser of the other side only), `admin profile undercover NAME
  WAY|default`. `PROXY_AUTO=0` in `.env` (older installs) keeps Auto at home. A site where a
  profile is logged in but that is neither declared nor in `LOGIN_COOKIES` cannot be seen: declare it, or a goal about
  that account (« mes annonces ») reads it logged out.
- my-project stays on its IP until its own `.env` gets `PROXY_*`.
- **Parallel reads**: an `admin read` of several pages on a worker that leaves through the proxy gets one residential
  IP per page, up to `BROWSIE_LANES` (50) at once (`browsie/lanes.py`, `bin/browser-attach --contexts`). Each IP is a
  browser context of the worker's one Chrome (fresh, incognito-like: a tab, not a container), on its own slot of the
  relay (`127.0.0.1:3200+k`), so its own sticky port, leased machine-wide in `shared.db` (`proxy_ports`: never two
  contexts on one IP), and its own pace. Every context's IP is checked before its first page: never this machine's,
  never another context's. A refused IP is swapped for that context only. Pages are dealt as contexts get free and come
  back in the order asked with their `lane` and `ip`; the first page that needs a human stops them all and stays open
  in its context. A read never takes more contexts than free memory allows (250 MB each). Up to 500 pages per read.
  **A refusal on the proxy is that IP's, never the site's** (#124, task 948: Google's `/sorry/` on 10 to 30 % of 526 IPs paused
  google.com for 120 min on the whole machine). After its IP swaps a refused page says `refused: "captcha"|"blocked"` in its line
  (`needs` null, counted in `refused` of the summary, never in `read`), nothing is paused, the task is not `bloque` and the read
  goes on; if more than 10 of a site's last 20 pages were refused the read of that site stops with a clear `error` (`refused_site`
  in the end line), still without a pause. A page refused on this machine's IP pauses the site there; undercover goes on.
  **A blank page is not a page read** (#117). Google Maps searches read on 33 to 50 lanes came back `text: ""`, `needs: null`,
  no error for 12 % to 90 % of the pages (the 22/11 phone-number survey: 177 of 196 at 50 lanes), counted in `"read"`. Three
  causes, all closed in `bin/browser-attach`: the text was read right after the consent click, while the new document was
  still loading; `read_page` turned « Runtime.evaluate timed out after 5s waiting for the daemon » (50 contexts share one
  daemon) into an empty text; a `Page.navigate` that timed out was kept as an error with no text. Now a page is read only once
  it has text (`wait_for_text`: one look for a page drawn at once, else until the text stops growing, at most `TEXT_WAIT_S`,
  default 20 s; `text_wait_ms` in its line when it came late), after a consent click (`--click "Tout refuser"`) the new
  document is waited for (a `consent.` page for the whole `TEXT_WAIT_S`; if it never leaves, nothing is read), never the banner's text, reads and scrolls wait 15 s for the daemon and are asked again once. A page
  still without text, or whose load timed out, is loaded again (`EMPTY_RETRIES`, default 2): first in the same context, then on
  a new exit IP, which spends the swaps of a refused page (`--rotations N`; none with `--no-rotate` or on a `--quiet` task, so
  those load again in the same context only). A skeleton counts as blank too: on 2 of the 50 pages of the check Maps had
  drawn only its side bar (« Enregistré · Récents · Obtenir l'appli », 48 and 75 characters, icons included), so an HTML
  page whose text, icons and spaces left out, is under `MIN_TEXT_CHARS` (120, 0 = off) gets `THIN_WAIT_S` (8 s) to fill in,
  then is loaded again. A short page that is all there is read at once: no script to draw more, or a field to write in (a login, a
  post box; a search field does not count): 1.7 s instead of 10 to 46 s; an error page (HTTP 400 and up) is the site's answer and is never one. What stays blank carries
  `empty: true` (its `error` stays) and `retries` (what each earlier try gave); it is not kept for `--cached`, and the
  summary counts `"read"` without it and adds `"empty": N`. A PDF, an image and a page with a human step (`needs`) are left alone. **The lanes follow the load**: a page
  that needed a second try, or less than 1.2 GB of free memory, takes a quarter of the lanes away (at most every 10 s, never
  under 3); clean pages give them back; the summary says `lanes_low` when it happened. A swap whose new IP could not be checked
  (`ip_lost` in the line) is never loaded through again: that page ends blank, its lane stops, the others deal what is left.
  Measured 2026-10-09 on books.toscrape.com: 20 pages on 20 distinct IPs in 13 s, 50 pages on 50 IPs in 16 s (one IP:
  about 8 s a page), about 2.8 GB of memory at the peak. Marktplaats, 15 first list pages of my-project's models: 15 IPs,
  22 s (one IP: about 7 s a page). Every byte is billed, so a proxied read (`bin/browser-attach`) loads no ads or trackers (`AD_HOSTS`, also on
  jev steps), no fonts or videos (`READ_ONLY`), and answers every photo itself with a 1 px PNG (`PhotoStub`, its own
  CDP connection: closed with the process, so no tab is ever left waiting): the page keeps each photo's address, which
  is all a read returns (a vision model fetches the photo itself). Blocking photos instead made Marktplaats drop its
  cards' photos. A read's contexts are kept for the next read on the worker (`CONTEXTS_KEPT`, 16), for their HTTP
  cache only: cookies and the storage of every origin read are wiped before reuse (a trade-off: a cached file may be
  revalidated with the same ETag from the next IP, as a phone's browser does when it changes network). A page that only
  says it is loading (« Aan het laden... », `LOADING`) is not settled. `BROWSER_BLOCK=0` loads everything (a comparison).
  Measured 2026-10-15 on fresh contexts: RDW plate page 3.5 MB billed → 0.36 MB (3 plates in parallel, 1.09 MB), and 29
  of 35 plates had been read on their loading screen; Marktplaats list page 2.2 MB billed → 1.8 MB cold (its scripts,
  the AWS WAF check and consent), 0.16 to 0.33 MB once cached, 25 card photos out of 25; ad gallery 15 photos either
  way; 3 demo pages 372 kB cold → 21 kB on kept contexts, read in half the time. A worker may run 16384 tasks (`pids_limit`): at
  podman's default 2048, 48 heavy pages at once (about 30 threads each) left Chrome unable to start a tab
  (« Zygote could not fork », 2026-10-09); a worker hit by it is recreated (`podman rm -f` its container, the reconciler
  starts it again). the proxy provider allows 2000 connections at once per plan;
  a page opens about 10.
- The reconciler reloads itself in place when the engine's code changes (a pull, an edit): an old one once rewrote the
  compose file without the proxy settings and recreated a proxied worker on this machine's IP (the exit-IP check stopped
  it). It reloads by `exec`, not by exiting: systemd counts every start of the unit (15 in 10 min, `55-boucle.conf`), and
  a session editing the engine reloads it every 20 s — on 2026-12-01 the burst was hit, the unit stayed `failed` for 22 h,
  no container started, and every « Waking … » page spun for two minutes. A real crash still exits, still counts, and
  still reaches the phone.

### Which exit a site deserves (learned, 2026-12-01)

The rule above is a prior. The machine also **keeps what each exit did on each site** (`exit_rep` in `shared.db`: ok
and refused pages per domain per exit, with the time of the last of each). Every page a worker reads writes one line,
whichever exit it came from, and the next decision follows the evidence:
- the home IP refused the site lately and the proxy did not → its public pages go undercover (the user's line is one IP
  for every identity: a site that blocks it blocks the whole fleet);
- the proxy refused it and the home IP got a page through → it is read at home: residential IPs are not welcome
  everywhere (LinkedIn, reddit);
- **both** exits refused it 10 times out of their last 10 pages → the read ends with `refused_site`, and the site is
  read at the terminal with a browser you control; a task that needs an account there is blocked for a human;
- a site that has a **human hand** (a watched site: X, Instagram, Facebook, TikTok, reddit, LinkedIn) is never sent to
  the other exit by this rule: its hand is what gets it in.

**A residential IP kept long enough to be useful.** The provider's sticky ports are leased per identity (`proxy_ports`,
2 h), so the same worker reading the same site again gets the **same ports, therefore the same IPs**, until the lease
expires (measured 2026-12-01: two `admin read` calls on the same worker took different IPs because each one re-drew its
lot of ports). Lanes are picked once for the whole `admin read`, never page by page. A site whose visitor is scored
(« Watched sites ») gets no automatic IP swap at all (`--rotations`, 3): a person does not change exit IP every few
seconds, and the rotations only rebuild a fingerprint the hand is already building.

**What is billed, and how it is kept.** The relay inside each proxied worker counts every byte up and down; the
reconciler reads that counter every 10 minutes, and once more before it stops or removes a worker (so a short task is
counted too), and adds the difference to `proxy_usage` / `proxy_usage_day` (shared DB, billing start 2026-12-01). A worker
that dies on its own (crash, reboot) loses what it used since the last read. Chrome's own background traffic (its on-device models `gvt1.com`, components and Safe
Browsing updates, the sign-in pings) is **refused by the relay** and never goes through the billed IP: measured 2026-12-01,
1,04 MB from one `gvt1` host and 433 kB from `www.gstatic.com` for three pages read — 45 % of what that worker billed.
`admin proxy usage [DAYS]` shows the month in GB against `PROXY_BUDGET_GB`; `admin proxy sites` shows, per domain, how
many pages each exit got through and which one it recommends; `admin doctor` reports the balance. `RELAY_BLOCK_HOSTS`
changes the list (empty means the default). A worker on this machine's IP blocks nothing. The relay lives in the worker
image: after editing `worker/proxy-relay.py`, `bin/admin build` (running workers keep the old relay until they are
recreated).

## The autopilot (`admin run N`)

Instead of Claude deciding every step (a 5–30 s turn each), a fast, cheap model behind OpenRouter proposes the next
step (about 1.5 s per decision at the median, 4 s for the slowest tenth), and the **code** decides what is allowed and runs it through the same executors as `admin read`
and `admin jev`:
- only the task's sites (`--sites`, saved on the task), and links actually seen; landing elsewhere stops the run;
- nothing irreversible: such a goal becomes `a_valider`, and a step that clicked "Publish" anyway stops the run;
- read-only by default (`--mode act` to prepare an action);
- budgets, loop detection, and the task status re-read every turn;
- per-site pacing across calls and workers.

Statistics (median, mean...) are computed by the code from the values the model lists. The result is only
**proposed** (`a_verifier`, with its sources): Claude verifies it, then sets `termine`. The exit
code says what happened: 0 proposed, 3 a human must act, 2 handed back to Claude, 1 error. It needs
`OPENROUTER_API_KEY` (env, `.env` or `~/.bashrc`). `BRAIN_MODELS` or `config.toml` picks the models ([`engines.md`](engines.md)); there
is no built-in one. `admin brain check` says whether they answer;
`admin brain exam` scores them on the production prompt, in 10 cases, and costs a few cents.
Page text goes to OpenRouter and the pinned provider (`docs/policy.md`). Offline tests:
`uv run --project browsie pytest`.
Before a push, `tools/test-fresh` runs them as an instance does before adopting a commit (fresh copy, no `.env`, empty
HOME); `git config core.hooksPath .githooks` makes every push do it (a failing commit would block every instance's
updates: agents privés refused all of them on 2026-10-09 for a test that leaned on this machine's `.env`).

## Status lifecycle

`en_attente` → `en_cours` → `termine` | `echec` | `annulee`, with three human hand-offs that carry a
browser link: `login`, `captcha`, `2fa`, and `a_valider` (the agent prepared everything, the final
click is yours: approve it from the list, or make it on the page). `a_verifier`: the autopilot proposed a result that Claude (or you) checks. `termine` means
**verified**, not "the agent said done": `admin task set N termine` is refused while the task has no result (`admin
task result` first), except on a `--quiet` test task; a test ends `termine` with the result « essai », never `annulee`.

## Creating accounts (built, phase by phase)

The harness reads pages and acts on accounts it already has. Creating one needs three pipes: a mailbox it can read,
the SMS of the phone, and a pool of phone numbers for the sites that reject the first ones.

**Phase 1, the mailbox, is in place.** A Cloudflare domain with Email Routing on catch-all gives every identity an
address it invents, and the mail arrives in the main mailbox. `bin/mail-code` and `mail.py` read it with IMAP (stdlib,
an app password): the code is pulled by a regex per site, the body is never printed and never goes to a model, and
`mail_seen` remembers each message a code was read from, so a code is never read twice:

```
bin/mail-code --to studio-4821@example.com --minutes 10 --site x.com   # {"ok": true, "code": "4821", ...}
bin/mail-code --domains              # what each alias domain got through, per site
bin/mail-code --seen                 # the last codes read, and which task used them
```

`admin account new IDENTITY SITE` records the account before it is created: an alias on `MAIL_ALIAS_DOMAIN`, a
generated 16-character password kept in `data/credentials.json` (chmod 600, the DB stores only a hash), and the
guard rails that keep a fleet from looking like a farm — one account per identity per site ever, at most
`ACCOUNTS_PER_DAY` (3) creations on a site machine-wide, at most `ALIASES_PER_DAY` (5) new aliases on a domain, and
a domain a site flagged (`mail_rep`) is not used again. `admin account otp SITE IDENTITY` reads the code, and
`admin account verify` marks the account seen. The final « Create account » click stays with a human
by default (`docs/policy.md`).

The SMS pipe is live too: both phones (Pixel and phone) run SMS Forwarder, which POSTs every SMS, HMAC-signed, to
`sms-relais` on the machine (`http://127.0.0.1:8470/sms?device=a16`), which mails it to the mailbox with the subject
`SMS from <number>: …`. `bin/mail-code --sms` reads those, and `admin mail test` says whether the relay answers:

```
bin/mail-code --sms --minutes 20                        # the last SMS the phone forwarded
```

Still to build: `admin otp` wired into the task flow (phase 4), and the pool of numbers (phase 5 — nothing is bought
without asking). The account helpers are opt-in (SIGNUP=1).

## Several instances, one engine

This repo is the engine and its own instance. Another project runs its own instance (own back-office, profiles,
workers, reconciler) without copying the code: `vendor/browsie` as a git submodule, a `bin/admin` wrapper
that sets `BROWSIE_HOME` to the project, and an `instance.env` with its ports and unit name (`docs/deploy.md`;
`my-project` is the reference). Site pauses and per-site pacing are shared by every instance on the machine
(`~/.local/share/browsie/shared.db`): they all leave through one IP.

## Make it portable

Everything is a container + a compose file: `compose.yaml` (back-office) and the generated
`compose.workers.yaml` (one service + one volume per identity). To move to another PC or a cloud VM:
clone the repo, `admin start` (it makes the password), then paste the keys in the back-office's « Settings » tab (Telegram bot, OpenRouter, TypeSafe, the proxy provider, links; the host writes them into `.env`, `BACKOFFICE_PASSWORD` excepted), or copy `.env` first; then `admin profile export <name>` here and `admin profile import <name> --file …` there (or copy `profiles/<name>/`), and expose Neko over a private network. Ports are bound to `127.0.0.1` on purpose:
publish them with `tailscale serve` or a reverse proxy, never raw. See `docs/deploy.md`.

## Layout

| Path | What |
|---|---|
| `worker/` | Containerfile: Neko (Chromium streamed over WebRTC) + CDP forward |
| `browsie/` | `depth` (a task's level), `db` (state), `orchestrator` (a task in one sentence: read, checked, created on « Create »), `service` (operations), `human` (what a human does on a waiting task, from every place), `runtime` (driver: how a worker runs), `reconciler` (desired -> actual), `launcher` (« Run with »: one harness per family on a task — Claude Code for Anthropic, opencode for OpenRouter/Opencode, pi for local), `egress` (which way a task leaves), `cli`, `app` (back-office), `autopilot` + `brain` + `brain_exam` (`admin run`) |
| `browsie/browsie/static/` | the back-office page's shared module and styles (`ui.js`, `ui.css`), its fonts (`vendor/fonts/`) |
| `browsie/tests/` | offline tests (`uv run --project browsie pytest`) |
| `bin/browser-attach` | runs a jev goal on a running worker, or reads pages without a model (`--read`); attach only, never launches or kills it |
| `bin/admin` | CLI wrapper |
| `.claude/skills/browsie/` | teaches an agent (Claude Code, Codex, Gemini CLI, Antigravity, opencode, pi) the workflow and its rules; `.agents/skills` links to it; `admin skill install` makes it global |
| `docs/` | `policy.md` (Anthropic terms), `deploy.md` (this PC, other PCs, cloud) |

## Known limits

- `needs` (login/captcha/2fa) comes from the page DOM (a password field a person can use: laid in the page, wherever the window is (below the fold, scrolled out of it by `--scroll`, under the fold of a small inner scroller or modal, the page's own scroller included), under a consent banner that stayed up included, but not parked outside the page (a `position: fixed` panel above the window, a drawer off to the side, a box placed by position (`absolute`) more than a window past the end of the page's flow, such as `top: 9999px`), folded to `max-height: 0` (in the window too), clipped, a 1 px decoy, transparent or covered by another layer, so the hidden login panel of a public shop is no wall; captcha iframe including DataDome, login/challenge URL; a DataDome `t=bv` iframe means a ban), with the text visible on screen as a fallback (never the full page text: footers mention "verification code"). A captcha signal is looked at again for up to 20 s (`CHALLENGE_WAIT_S`) before the hand-off: anti-bot checks such as DataDome's "Vérification de l'appareil" clear by themselves, then show the real page. It is a hint: the agent still looks and decides. A consent banner that `refuse_consent` could not refuse is looked through when its id or class names a consent layer (`CONSENT_LAYER` in `bin/browser-attach`) or when it is a dialog (`role=dialog`, `aria-modal`, `<dialog>`) that talks about cookies; any other (a plain layer with no name and no dialog role) still hides the form under it: no `login` until it is gone. On a hand-off the page stays open and in front so the browser link lands on it.
- No typing without a text model (`TEXT_MODEL_API_KEY`): read/click goals work; posting text stops at `a_valider` for you to paste.
- Cookie banners are refused, never accepted: after each page load `browser-attach` clicks a refuse button ("Tout refuser",
  "Continuer sans accepter", "Doorgaan zonder te accepteren"...) inside a consent banner or a consent provider's iframe
  (Sourcepoint, which jev cannot see into). A read records it as `consent`, a step as `consent` in its JSON.
- The agent cannot pass a captcha or type a password: that is the human hand-off, by design.
- Every worker shares this machine's IP (except on a `--proxy` profile): a site that bans one test bans every identity. Never probe a site with the
  global `jev`; one try from a worker.
- Real accounts should not live on a machine behind a tethered/mobile connection: their IP reputation is
  poor and the link drops. Use a wired residential line or a dedicated host.

## How profile management is split (why it is modular)

`back-office / CLI  --writes desired state-->  state.db  <--reads--  reconciler (host)  --drives-->  runtime driver  -->  containers`

Only the reconciler can touch containers; the back-office container has no engine access. A new place to run
workers (a cloud VM, a managed container service) is a new class in `runtime.py`, chosen per profile by its
`driver` column; the UI, CLI and reconciler do not change.
