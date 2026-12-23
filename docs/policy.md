# Policy: what this system may and may not do

This project drives a real browser with your own logins on your own machine. What follows is what the code does and
what it refuses to do; site terms and local law remain your responsibility.

1. **You choose the engines and the accounts.** The CLI runs from your terminal. “Run with” in the back-office asks
   the reconciler to start a coding agent on one task with your own configuration (Claude Code on your own login,
   opencode with your OpenRouter/Opencode key, pi against a local model). This project never reads or stores Claude
   credentials or tokens; it never starts `claude` itself except through the launcher the user requested.
2. **A final click stays with a human.** `admin click` refuses a final Post / Send / Buy / Delete word unless you type
   it yourself at the terminal; a launched run never presses one and stops at `a_valider` for you to click.
3. **Human steps stop and notify.** A login, captcha, 2FA code or blocked page pauses the step: you take over through
   the take-over page (login/captcha/2FA) or decide Skip. Cookies from a hand-off you did may be copied back to the
   profile; cookies from a step you skipped are not.
4. **Data leaves the machine only where you configured it.** The autopilot (`admin run`) sends the task goal and the
   text of the pages it read (including logged-in pages) to the model provider you configured. `admin read` sends
   nothing to an LLM: it only loads the pages through the browser. The take-over page's translator sends the visible
   text of the tab you hold to the translation model, only while you hold it; the agent's reads always see the
   original page. `TYPESAFE_API_KEY` (Jev) sends page elements to TypeSafe for the click decision unless you pick
   another decision model. A local model keeps the content on your machine.
5. **Optional modules are off by default.**
   - `STEALTH=1` turns on human-like gestures and pacing, per-profile screen/cores and exit-IP time zone, phone
     browser emulation in the take-over page, and IP rotation on refused pages. Off, the engine sends plain CDP
     input, uses one screen and this PC's time zone, gives the take-over touch input without claiming a phone
     identity, and loads a refused page once.
   - `SIGNUP=1` turns on the account-creation helpers (alias addresses, generated passwords, mailbox code reading).
     Off, `admin account new` refuses. Nothing sends mail or creates an account on its own: the final click stays
     with you.
   - A residential proxy is used only when you configure `PROXY_*`; a task with an account stays on your own
     connection unless you explicitly ask for the proxy.
6. **Do not use it to** mass-create accounts, post or engage at scale, bypass a site's access control after it
   refused you, or automate a site whose terms you have not checked. Turn stealth mode on only where automated access
   is allowed.

Template text and the project's own rules may change over time; when in doubt about a provider's terms, check the
provider's current documentation.
