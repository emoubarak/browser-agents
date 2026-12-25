<p align="center">
  <img src="docs/assets/hero.png" alt="browser-agents: your AI, with its own browser" width="100%">
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-3a9bff"></a>
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-3a9bff">
  <img alt="Chromium + Neko" src="https://img.shields.io/badge/browser-Chromium%20%2B%20Neko-7c5cff">
  <a href="https://github.com/emoubarak/browser-agents/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/emoubarak/browser-agents/actions/workflows/tests.yml/badge.svg"></a>
  <a href="#use"><img alt="Works with Claude Code, Codex, Gemini CLI, Antigravity, opencode, pi" src="https://img.shields.io/badge/agents-Claude%20Code%20%C2%B7%20Codex%20%C2%B7%20Gemini%20CLI%20%C2%B7%20Antigravity%20%C2%B7%20opencode%20%C2%B7%20pi-30d158"></a>
</p>

**Your AI works on your logged-in sites, and hands you the page when a human is needed.**

- **Sign in once.** Each profile keeps its logins from one task to the next.
- **Take over from your phone.** A login, captcha, 2FA code or blocked page pauses the task and notifies you.
- **You keep the last click.** The agent stops before Post, Send, Buy or Delete.

<p align="center">
<a href="#install">Install</a> · <a href="#use">Any agent</a> · <a href="#how-it-works">How it works</a> · <a href="#the-back-office">Back-office</a> · <a href="#built-in-guardrails">Guardrails</a> · <a href="#docs">Docs</a>
</p>

---

## Install

Requirements: Linux, [`uv`](https://docs.astral.sh/uv/), and `podman` (+ `podman-compose`) **or** Docker with the compose plugin. No model is built in: you name an engine (any OpenAI-compatible endpoint or command line program), for everything or per use ([`docs/engines.md`](docs/engines.md)). jev's default choice in the back-office, TypeSafe's Jev, needs `TYPESAFE_API_KEY`. `admin read` needs no key. Optional: a local model server (llama-swap), and the agent of your choice.

```bash
git clone https://github.com/emoubarak/browser-agents.git
cd browser-agents
cp .env.example .env            # fill secrets (gitignored, chmod 600): BACKOFFICE_PASSWORD, keys...
bin/admin install --enable      # once: config.toml and the reconciler, a systemd user service
bin/admin profile add work      # or create it in the back-office; prints the browser's link
# open that link (http://127.0.0.1:6301/...) and sign in to the profile's accounts by hand: once, the profile keeps them
bin/admin serve                 # back-office on http://127.0.0.1:8090
bin/admin task add work "Read the 12 newest listings on example.com" --sites example.com
bin/admin run 1 --sites example.com   # autopilot: the model picks the clicks; stops on a human step
```

Expose the back-office, the phone page and the Neko/WebRTC ports to your phone with `tailscale serve` (or a reverse proxy), never on a public interface: anyone who reaches a worker controls its logged-in browser. `docs/deploy.md` has the port ranges, Tailscale tips, several-instances setup and backups.

## The 20-second demo

![browser-agents demo: create a task, hand over a login on your phone, get the result](docs/assets/demo.gif)

Type a task, watch the agent work, sign in on your phone when it asks, collect the result. The browser keeps its logins for the next time.

## Use

It works from any agent that runs shell commands, and by hand: `bin/admin --help` lists every verb. `install`, `uninstall`,
`doctor [--json]`, `config [--path]`, `status [--json]` and `serve` cover the setup.

The skill in `.claude/skills/browser-agents/` teaches an agent the loop: start the autopilot, check its result, hand a login to you, finish the task. It follows the open [Agent Skills](https://agentskills.io) format, so one copy serves every harness.

```bash
bin/admin skill install    # once: the skill for every agent of this user, and a `browser-agents` command for any folder
```

It links the skill into `~/.claude/skills/` and `~/.agents/skills/` and writes `~/.local/bin/browser-agents`, which runs this checkout's `bin/admin`. `bin/admin skill status` shows what is there; `uninstall` removes only what it wrote. Then, in any project, ask your agent "do task 1" or "read the 12 newest listings on example.com with browser-agents".

| Agent | Finds the skill in | **Run with** in the back-office |
|---|---|---|
| Claude Code | `~/.claude/skills/`, `.claude/skills/` | yes (sandboxed: `bin/admin` only) |
| opencode | `~/.claude/skills/`, `~/.agents/skills/` | yes, OpenRouter or opencode models |
| pi | `~/.agents/skills/` | yes, on your local model |
| Antigravity | `~/.agents/skills/`, `.agents/skills/` | yes |
| Codex | `~/.agents/skills/`, `.agents/skills/` | no: drive it from the terminal |
| Gemini CLI | `~/.agents/skills/`, `.agents/skills/` | no: drive it from the terminal |

Inside this folder no install is needed: every harness above reads `.claude/skills/` or `.agents/skills/` here. Another agent without skills support can read [`SKILL.md`](.claude/skills/browser-agents/SKILL.md) as its instructions: everything goes through `bin/admin`.

## Why another browser agent?

Most automation loses the session, or gets stuck the moment a site asks for a human. browser-agents is built around **one identity, one persistent browser** and treats **the human as part of the loop**:

- **Real profiles, real logins.** Each profile is a folder in `profiles/<name>/` with its own cookies, history and screen. Sign in once by hand; every task runs in a throwaway copy and writes renewed sessions back.
- **Human take-over that actually works on a phone.** A login, captcha, 2FA code, blocked page, final click or result to approve pauses the task. Telegram, ntfy or the back-office notifies you; the take-over page gives you the task's tab, a **Done** / **Skip** / **Hand back to the AI** button and a live view of the browser.
- **It never presses the final button alone.** Post, Send, Buy, Delete: the agent stops at the draft and you click. A result left to check waits for you: **Approve the result**, or **Hand back to the AI**.
- **Your agent, your models.** Any coding agent that runs shell commands drives it through one skill: Claude Code, Codex, Gemini CLI, Antigravity, opencode, pi. The back-office's **Run with** starts Claude Code, opencode, pi (local model) or Antigravity on a task for you, and the built-in autopilot (`admin run`) needs no agent at all. Page reads need no model either: `admin read` collects text and links with the same guard rails.
- **You can see everything.** A local back-office shows every task, each step, its screenshot, duration and cost. Never a black box.
- **Built for research at scale.** Reading marketplaces, directories or price lists happens in blank browsers on residential exit IPs, in parallel, while your logged-in profiles stay on your own connection. See [Research at scale](#research-at-scale-residential-proxy--parallel-reads).
- **Runs on your PC.** Everything is rootless podman (or Docker) on `127.0.0.1`; optional Tailscale for your phone. No hosted service to run your browsers; the models are your choice, hosted or local (see Requirements).

## How it works

![browser-agents architecture: your agent drives bin/admin, the reconciler starts workers, a human step pauses the loop](docs/assets/flow.png)

1. **Your agent or the back-office** asks for a task: goal, profile, level, optional sites.
2. **`bin/admin`** records it in SQLite. The reconciler on your PC starts a worker for it: a Chromium streamed by Neko over WebRTC, reachable by CDP.
3. **`jev` / `admin read`** drive the page: a model picks each click, or plain reads skip the model. Jev is [jev-ultrafast](https://github.com/browser-use/jev-ultrafast) by Browser Use, pinned in `bin/browser-attach`.
4. **A human step stops the loop.** You finish the page from your phone or PC; **Done** resumes the same task from where it stopped, **Skip** leaves that site out, **Hand back to the AI** adds an instruction.
5. **The result comes back** in the task: text, typed output, files, screenshots, cost.


## Research at scale: residential proxy + parallel reads

![Residential proxy and parallel reads: one task fans out over residential exit IPs in blank browser contexts](docs/assets/proxy.png)

Reading 50 marketplace pages from one IP is how accounts get flagged and how a run takes ten minutes. browser-agents splits the read across many residential exits:

- **One task, many exit IPs.** On the proxy, a read spreads pages over separate browser contexts (50 by default, one per residential IP): 50 pages on 50 distinct IPs in 16 seconds, measured on `books.toscrape.com`. Contexts are tabs in one Chrome, not extra containers.
- **Blank browsers, no identity.** Proxied reads carry none of your cookies. A task about your account stays at home in a copy of the logged-in profile; a site you have an account on is scouted first, and a page that asks to log in switches the task home by itself.
- **Learned per exit, page by page.** Refused on this PC's IP: read on the proxy. Refused on residential IPs: read at home. Refused by both: stop, no retry loop. A monthly budget (`PROXY_BUDGET_GB`) caps the bill.
- **Pacing shared machine-wide.** Refused sites pause, reads keep a human pace, and the opt-in stealth mode (`STEALTH=1`, off by default) retries a refused page on up to 3 new residential IPs.
- **No model needed to read.** `admin read` collects text, links, card text, page data and images, archived to disk (`--out`), ready for your own analysis.

### Recommended residential proxy

Any HTTP proxy works (`PROXY_HOST`, `PROXY_USER`, `PROXY_PASS`). We use and recommend **[DataImpulse](https://dataimpulse.com/?aff=018a90aa-687f-45b1-ae8c-bf3431feb22b&utm_source=browser-agents)**: $1/GB pay-as-you-go, no subscription, 90M+ IPs in 195 countries, sticky sessions, and a gateway that works with the configuration above.

**[Get your DataImpulse proxy](https://dataimpulse.com/?aff=018a90aa-687f-45b1-ae8c-bf3431feb22b&utm_source=browser-agents-get)** · setup steps in [`docs/proxy.md`](docs/proxy.md)

*Affiliate link: signing up through it supports the project at no extra cost to you. Any proxy provider works.*

## The back-office

![browser-agents back-office: profiles, tasks needing you, running tasks, results](docs/assets/backoffice.png)
<sub>Illustration of the Tasks tab with sample data.</sub>

`bin/admin serve` opens on `http://127.0.0.1:8090`: **Profiles** (`#profiles`), **Tasks** (`#tasks`) and **Settings** (`#settings`). It shows what needs you first (with **Take over**, **Log back in**, **Lift pause**), every task's timeline, **Full result**, **Task details**, schedules, account health per profile, and the state of the machine. A sleeping profile wakes through `/wake/<name>`. On a phone it installs as a web app.

## Configuration

- `.env` at the instance's root (`chmod 600`, gitignored): secrets and settings, commented in `.env.example`.
- `config.toml`: your engines ([`docs/engines.md`](docs/engines.md)).
- `instance.env`, `BROWSER_AGENTS_HOME`: a second instance of the same engine ([`docs/deploy.md`](docs/deploy.md)).

`bin/admin config` shows what is in force, without any secret value.

## Optional modules (off by default)

- **Stealth mode (`STEALTH=1`)**: human-like gestures and pacing, a screen and core count per profile, the exit IP's time zone, phone browser emulation in the take-over page and IP rotation on refused pages. Off by default: plain input, one screen, this PC's time zone.
- **Account creation helpers (`SIGNUP=1`)**: mailbox code reading and alias addresses for `admin account new`. Off by default; the final "Create account" click always stays with a human.
- **Residential proxy (`PROXY_*`)**: pages read without an account can leave through your proxy. A task with an account stays on your own connection unless you ask otherwise.

Turn them on only where automated access is allowed. Read [`docs/policy.md`](docs/policy.md) before automating a site.

## How it compares

| Project | What it is | Pick it when |
|---|---|---|
| [Browser Use](https://github.com/browser-use/browser-use) | an open-source browser agent (the model writes Python over CDP), a CLI with a skill for coding agents, and a hosted cloud with stealth browsers and profiles | you want one agent to do a task in a browser, locally or in their cloud |
| [Stagehand](https://github.com/browserbase/stagehand) | a TypeScript SDK (`act`, `observe`, `extract`) with sessions kept in a user data folder, and Browserbase's cloud | you write the automation in your own code |
| [Playwright MCP](https://github.com/microsoft/playwright-mcp) | Playwright's accessibility tree exposed to an agent over MCP (or its CLI and skills) | an agent needs a browser inside a chat or a test |
| **browser-agents** | a self-hosted layer around persistent profiles: a task queue and back-office, the live page handed to your phone for a login, captcha or final click, per-site pacing, parallel reads on residential IPs | tasks come back every day on your own accounts, and a person stays in the loop |

browser-agents uses Browser Use's [jev-ultrafast](https://github.com/browser-use/jev-ultrafast) for its clicks.

## Built-in guardrails

- One identity, one persistent profile. Tasks run on throwaway copies; cookies go back only from a hand-off you did, add or extend only, never delete.
- A final click stays with you. A launched run stops at `a_valider`; `admin click` refuses Post / Send / Buy / Delete unless you type the flag at the terminal.
- Cookie banners are refused, never accepted.
- Site refusals pause that site instead of hammering it; a blocked page becomes a human step.
- `admin doctor` audits secrets permissions, services, workers, ports, disk and leaks.

## Scope

It owns the persistent browser profiles, the task queue and its back-office, the hand-over to a human, and the reads and
clicks on those browsers. It does not pick a model or an agent for you, press a final button on its own, solve your
logins, create accounts unless you turn that on, or publish its ports beyond `127.0.0.1`.

## Data sources

| Source | How | Why |
|---|---|---|
| The sites of a task | a browser (Chromium in a container) | the tasks happen on logged-in pages that have no suitable API |
| Models | your endpoint or program; OpenRouter's API and model list when you use it | the autopilot, translation, images |
| Click decisions (jev) | TypeSafe's API or the model you set | [jev-ultrafast](https://github.com/browser-use/jev-ultrafast) |
| Phone notifications | Telegram Bot API, ntfy | official APIs |
| Codes for account creation (off by default) | IMAP on your mailbox | standard protocol, read by a regex |
| Exit IP and time zone (stealth mode, proxy) | ipify, ipwho.is, ipinfo.io | public APIs |
| Chrome's stable version | Google's download server | to say when the worker image is old |

Where a site's official API covers your need, use it instead of a browser. Automating a site with your account can break its
terms and get the account restricted or banned: see [docs/policy.md](docs/policy.md).

## Works with

Each is optional. Without it, the rest works.

- Claude Code, opencode, pi, Antigravity, or your own agent: **Run with**. Without one, use the autopilot or drive `bin/admin` yourself.
- A local model server (llama-swap or any OpenAI-compatible one), if present: the autopilot, translation and pi run on your machine.
- `egpu` (a GPU arbiter), if present: a local run waits for the card. Without it, it starts at once.
- `limite-claude` (a usage-limit reader), if present: a run stopped by a subscription limit restarts after the reset. Without it, it ends in error.
- Tailscale, if present: the take-over page on your phone.

## Tests

```bash
cd browser_agents && uv run pytest -q
```

Offline: no browser, no network, no container.

## Limits

Linux only, with rootless podman or Docker. One machine means one IP for every identity. Sites change their pages and
their rules; [`docs/policy.md`](docs/policy.md) says what the tool refuses to do.

## Docs

- [`docs/policy.md`](docs/policy.md): what the system may and may not do, and where data goes.
- [`docs/engines.md`](docs/engines.md): naming your model or your agent.
- [`docs/deploy.md`](docs/deploy.md): ports, Tailscale, another machine, several instances, backups.
- [`docs/operations.md`](docs/operations.md): the detailed reference for every command and behaviour.
- [`docs/engineering-notes.md`](docs/engineering-notes.md): four bugs, from symptom to measured cause, fix and test.
- [`docs/index.html`](docs/index.html): the visual documentation, served in the back-office at `/docs`.

## License

MIT. See [`LICENSE`](LICENSE) and [`NOTICE.md`](NOTICE.md) for third-party components (jev-ultrafast, Neko, Google Chrome, Inter, Python packages).
