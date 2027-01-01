<p align="center">
  <img src="docs/assets/hero.jpg" alt="Browsie. Your AI agent, on your logged-in accounts. It asks your phone when it needs you." width="100%">
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-3a9bff"></a>
  <a href="https://github.com/mahdidaemon/browsie/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/mahdidaemon/browsie/actions/workflows/tests.yml/badge.svg"></a>
  <img alt="Runs on Linux, macOS and Windows" src="https://img.shields.io/badge/runs%20on-Linux%20%7C%20macOS%20%7C%20Windows-7c5cff">
  <a href="docs/engines.md"><img alt="Works with Claude Code, OpenCode, Antigravity, Pi or any API" src="https://img.shields.io/badge/AI-bring%20your%20own-30d158"></a>
</p>

Browsie gives your AI its own browsers, signed in to the sites you choose, on your own computer. You ask in one sentence. When a site wants a login, a code or a captcha, you open the page on your phone, do that one step, and the AI carries on. The phone part takes [a short setup](docs/deploy.md).

<p align="center">
  <img src="docs/assets/demo.webp" alt="A task typed in one sentence. A small ball shows the agent at work on the page, until a login stops it. The page opens on the phone, the user signs in and taps Done, and the AI finishes with a table of prices." width="100%">
  <br><sub>A real run with Claude Sonnet, on a shop made up for this film. The waits are cut.</sub>
</p>

## Install

| | Download, then open it |
|---|---|
| **Windows 11** (64-bit Intel or AMD) | [Browsie-Setup.exe](https://github.com/mahdidaemon/browsie/releases/latest/download/Browsie-Setup.exe) |
| **Ubuntu, Debian, Mint** | [browsie.deb](https://github.com/mahdidaemon/browsie/releases/latest/download/browsie.deb) |
| **Fedora** | [browsie.rpm](https://github.com/mahdidaemon/browsie/releases/latest/download/browsie.rpm) |

The first opening finishes the setup in a window that shows where it is. The Windows file is not signed yet, so Windows warns about an unknown publisher: **More info**, then **Run anyway**.

Prefer a command? On Linux or a Mac:

```bash
curl -fsSL https://raw.githubusercontent.com/mahdidaemon/browsie/main/install.sh | sh
```

On Windows 11, in PowerShell:

```powershell
irm https://raw.githubusercontent.com/mahdidaemon/browsie/main/install.ps1 | iex
```

The app opens on **one box: what should Browsie do?** Click an example or write your own. It asks which AI to use the first time, and asks you to sign in when a site needs it. Just curious? The demo fills in an order on a demo shop and leaves you the last click, with no AI and no account.

<details>
<summary>What the command does</summary>

It needs git, and podman or Docker: if one is missing, it asks before using `sudo`. It adds [`uv`](https://docs.astral.sh/uv/) to your account if you do not have it, puts Browsie in `~/browsie`, and downloads its browser (about 2.4 GB, once). Run it again to update.

On Windows, it first sets up WSL 2 with Ubuntu, the Linux that comes with Windows: Windows asks for your permission, and wants one restart if WSL was never on. Run the same command again after it. Details: [`docs/deploy.md`](docs/deploy.md#windows-wsl-2).

On a Mac (macOS 14 or later, 8 GB of memory), it sets up a small Linux virtual machine that runs in the background, and opens the app in your browser. Details: [Mac](docs/deploy.md#mac-a-linux-virtual-machine). Tried from start to end on an Intel Mac; on Apple silicon, the install only, on a machine that emulates the Linux inside.

Prefer to read first? [`install.sh`](install.sh) is short, and `git clone` then `bin/admin start` does the same.

</details>

## What you get

<sub>The screens below show sample data.</sub>

**It works like a chat.** Your tasks on the left, what waits for you on top, the live page on the right.

<picture>
  <source media="(max-width: 600px)" srcset="docs/assets/backoffice-phone.png">
  <img src="docs/assets/backoffice.png" alt="A task at work: the conversation in the middle, the list of tasks on the left, the live page on the right" width="100%">
</picture>

**It stays signed in.** Browsie is there from the start, and you sign in once per site. Two Instagram accounts, three clients? Add them all: two accounts of one site never share a browser, and Browsie asks which one when your words do not say.

<img src="docs/assets/accounts.png" alt="The accounts, one line each, grouped by client" width="100%">

**Hand it your files.** A photo to post, a CV to send, a list to go through: drop them in the box with your words. The AI looks at them and puts them on the site.

**Watch it work.** A ball shows where the agent clicks, types and reads. Many pages at once? One ball per page. With a [proxy](docs/proxy.md) it goes undercover for public pages and turns black: sites see other internet addresses, not yours, and up to 50 pages load at the same time.

<img src="docs/assets/swarm.webp" alt="A black ball reads a page of a design shop, then 90 pages, fifty at a time: nine on screen, each with its own small black ball, the others in a row below" width="100%">
<sub>A real read of 90 pages, on a shop and a proxy set up for this film. Parts are sped up.</sub>

**A receipt for every task.** The answer, the files, the last page, the time and the cost.

<img src="docs/assets/receipt.png" alt="A finished task: the amount of an invoice, the PDF, a picture of the last page, 4 min 12 s and $0.021" width="100%">

**You keep the last click.** Before Post, Send, Buy or Delete, the AI stops and shows you what is about to leave. Tap **Approve and post** and Browsie presses the button once, or take over and press it yourself. This is the default, and it has [limits](#scope). For a task you trust, turn on **Finish without asking** in the + menu: it goes [all the way by itself](docs/policy.md).

## One real errand

I asked for the median used price of every RTX card from the 30 to the 50 series, by memory size, on a second-hand marketplace. 11 minutes later, without touching anything: a table of 29 variants built from 379 listings, cards only (no full PCs, no sold or broken ones). By hand, I'd guess two hours of tabs, copy-paste and one solid headache.

<sub>14 October 2026, with DeepSeek V4.1 Flash. Asking prices, one page of results per search; three variants had fewer than 5 listings.</sub>

## How it works

1. You ask, in one sentence.
2. The AI works in a copy of your agent's browser, already signed in.
3. A login, a code or a last click? It stops, and the page waits for you on your phone.
4. You tap **I'm signed in**, or **Done**. It carries on, and ends with a receipt and the files it downloaded. On a task that only asks you to sign in, **Skip** ends that task.

By default, each task runs in a throwaway copy of the agent's browser, in its own container. Only sign-ins go back to the agent: the ones you did by hand, and the ones a site renewed along the way.

## Use

From the app, or from a terminal. In the app, write the task in your own words: a plain request starts at once, on the account your words mean; a schedule, or several tasks in one sentence, is shown first for one tap.

```bash
bin/admin task add browsie "Read the 12 newest listings on example.com" --sites example.com
bin/admin claude 1                    # your AI does it, and stops when it needs you
```

Or from the coding agent you already use. Install the skill once, then ask it to "check the latest listings on example.com with browsie":

```bash
bin/admin skill install
```

To use the app from your phone, serve it on your private network with Tailscale, then add it to your home screen: [`docs/deploy.md`](docs/deploy.md). Never put it on a public address, because whoever gets in controls your logged-in browsers.

## Works with

| Your AI | How |
|---|---|
| Claude Code, OpenCode, Antigravity, Pi | Found on your computer, used with their own login |
| Codex, Gemini CLI, any command-line agent | Through the skill, or added in Settings |
| OpenRouter, or any OpenAI-compatible API | With your key |
| Ollama, vLLM, llama-swap | On your machine: page text stays there |

**A small, fast model is enough.** Claude Haiku 5.5 at low effort is a good first choice: see [what we measured](docs/engines.md#which-model-is-enough).

Alerts go to Telegram or [ntfy](https://ntfy.sh). Everything here is optional: [`docs/engines.md`](docs/engines.md).

## Scope

Browsie is for tasks you repeat on your own accounts, with you in control of the logins and the last click.

| If you want | Look at |
|---|---|
| An agent for one-off web tasks, or hosted browsers | [Browser Use](https://github.com/browser-use/browser-use) |
| To write browser automation in your own code | [Stagehand](https://github.com/browserbase/stagehand) |
| A browser tool inside your agent's chat | [Playwright MCP](https://github.com/microsoft/playwright-mcp) |
| A queue of tasks across your accounts, and your phone for the human steps | Browsie |

What to know before you start:

- **Linux, and a Mac or Windows through a small Linux inside.** There the browsers draw 3D without the graphics card, which a site can see.
- **The last-click guard is a word list** in English and French. An unusual label or a bare icon can get past it: it is a guardrail, not a sandbox.
- **A site can object.** Automating an account can break its terms. Read [`docs/policy.md`](docs/policy.md), and use the site's own API when it has one.

## Data sources

Your logins stay on your computer. The AI you chose receives the task and the text of the pages it reads, including logged-in pages. Two optional helpers also receive page content: the click helper (Jev, when you add its key) and the translator on the take-over page. If all of them are local models, page content stays on your machine. Alerts go through the service you set up. Browsie also asks outside services for its public IP address, and for Google's current Chrome version. The full list: [`docs/policy.md`](docs/policy.md).

## Configuration

Most of it is in **Settings**. Keys live in `.env` (never committed) and models in `config.toml`. `bin/admin config` shows what is active without printing a secret, and `bin/admin doctor` checks the installation. `doctor` and `status` also take `--json`.

## Tests

```bash
cd browsie && uv run pytest -q
```

They run offline, in about five minutes.

## Docs

[Models and agents](docs/engines.md) · [Phone, servers, backups](docs/deploy.md) · [Rules and data](docs/policy.md) · [Reading many pages at once](docs/proxy.md) · [Full reference](docs/operations.md) · [Four real bugs, from symptom to fix](docs/engineering-notes.md) · [Contributing](CONTRIBUTING.md)

The visual documentation is in the app, at `/docs`.

## Code signing policy

The Windows installer is not signed yet. We are applying for free code signing provided by [SignPath.io](https://about.signpath.io/), with a certificate by [SignPath Foundation](https://signpath.org/).

- Committer, reviewer and approver: [mahdidaemon](https://github.com/mahdidaemon). Every signature is approved by hand.
- Only files built from this repository by [its public workflow](.github/workflows/packages.yml) are signed.
- Privacy: [Data sources](#data-sources) says what leaves your computer, and to whom.
- Uninstalling: [the packages](docs/deploy.md#the-packages-an-icon-instead-of-a-command).

## License

MIT. See [`LICENSE`](LICENSE), and [`NOTICE.md`](NOTICE.md) for the components Browsie builds on, among them [Neko](https://github.com/m1k1o/neko) and [jev-ultrafast](https://github.com/browser-use/jev-ultrafast).
