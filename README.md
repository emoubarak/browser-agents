# browser-agents

An AI you drive from the terminal that pilots a real Google Chrome in **dedicated, persistent browsers** to do
online tasks for you. Each profile is an identity with its own browser folder, logins, screen and IP. When a task
needs a login, a captcha or a 2FA code, it stops, notifies you, and you take over through a browser link from your
phone or any PC.

```
you ── terminal ──▶ your agent (Claude Code, opencode, pi…) ──▶ bin/admin ──▶ browser-attach ──CDP──▶ worker (Chrome + Neko)
                         │                                                          ▲
                         └──▶ state.db (SQLite) ◀──────────── back-office            └── you, via Neko, when a human is needed
                                  │  “Run with”: launch=requested
                                  └──▶ reconciler (host) ──▶ admin claude N ──▶ harness (same CLI on the task)
```

- **One worker per identity**: a brand, a person or a use. Its own Chrome profile in `profiles/<name>/`, its own
  time zone, a visible browser streamed by Neko over WebRTC. Different identities run in parallel; one identity is
  driven by one task at a time. Each task runs in a throw-away copy of the profile, so logins stay in the profile and
  several tasks on one profile do not collide.
- **Tasks**: add one from the CLI, the back-office or Telegram. A task has a goal, a profile, a level (quick, normal,
  thorough), optional allowed sites, a proxy choice, and an engine: the built-in autopilot (`admin run`, driven by an
  LLM through `jev-ultrafast`), or a coding agent started from the back-office with **Run with** (Claude Code,
  opencode, pi with a local model). The back-office only records the wish; the reconciler on the host starts it.
- **Human in the loop**: when a step meets a login, a captcha, a 2FA code or a blocked page, the task waits, you are
  notified (Telegram, ntfy or the back-office) and the take-over page opens the task's tab on your phone or PC. Press
  **Done** when the page is ready, **Skip** to go on without that site, **Hand back to the AI** with an instruction,
  or approve a result. A final click (Post, Send, Buy, Delete) is never pressed by the agent alone: it stops with a
  draft and you click it yourself. The task list shows what needs you, with **Take over**, **Log back in** on a
  profile whose session expired, **Lift pause** on a paused site, **Full result**, **Task details** and every step's
  screenshot.
- **Back-office** (`bin/admin serve`, `#profiles`, `#tasks`, `#settings`): profiles, tasks, schedules, the machine's
  health, and **Settings** for keys and options (Telegram, AI models, local models, proxy, optional sections). Links
  in notifications open the back-office, the live browser or the take-over page; a sleeping profile wakes through
  `/wake/<name>`.
- **Reads without a model**: `admin read N <url>` loads pages with the same guard rails (pacing, hand-offs, locks)
  and returns their text and links. `admin jev` runs one goal step with the model; `admin ask` turns a plain sentence
  into a task; `admin schedule` repeats tasks on a cron or a date.

## Requirements

- Linux with `uv`, and `podman` (with `podman-compose`) **or** Docker with the compose plugin.
- A terminal agent if you want to drive tasks that way (the CLI works on its own too).
- An LLM provider for the click decisions: `TYPESAFE_API_KEY` (Jev, the default model) and/or `OPENROUTER_API_KEY`
  (autopilot, OpenRouter models, images, translation). Optional: a local model server (llama-swap, `LOCAL_MODEL_URL`)
  and/or Claude Code / opencode / pi for **Run with**.

## Quick start

```bash
bin/admin daemon install                # once: the reconciler, a systemd user service
bin/admin profile add work              # or create it in the back-office (Profiles)
# open the profile's browser and sign in to that identity's accounts by hand (once; the profile keeps them)
bin/admin serve                         # back-office on http://127.0.0.1:8090
bin/admin task add work "Read the prices on example.com, stop before buying" --sites example.com
bin/admin run 1 --sites example.com     # autopilot: the model picks the clicks; stops on a human step
```

Secrets live in `.env` at the instance root (gitignored, chmod 600; see `.env.example`): `BACKOFFICE_PASSWORD`,
`VNC_PASSWORD`, optional `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` and/or `NTFY_URL`, `OPENROUTER_API_KEY`,
`TYPESAFE_API_KEY`, optional `PROXY_HOST`/`PROXY_USER`/`PROXY_PASS`. The back-office is password protected (user:
anything) unless `BACKOFFICE_AUTH=off` on a private network. Workers are published on `127.0.0.1` only; expose the
back-office, the phone page and the Neko/WebRTC port ranges with `tailscale serve` (or a reverse proxy), never on a
public interface: anyone who reaches a worker controls its logged-in browser.

## Optional modules (off by default)

- **Stealth mode** (`STEALTH=1`): human-like gestures and pacing, a screen and core count per profile, the exit IP's
  time zone, phone browser emulation in the take-over page and IP rotation on refused pages. Off by default: plain
  input, one screen, this PC's time zone. Turn it on only on sites whose terms allow automated access.
- **Account creation helpers** (`SIGNUP=1`): mailbox code reading and alias addresses for `admin account new`. Off by
  default; the final “Create account” click always stays with a human.
- **Residential proxy** (`PROXY_*`): pages read without an account can leave through your proxy. A task with an
  account stays on your own connection unless you ask otherwise.

Read `docs/policy.md` before automating a site. `docs/deploy.md` covers ports, Tailscale, several instances on one
machine and backups. `docs/operations.md` is the detailed reference for every flag and behaviour.

## Tests

```bash
cd browser_agents && uv run pytest -q    # offline: no browser, no network, no container, no real .env
```

## Repository layout

| Path | What it is |
|---|---|
| `bin/admin` | the CLI: profiles, tasks, reads, jev steps, schedules, settings, doctor, daemon/serve |
| `bin/browser-attach` | attaches to a worker's CDP port: runs jev goals or reads pages, no browser lifecycle |
| `bin/humanize.py`, `bin/mail-code`, `bin/upstream_check.py` | gestures/pacing (stealth), mailbox code reader, jev additions |
| `browser_agents/` | Python package: back-office app, reconciler, launcher, take-over page, Telegram bot, settings, tests |
| `worker/` | the worker image: Neko + Google Chrome, entrypoint, proxy relay, policies |
| `compose.yaml`, `docs/` | back-office compose file, deployment and policy docs, visual documentation (`docs/index.html`) |

## License

MIT — see `LICENSE`. Third-party components: `NOTICE.md`.
