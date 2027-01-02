# Policy: what this system may and may not do

This project drives a real browser with your own logins on your own machine. What follows is what the code does and
what it refuses to do; site terms and local law remain your responsibility.

1. **You choose the engines and the accounts.** The CLI runs from your terminal. “Run with” in the back-office asks
   the reconciler to start a coding agent on one task with your own configuration (Claude Code on your own login,
   opencode with your OpenRouter/Opencode key, pi against a local model). Claude Code runs are limited to `bin/admin`,
   except with the “My Claude” switch: that run has full access to your machine, with your skills, MCP servers and
   keys, while it reads untrusted pages, and could change any setting, rule 2's included. Off by default, chosen task by task. This project never reads or stores Claude
   credentials or tokens; it never starts `claude` itself except through the launcher the user requested.
2. **A final click stays with a human by default.** `admin click` refuses a final Post / Send / Buy / Delete word unless you type
   it yourself at the terminal; a launched run stops at `a_valider` for you to click. The model that picks the clicks (`admin jev`)
   stops before that button too in a launched run. Both judge a button by its words and by what it does (a text written beside it, a form, Enter in a message box): a guardrail, not a sandbox.
   “Approve and post” is that same human click, given from the list or from Telegram: Browsie shows the text, the pictures and the button, and
   your tap lets it press that button once, only if the page still says what you read. No `admin` command approves, and
   `admin` is all a launched run has, “My Claude” excepted. That one, or an agent you run yourself with full access to this machine,
   could reach the back-office or its database, as it could reach the site: this rule does not hold against them.
   **“Finish without asking”** (off by default) turns this rule off for one task: it then publishes, sends, buys and deletes what
   you asked for, with your logged-in accounts. Choose it in the + menu of the request box, in the task, or on a schedule. A page that
   tricks the agent can then act in your name, and some actions cannot be undone. Turning it on is your call; turning it off reaches a
   run under way at its next command. The same switch in Settings (`BYPASS_APPROVALS=1`) is only what a new task starts with: each
   task and schedule keeps its own choice. A launched run cannot turn it on for itself (rule 1’s “My Claude”, with full access to the machine, aside), and words in a request never do.
   **An AI you connect yourself** (`bin/admin mcp`) is held like a launched run inside Browsie: its own tasks only, no tool that approves, and
   the switch above only if you turned on “Let it finish without asking” for it (`MCP_FINISH=1`). What its app lets it do outside Browsie is that app's rule.
   **No task's browser opens Browsie itself**: an AI there could approve its own click. The commands and Chrome both refuse its address.
3. **Human steps stop and notify.** A login, captcha, 2FA code or blocked page pauses the step: you take over through
   the take-over page (login/captcha/2FA) or decide Skip. Browsie has no captcha solver: it waits a
   few seconds for a check that passes on its own, then hands over to you. Cookies from a hand-off you did may be
   copied back to the profile, as those of a login the AI did with the credentials you gave it; cookies from a step you skipped are not. A session the site renewed during a task goes back
   too, only for sites the profile is already signed in to.
4. **Data leaves the machine only where you configured it.** The autopilot (`admin run`) sends the task goal and the
   text of the pages it read (including logged-in pages) to the model provider you configured. `admin read` sends
   nothing to an LLM: it only loads the pages through the browser. The take-over page's translator sends the visible
   text of the tab you hold to the translation model, only while you hold it; the agent's reads always see the
   original page. Files you add to a task stay on this machine; the AI that runs it opens the pictures, PDFs and texts among them, so
   their content goes to its provider, and the model that reads your request gets their names only. An AI you connect with `bin/admin mcp` receives the text
   of the pages it reads and the pictures of the page it asks for, and can take files only from the folders named in Settings. The AI included
   (only after you press its button; `BROWSIE_PLUS_URL=` in `.env` takes the button away) sends the same task and page text through Browsie's server and OpenRouter to
   model providers that keep nothing (`zdr`), TypeSafe's Jev for the clicks among them; that server stores the amount used, never the content, and a scrambled trace of the IP address for two days at most, to limit the free tries and the guesses of a recovery key. `TYPESAFE_API_KEY` (Jev) sends page elements to TypeSafe for the click decision unless you pick
   another decision model. A local model keeps the content on your machine
   when every one of these uses is local. Outside services also see this machine's (or the proxy's) public IP address, with
   no page content: api.ipify.org for the address and, with `STEALTH=1`, ipinfo.io or ipwho.is for the time zone.
   « Watch live » keeps, on this machine only, what the ball needs: the kind of each gesture, the site and the position on
   the page. Never the text typed nor the full address; the file is deleted an hour after the last gesture.
5. **Optional modules are off by default.**
   - `STEALTH=1` turns on human-like gestures and pacing, per-profile screen/cores and exit-IP time zone, phone
     browser emulation in the take-over page, and IP rotation on refused pages. Off, the engine sends plain CDP
     input, uses one screen and this PC's time zone, gives the take-over touch input without claiming a phone
     identity, and loads a refused page once.
   - `SIGNUP=1` turns on the account-creation helpers (alias addresses, generated passwords, mailbox code reading).
     Off, `admin account new` refuses. Nothing sends mail, and the final click stays with you unless
     the task finishes without asking.
   - A residential proxy is used only when you configure `PROXY_*`, for public pages, in a blank browser. The cookies of
     your accounts never go through it, and what is done with an account stays on your own connection.
6. **Do not use it to** mass-create accounts, post or engage at scale, bypass a site's access control after it
   refused you, or automate a site whose terms you have not checked. Stealth mode retries a refused page
   from another IP: turn it on only where automated access is allowed.

Template text and the project's own rules may change over time; when in doubt about a provider's terms, check the
provider's current documentation.
