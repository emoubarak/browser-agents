<p align="center">
  <img src="docs/assets/hero.png" alt="Browsie - Persistent logged-in browsers for any AI agent: 3D Browsie orbs connected to isolated browser windows and 1-tap phone takeover" width="100%">
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-3a9bff"></a>
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-3a9bff">
  <img alt="Chromium + Neko" src="https://img.shields.io/badge/browser-Chromium%20%2B%20Neko-7c5cff">
  <a href="https://github.com/mahdidaemon/browsie/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/mahdidaemon/browsie/actions/workflows/tests.yml/badge.svg"></a>
  <a href="#use"><img alt="Works with any CLI coding agent or OpenAI-compatible API" src="https://img.shields.io/badge/agents-any%20CLI%20%C2%B7%20OpenAI%20API-30d158"></a>
</p>

**Give any AI agent its own logged-in browsers, and take over from your phone whenever a site asks for a human.**

- **Sign in once, stay signed in.** Each agent owns a persistent Chromium profile on your machine. Tasks run on throwaway copies, and renewed cookies write back after a human hand-off (or on every run when `write-back` is set to `always`).
- **Take over from your phone in one tap.** A login, captcha, 2FA code, or blocked page pauses the run and alerts you via Telegram, ntfy, or the web app.
- **You keep the last click.** The agent is told to stop at the draft before Post, Send, Buy, or Delete, backed by word-list checks ([limits](#built-in-guardrails)).

<p align="center">
  <a href="#demo">Demo</a> · <a href="#the-back-office">Features</a> · <a href="#how-it-works">How it works</a> · <a href="#install">Install</a> · <a href="#use">Any agent</a> · <a href="#how-it-compares">Compare</a> · <a href="#built-in-guardrails">Guardrails</a> · <a href="#docs">Docs</a>
</p>

---

## Demo

<p align="center">
  <img src="docs/assets/demo.gif" alt="Browsie walkthrough: start a task on a logged-in profile, review the paused draft, confirm the final click, and view Settings" width="860">
  <br><sub>Real back-office capture with sample tasks: create a thread, pause before Post, mark it done, and view cascading Harness, Provider, and Model settings.</sub>
</p>

Most browser automation breaks the moment a session expires or a site asks for a human. Browsie runs persistent, isolated Chromium profiles on your own hardware and treats human hand-off as a first-class step instead of a crash.

## The back-office

`bin/admin serve` starts the local web app on `http://127.0.0.1:8090` (installable as a web app on your phone). Tasks waiting on you stay on top in Inbox, while each run keeps a chronological thread with collapsed steps, live status, duration, and cost.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/backoffice-phone.png">
    <img src="docs/assets/backoffice.png" alt="Browsie back-office showing a multi-turn billing task thread on desktop" width="860">
  </picture>
</p>

When a run hits a login, captcha, 2FA prompt, or final button, tap **Take over** in the back-office (or open `/wake/<name>` to wake a profile browser) to control the live tab from your phone with **Task details**, **Done**, **Skip** (`Skip this step`), or **Hand back to the AI**. Expired sessions and blocked sites also expose **Log back in** in the back-office, plus **Full result** and **Lift pause** in Telegram alerts.

### Any harness, any provider, any model

Configure models and CLI agents visually in **Settings** (`#settings`) using the cascading **Harness -> Provider -> Model** picker, or edit `config.toml` directly. Browsie imposes no single AI vendor: mix OpenCode, Claude Code, Antigravity, Pi (local models via llama-swap), any OpenAI-compatible HTTP endpoint, or a custom CLI command, and pick your click-decision model (`Jev`, OpenRouter, or your own endpoint).

<p align="center">
  <img src="docs/assets/settings-engines.png" alt="Browsie Settings screen with cascading Harness, Provider, and Model selectors and click-decision model configuration" width="860">
</p>

### Isolated persistent agents

Each profile (`#profiles`) lives in its own folder under `profiles/<name>/` with separate cookies, browser state, tags, site list, and avatar. Wake an agent on demand, schedule recurring runs, or keep it asleep until the next task arrives.

<p align="center">
  <img src="docs/assets/all-agents.png" alt="Browsie All agents grid showing six isolated browser agents with live active, waiting, and asleep states" width="860">
</p>

## How it works

```mermaid
flowchart LR
  A["You or any AI agent"] --> B["Browsie queue & reconciler"] --> C["Isolated Chromium copy (Neko + CDP)"] --> D["Result in thread or phone takeover"]
```

1. **Queue a task** from the back-office (`#tasks`), the CLI (`bin/admin task add`), or any coding agent.
2. **A local reconciler starts a worker**: rootless podman or Docker launches a throwaway copy of that profile's Chromium container, streamed via Neko and driven over CDP.
3. **Click or read**: the configured click model ([jev-ultrafast](https://github.com/browser-use/jev-ultrafast), pinned in `bin/browser-attach`) picks each UI action, while plain page reads (`admin read`) use no model at all.
4. **Pause on human steps, return artifacts**: logins, captchas, and (by default) final clicks pause for **Take over** on your phone or PC; text, files, screenshots, and costs land in the task thread.

## Install

Requirements: Linux, [`uv`](https://docs.astral.sh/uv/), and `podman` (+ `podman-compose`) **or** Docker with the compose plugin. No model is bundled: pick any OpenAI-compatible API, local server (such as llama-swap or Ollama), or CLI agent in **Settings** or `config.toml` ([`docs/engines.md`](docs/engines.md)). Plain reads (`admin read`) need no model. The default click model, Jev, needs a `TYPESAFE_API_KEY` in your environment; any other model can take its place.

```bash
git clone https://github.com/mahdidaemon/browsie.git
cd browsie
cp .env.example .env            # secrets (gitignored, chmod 600): BACKOFFICE_PASSWORD, API keys
bin/admin install --enable      # once: creates config.toml and enables the user reconciler
bin/admin profile add work      # creates a profile and prints its live browser link to sign in once
bin/admin serve                 # opens the back-office on http://127.0.0.1:8090
```

Once signed in and configured (via `#settings` or `bin/admin config --path`), queue and run your first task:

```bash
bin/admin task add work "Read the 12 newest listings on example.com" --sites example.com
bin/admin run 1 --sites example.com   # autopilot: picks clicks and stops on any human step
```

Expose the back-office, the take-over page, and the Neko/WebRTC ports to your phone over `tailscale serve` (or a private reverse proxy), never on a public interface: anyone who reaches a worker controls its logged-in browser. See [`docs/deploy.md`](docs/deploy.md) for port ranges, Tailscale setup, multiple instances, and backups.

## Use

Drive Browsie from the back-office, from any terminal (`bin/admin --help`), or from any coding agent that runs shell commands. Standard management verbs (`install`, `uninstall`, `doctor [--json]`, `config [--path]`, `status [--json]`, `serve`) work the same across setups.

The bundled skill in `.claude/skills/browsie/` follows the open [Agent Skills](https://agentskills.io) format so one skill works across harnesses:

```bash
bin/admin skill install    # once: installs the skill for all local harnesses and ~/.local/bin/browsie
```

It links the skill into `~/.claude/skills/` and `~/.agents/skills/` and creates `~/.local/bin/browsie` pointing to this checkout's `bin/admin` (`bin/admin skill status` checks it; `uninstall` removes only what it wrote). In any project, ask your agent to "do task 1" or "check the latest listings on example.com with browsie".

| Agent / Engine | Discovers open skill in | **Run with** in the back-office |
|---|---|---|
| OpenCode | `~/.claude/skills/`, `~/.agents/skills/` | Built-in + cascading Provider/Model picker in Settings |
| Claude Code | `~/.claude/skills/`, `.claude/skills/` | Built-in, sandboxed (`bin/admin` only). The optional **My Claude** switch removes the sandbox: full access to your machine, with your own skills, MCP servers and keys |
| Antigravity | `~/.agents/skills/`, `.agents/skills/` | Built-in + model picker in Settings |
| Pi | `~/.agents/skills/` | Built-in (local llama-swap / Ollama or API) |
| Codex / Gemini CLI / custom CLI | `~/.agents/skills/`, `.agents/skills/` | Terminal via skill, or add as Custom CLI command in Settings (opt-in `unguarded = true`) |
| OpenAI-compatible HTTP API | Direct autopilot (`admin run`) | Configured via Settings or `config.toml` |

Inside this repository no skill install is needed. Any agent without native skills support can read [`SKILL.md`](.claude/skills/browsie/SKILL.md) directly: every action goes through `bin/admin`.

## Research at scale: residential proxy + parallel reads

- **50 pages, 50 IPs, 16 seconds**, measured on `books.toscrape.com`: each page runs in its own clean browser context.
- **No identity on the proxy.** Proxy reads never carry your profile cookies; logged-in tasks stay on your own connection.
- **Automatic refusal memory.** A site blocked on one exit path is tried on the other; if both fail, it pauses cleanly. `PROXY_BUDGET_GB` caps monthly traffic.
- **Zero LLM cost for reads.** `admin read` extracts text, links, structured page data, and images (`--out` archives them).

### Recommended residential proxy

Any HTTP proxy works (`PROXY_HOST`, `PROXY_USER`, `PROXY_PASS`). We use and recommend **[DataImpulse](https://dataimpulse.com/?aff=018a90aa-687f-45b1-ae8c-bf3431feb22b&utm_source=browsie)**: $1/GB pay-as-you-go, no subscription, 90M+ IPs in 195 countries, sticky sessions, and a gateway that matches the setup above.

**[Get your DataImpulse proxy](https://dataimpulse.com/?aff=018a90aa-687f-45b1-ae8c-bf3431feb22b&utm_source=browsie-get)** · setup steps in [`docs/proxy.md`](docs/proxy.md)

*Affiliate link: signing up through it supports the project at no extra cost to you. Any proxy provider works.*

## How it compares

| Project | What it is | Pick it when |
|---|---|---|
| [Browser Use](https://github.com/browser-use/browser-use) | Open-source browser agent (Python over CDP), CLI with coding-agent skill, and hosted cloud with stealth browsers | You want a single agent to automate a browser task locally or in their cloud |
| [Stagehand](https://github.com/browserbase/stagehand) | TypeScript SDK (`act`, `observe`, `extract`) with local user-data folders and Browserbase cloud | You write custom automation flows in your own TypeScript code |
| [Playwright MCP](https://github.com/microsoft/playwright-mcp) | Playwright accessibility tree exposed to an agent over MCP (or CLI and skills) | An agent needs an ad-hoc browser inside a chat session or test suite |
| **Browsie** | Self-hosted task queue and back-office around persistent Chromium profiles, with 1-tap phone takeover, per-site pacing, multi-harness engines, and parallel proxy reads | Tasks repeat on your logged-in accounts and a human stays in control of logins and final clicks |

Browsie uses Browser Use's [jev-ultrafast](https://github.com/browser-use/jev-ultrafast) as its default click picker.

## Built-in guardrails

- **Throwaway copies, additive cookies.** Every task runs on a disposable copy of the profile. Cookies write back only after a human hand-off, add or extend only, never delete.
- **Final clicks stay with you by default.** Launched runs pause at `a_valider` (`Ready to send`), and `admin click` refuses Post / Send / Buy / Delete buttons unless explicitly confirmed at the terminal. This relies on a [word list](browsie/browsie/final_words.py) (English and French) and goal patterns, so it is a guardrail rather than a hard sandbox: unusual phrasing, other languages, or bare icons can slip past. **Bypass all approvals** (Settings, off by default) removes it: the agent publishes, sends, buys and deletes without asking.
- **Cookie banners refused.** Consent dialogs are rejected by default, never blindly accepted.
- **Site refusal pacing.** A blocked page pauses that site instead of hammering it and escalates to a human step.
- **Self-audit.** `bin/admin doctor` checks `.env` permissions, services, workers, ports, disk usage, and config health.

## Configuration

- `.env` at the instance root (`chmod 600`, gitignored): secrets and optional integrations, documented in `.env.example`.
- `config.toml`: engines, default click picker, hidden built-ins, and per-use overrides ([`docs/engines.md`](docs/engines.md)).
- `instance.env` and `BROWSIE_HOME`: run separate isolated instances from the same checkout ([`docs/deploy.md`](docs/deploy.md)).

Run `bin/admin config` at any time to inspect the active configuration without printing secrets.

## Optional modules (off by default)

- **Stealth mode (`STEALTH=1`)**: human-like input pacing, per-profile screen size and CPU count, exit-IP time zone matching, mobile browser emulation on the take-over page, and IP rotation on blocks. Off by default.
- **Account creation helpers (`SIGNUP=1`)**: IMAP verification-code reading and alias generation for `admin account new`. Off by default; the final account creation click stays with you by default.
- **Residential proxy (`PROXY_*`)**: unauthenticated reads can route through your HTTP proxy while logged-in profiles remain on your own IP.

Enable optional modules only on sites where automated access is permitted. Read [`docs/policy.md`](docs/policy.md) first.

## Scope

Browsie owns the persistent browser profiles, the task queue and back-office, the live human take-over flow, and browser reads/clicks. It does not bundle a model or lock you to one agent harness, bypass logins automatically, create accounts unless you opt in, or expose ports beyond `127.0.0.1`. Final clicks remain yours within the limits documented under [Built-in guardrails](#built-in-guardrails).

## Data sources

| Source | How | Why |
|---|---|---|
| Task target sites | Chromium inside a local container | Tasks operate on logged-in pages with no suitable official API |
| AI models | Your configured endpoint, CLI harness, or OpenRouter API | Autopilot reasoning, page translation, image helpers |
| Click decisions (jev) | TypeSafe API or your configured model | [jev-ultrafast](https://github.com/browser-use/jev-ultrafast) UI targeting |
| Phone notifications | Telegram Bot API, ntfy | Official push APIs for take-over alerts |
| Signup codes (off by default) | IMAP on your mailbox | Standard mail protocol, parsed by regex |
| Exit IP and time zone (stealth / proxy) | ipify, ipwho.is, ipinfo.io | Public IP metadata APIs |
| Chrome stable version | Google download metadata | Detects when a worker container image is outdated |

Whenever a site provides an official API that fits your task, prefer that API over browser automation. Automating logged-in accounts can violate a site's terms and trigger restrictions: see [`docs/policy.md`](docs/policy.md).

## Works with

Every integration below is optional; Browsie works standalone without any of them.

- **OpenCode, Claude Code, Antigravity, Pi, or any custom CLI**: powers **Run with** in the back-office. Without one, use the built-in autopilot (`admin run`) or `bin/admin` directly.
- **Local model server** (`llama-swap`, Ollama, vLLM, or any OpenAI-compatible server): runs autopilot, translation, and local harnesses on your own machine.
- **`egpu`** (GPU arbiter): queues local GPU runs cleanly when present; starts immediately otherwise.
- **`limite-claude`** (usage-limit reader): resumes a subscription-capped run after reset (up to 5 retries per instruction before marking `echec` and releasing the browser copy).
- **Tailscale**: serves the back-office and take-over page privately to your phone.

## Tests

```bash
cd browsie && uv run pytest -q
```

Fully offline: no browser, no network calls, no containers required.

## Limits

Linux only, requiring rootless podman or Docker. Running on one machine means every logged-in identity shares one exit IP unless routed explicitly. Websites change markup and access policies frequently; [`docs/policy.md`](docs/policy.md) documents what Browsie refuses to do.

## Docs

- [`docs/policy.md`](docs/policy.md): rules, guardrails, and where data goes.
- [`docs/engines.md`](docs/engines.md): configuring models, harnesses, and custom CLI engines.
- [`docs/deploy.md`](docs/deploy.md): ports, Tailscale, remote hosts, multiple instances, and backups.
- [`docs/operations.md`](docs/operations.md): full CLI and runtime reference.
- [`docs/engineering-notes.md`](docs/engineering-notes.md): four real bugs, from symptom to measured root cause, fix, and test.
- [`docs/index.html`](docs/index.html): interactive visual documentation, also served at `/docs` in the back-office.

## License

MIT. See [`LICENSE`](LICENSE) and [`NOTICE.md`](NOTICE.md) for third-party components (jev-ultrafast, Neko, Google Chrome, Inter, and Python packages).
