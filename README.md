<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-night.webp">
    <img src="docs/assets/hero.webp" alt="Browsie does the work. You approve. Say it once. Browsie does it on the real sites, signed in as you. By default, it asks before it posts, sends or buys. Below, a small orange ball with two eyes stands on orange dunes." width="100%">
  </picture>
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-3a9bff"></a>
  <a href="https://github.com/mahdidaemon/browsie/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/mahdidaemon/browsie/actions/workflows/tests.yml/badge.svg"></a>
  <img alt="Runs on Linux, macOS and Windows" src="https://img.shields.io/badge/runs%20on-Linux%20%7C%20macOS%20%7C%20Windows-7c5cff">
  <a href="docs/engines.md"><img alt="Works with Claude Code, OpenCode, Antigravity, Pi or any API" src="https://img.shields.io/badge/AI-bring%20your%20own-30d158"></a>
</p>

Browsie gives your AI its own browsers, signed in to your accounts, on your own computer. You ask in one sentence. It does the clicking, and comes back to you for two things: a step only you can do (a login, a code, a captcha) and the last click before something is posted, sent or bought. Both work from your phone, after [a short setup](docs/deploy.md).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/demo-night.webp">
    <img src="docs/assets/demo.webp" alt="Three photos of a desk are dropped in the box with one sentence: sell this desk for 140 EUR. A small ball adds the photos to a listing form and fills it in. The phone shows the exact text, the user approves and confirms, and the listing is online." width="100%">
  </picture>
  <br><sub>A real run with Claude Haiku, on a marketplace made up for this film: about a minute, less than a cent. The waits are cut.</sub>
</p>

<p align="center"><a href="https://usebrowsie.pages.dev/"><b>Documentation</b></a> · <a href="https://usebrowsie.pages.dev/?lang=fr">En français</a></p>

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

**It works like a chat.** Your tasks on the left, the conversation in the middle, the live page on the right. What waits for you is always on top.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/assets/backoffice-phone-night.png">
  <source media="(max-width: 600px)" srcset="docs/assets/backoffice-phone.png">
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/backoffice-night.png">
  <img src="docs/assets/backoffice.png" alt="A task at work: the conversation in the middle, the list of tasks on the left, and on the right the live page, where a small ball fills in a listing" width="100%">
</picture>

**One Browsie, all your accounts.** Sign in once per account. Two Reddit accounts, three clients? Add them all: two accounts of one site never share a browser, and Browsie asks which one when your words do not say.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/accounts-night.png">
  <img src="docs/assets/accounts.png" alt="The accounts, one line each, grouped by client" width="100%">
</picture>

**Hand it your files.** A photo to post, a CV to send, a list to go through: drop them in the box with your words. The AI looks at them and puts them on the site. When a page has several places that take a file (a product picture and an attachments panel), the AI is told which one got it and what the others are.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/files-night.png">
  <img src="docs/assets/files.png" alt="The box with three photos of a desk and the words: Sell this desk for 140 EUR on loopmarket.example. Pick-up only." width="100%">
</picture>

**Watch it work.** The page fills the live view, and a ball shows where it clicks, types and reads. Many pages at once? One ball per page. With a [proxy](docs/proxy.md) it goes undercover for public pages and turns black: sites see other internet addresses, not yours, and up to 50 pages load at the same time. With the optional stealth mode on, their time zone follows the country you pick (its main zone).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/swarm-night.webp">
  <img src="docs/assets/swarm.webp" alt="A black ball reads a page of a design shop, then 90 pages, fifty at a time: nine on screen, each with its own small black ball, the others in a row below" width="100%">
</picture>
<sub>A real read of 90 pages, on a shop and a proxy set up for this film. Parts are sped up.</sub>

**You keep the last click.** Before Post, Send, Buy or Delete, it stops and shows you what is about to leave, word for word, and from which account. Tap **Approve** and Browsie presses the button once; with money or a deletion, it asks you to confirm. Or change the text, or take over and press it yourself. This is the default, and it has [limits](#scope). A form filled with `admin type` or `admin upload` is checked as it stands: reading that form's address again is refused, so the check does not wipe it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/approve-night.png">
  <img src="docs/assets/approve.png" alt="A listing ready to send: the account, the title, the price and the description, with the buttons Approve and publish, Edit, Take over and Refuse. On the right, the filled form waits." width="100%">
</picture>

For a task you trust, turn on **Finish without asking** in the + menu: it goes [all the way by itself](docs/policy.md).

**A receipt for every task.** The answer first, then the files, the last page, the time and the cost.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/receipt-night.png">
  <img src="docs/assets/receipt.png" alt="A finished task: four items under 50 EUR with their links, a picture of the last page, the time and the cost" width="100%">
</picture>

## How it compares

Several tools give an AI a browser. They differ on whose computer it runs, on how many accounts it can hold, and on who makes the last click.

| | **Browsie** | [Grok Bot](https://docs.grok.com/grok-bot/computer-and-apps) | [ChatGPT](https://help.openai.com/en/articles/20001280-using-cloud-browser-in-chatgpt) | [OpenBot](https://github.com/CopilotKit/OpenBot) | [OpenClaw](https://docs.openclaw.ai/tools/browser) |
|---|---|---|---|---|---|
| **Made for** | Jobs you repeat on your own accounts | An assistant that is always on | One-off web tasks inside ChatGPT | A team of AI coworkers | A personal assistant in your messaging apps |
| **Browser and sign-ins live** | On your computer | In their cloud | In their cloud | On your computer or your servers | On your computer |
| **Two accounts of one site** | Side by side, in one list; each in its own browser | One browser shared by all your Bots | Not documented | One Bot per account | One browser profile per account, set up by you |
| **The AI** | Yours: Claude, OpenRouter, a local model...; or the one included | Chosen for you | OpenAI | Yours | Yours |
| **Before a post or a purchase** | Shows the exact text and the account; you approve (twice when money is involved) and it presses the button once | Asks when its review or your rules say so | Asks in the chat | Asks | Not described in its browser docs |
| **Phone** | Web app, on your private network | iPhone and Android app | ChatGPT app | iPhone and Android app | iPhone and Android app, or your messaging app |
| **Price** | Free, MIT, with your own AI; or €12 a month with the AI included | Included in X Premium, Super and Ultra | Paid ChatGPT plans | MIT app; production needs a CopilotKit license | Free, MIT; you pay for the AI |

All five hand you the browser for a step only you can do, such as a login, then carry on.

<sub>Read in each project's public documentation on 1 January 2027. Something wrong or out of date? [Tell us](https://github.com/mahdidaemon/browsie/issues).</sub>

**Pick Browsie** when the same jobs come back on accounts that are yours: post for three clients, answer on two Reddit accounts, list what you sell, fetch the invoices every month. **Pick another** if you want nothing to install, a native phone app, or a general assistant. Writing code? Look at [Browser Use](https://github.com/browser-use/browser-use), [Stagehand](https://github.com/browserbase/stagehand) or [Playwright MCP](https://github.com/microsoft/playwright-mcp).

## Two real errands

I gave it a list of 20 products and asked what five other shops charge for each. 9 minutes later: 28 prices, each with its link, for 13 of the 20 products in four shops. The search of the fifth could not be read, and it said so; it leaves a cell empty rather than guess. The same white coffee dripper was 23.99 EUR in one shop and 40 EUR in another.

<sub>1 January 2027, with Claude Haiku 5.5 at low effort: 128 pages read through a proxy, $0.24 at API prices. Each price was then checked against the text of its page.</sub>

Another day, I asked for the median used price of every RTX card from the 30 to the 50 series, by memory size, on a second-hand marketplace. 11 minutes later, without touching anything: a table of 29 variants built from 379 listings, cards only (no full PCs, no sold or broken ones). By hand, I'd guess two hours of tabs, copy-paste and one solid headache.

<sub>14 October 2026, with DeepSeek V4.1 Flash. Asking prices, one page of results per search; three variants had fewer than 5 listings.</sub>

## How it works

1. You ask, in one sentence. Browsie picks the account your words mean.
2. The AI works in a copy of that account's browser, already signed in.
3. A login, a code or a last click? It stops, and the page waits for you on your phone.
4. You tap **I'm signed in**, **Approve** or **Done**. It carries on, and ends with a receipt.

It keeps a human pace: 6 to 11 seconds between two pages of a site from one address, also when it reads fifty pages at once, each from its own. On our own install, sites turned away 15 of 5,651 pages read from a home connection, with human gestures turned on (`STEALTH=1`, off by default; counted on 1 January 2027, a captcha or a block page is a refusal). That is about pages, not accounts: a site can still limit one.

A read includes the text of folded sections (closed "details" and accordions), without clicking them. Crossed-out text is said as such, so an old price is not taken for the current one: `$0 (was $220)`.

A page kept for the next step has the browser's own size again, and a click also finds a button that a sideways-scrolling table draws only once scrolled to.

By default, each task runs in a throwaway copy of the browser, in its own container. Only sign-ins go back to the original: the ones you did by hand, and the ones a site renewed along the way.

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

While you drive a task from your terminal (its pages were last read or driven from there, not by a run), **I'm signed in**, **Done**, **Skip** or a reply to a waiting step start no AI: go on from the terminal (`bin/admin task show N` gives the reply). **Run with** still starts one.

Or from Claude Desktop, Cursor, or any app that speaks MCP. **Settings → Connections** gives what to paste, and so does:

```bash
bin/admin mcp config
```

Your AI then drives the browser itself, and sends you to Browsie to sign in or to approve the last click.

To use the app from your phone, serve it on your private network with Tailscale, then add it to your home screen: [`docs/deploy.md`](docs/deploy.md). Never put it on a public address, because whoever gets in controls your logged-in browsers.

## Works with

| Your AI | How |
|---|---|
| Claude Code, OpenCode, Antigravity, Pi | Found on your computer, used with their own login |
| Claude Desktop, Cursor, any MCP app | Connected to Browsie as a tool, on the same computer |
| Codex, Gemini CLI, any command-line agent | Through the skill, or added in Settings |
| OpenRouter, or any OpenAI-compatible API | With your key |
| Ollama, vLLM, llama-swap | On your machine: page text stays there |
| None yet | One is included: about 20 free tasks, no account, no card, then €12 a month ([terms](https://browsie.dev/terms)) |

**A small, fast model is enough.** Claude Haiku 5.5 at low effort is a good first choice: see [what we measured](docs/engines.md#which-model-is-enough).

Alerts go to Telegram or [ntfy](https://ntfy.sh). Everything here is optional: [`docs/engines.md`](docs/engines.md).

## Scope

- **Linux, and a Mac or Windows through a small Linux inside.** There the browsers draw 3D without the graphics card, which a site can see.
- **The last-click guard reads the page.** It knows a last click by the words of the button and by what sits around it, in English and French. An unusual label can get past it: it is a guardrail, not a sandbox.
- **A site can object.** Automating an account can break its terms. Read [`docs/policy.md`](docs/policy.md), and use the site's own API when it has one.

## Data sources

Your logins stay on your computer. The AI you chose receives the task and the text of the pages it reads, including logged-in pages. With the AI included, they go through Browsie's server, then OpenRouter, and none of them keeps the text. Two optional helpers also receive page content: the click helper (Jev, when you add its key; it comes with the AI included, and goes the same way) and the translator on the take-over page. If all of them are local models, page content stays on your machine. Alerts go through the service you set up. Browsie also asks outside services for its public IP address, and for Google's current Chrome version. The full list: [`docs/policy.md`](docs/policy.md).

## Configuration

Most of it is in **Settings**. Keys live in `.env` (never committed) and models in `config.toml`. `bin/admin config` shows what is active without printing a secret, and `bin/admin doctor` checks the installation. `doctor` and `status` also take `--json`.

## Tests

```bash
cd browsie && uv run pytest -q
```

They run offline, in about eight minutes.

## Docs

[Models and agents](docs/engines.md) · [Phone, servers, backups](docs/deploy.md) · [Rules and data](docs/policy.md) · [Reading many pages at once](docs/proxy.md) · [Full reference](docs/operations.md) · [Four real bugs, from symptom to fix](docs/engineering-notes.md) · [Contributing](CONTRIBUTING.md)

**[Read the documentation](https://usebrowsie.pages.dev/)**, in English and French, with a side for everyone and a side for developers. It is in the app too: Settings, General, « Open docs ». How the pieces work inside: [internals](docs/internals.md).

## Code signing policy

The Windows installer is not signed yet. We are applying for free code signing provided by [SignPath.io](https://about.signpath.io/), with a certificate by [SignPath Foundation](https://signpath.org/).

- Committer, reviewer and approver: [mahdidaemon](https://github.com/mahdidaemon). Every signature is approved by hand.
- Only files built from this repository by [its public workflow](.github/workflows/packages.yml) are signed.
- Privacy: [Data sources](#data-sources) says what leaves your computer, and to whom.
- Uninstalling: [the packages](docs/deploy.md#the-packages-an-icon-instead-of-a-command).

## License

MIT. See [`LICENSE`](LICENSE), and [`NOTICE.md`](NOTICE.md) for the components Browsie builds on, among them [Neko](https://github.com/m1k1o/neko) and [jev-ultrafast](https://github.com/browser-use/jev-ultrafast).
