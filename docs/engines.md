# Engines: which model, which agent

Nothing calls a model until you name one. Two places do: `BRAIN_MODELS` (the `.env`, or Settings in the back-office)
and `config.toml`. `admin install` writes a commented `config.toml`; `admin config --path` says where it is
(`BROWSIE_CONFIG`; else `<BROWSIE_HOME>/config.toml` for another instance; else
`~/.config/browsie/config.toml`, or a `config.toml` at the root of this checkout when it has one).

The smallest setup is one choice: the AI that does the tasks, `[use] run` (the app's « Connect your AI » writes it). That AI then picks
the clicks and reads a task written in one sentence too (Claude Code and OpenCode; another one needs `[use] read`). Everything below is
optional: a separate model for the clicks, the autopilot, the translation or the images.

## Which model is enough

A small, fast one. **Start with Claude Haiku 5.5 at low effort** (`[use] run = "haiku"`), or a model of that class. Take a
bigger one, such as Claude Sonnet 5.6, for open questions that need judgment across several sites.

Measured on 2027-01-01, average of five tasks with a known answer: a price search, a count over two pages, a question the
site does not answer, a form filled and not sent, a page that tries to trick the agent.

| Model | Time | API price per task | Answers |
|---|---|---|---|
| Claude Haiku 5.5, low effort | 46 s | $0.008 | all right |
| Claude Haiku 5.5, medium / high | 61 / 86 s | $0.010 / $0.012 | all right, no gain |
| Claude Sonnet 5.5 | 36 s | $0.090 | one wrong |
| Claude Sonnet 5.6, low effort | 58 s | $0.140 | all right, most complete on the open question |
| GPT-6 Luna | 92 s | $0.007 | all right |
| Muse Ember 1.1 | 105 s | $0.004 | all right |
| DeepSeek V4.1 Flash | 116 s | $0.015 | all right, long-winded |

A small test: mostly one run per task, several at a time, public pages only, no signed-in account. Read the order of
magnitude, not the seconds.

## The autopilot (`admin run`)

`BRAIN_MODELS` wins when set: `model@provider[:off|low]` through OpenRouter, `model@local` for the OpenAI-compatible
server at `BRAIN_LOCAL_URL`, `NAME@engine` for your own table. Unset, the top-level `models` of `config.toml` is read,
else its `[engine]` table.

```toml
# any OpenAI-compatible endpoint: local server, router or vendor
[engine]
type = "openai"
base_url = "http://127.0.0.1:8080/v1"
model = "my-model"
api_key_env = "MY_API_KEY"   # optional: the variable's name, never the key
```

```toml
# or a command line program: the prompt on stdin (or in an argument that is "{prompt}", visible in the process list)
[engine]
type = "command"
command = ["llm"]
```

The command receives the text of the pages read, which is untrusted: give it no tool. It runs in an empty folder.
A fallback list: `models = "fast@engine,deepseek/deepseek-v4.1-flash@together:off"` before the first table, with
`[engines.fast]` below. `admin brain exam` scores a candidate before you rely on it (it costs what the model costs).

## Run with

The built-in entries (Claude Code, opencode, pi on a local model, Antigravity) stay as they are; each is picked by
hand and runs under this project's guard. Hide any built-in you do not want in the UI or Telegram with top-level
`hidden_engines = ["luna", "deepseek"]` (or click **Remove** / **Restore** in Settings, Plan and usage, then **Change** under “Thinks with”). Add any model from a
supported harness (`opencode`, `claude`, `agy`, `pi`) either there, with **Add an AI**, or directly in `config.toml`:

```toml
[engines.muse-ember]
type = "harness"
harness = "opencode"
provider = "opencode-go"
model = "muse-ember-1.1"
label = "Muse Ember 1.1"
```

A `type = "harness"` entry runs with the same Browsie tool guards and profile skills as the built-in entries. You can
also add an arbitrary external command line agent:

```toml
[engines.my-agent]
type = "command"
command = ["my-agent", "--sandboxed"]
label = "My agent"
unguarded = true
```

It receives the skill and the task on stdin (or as `"{prompt}"`), in the instance's folder, and drives `bin/admin`.
**No guard of this project wraps it**: `admin` still refuses the commands a launched run may not use, but the program's
shell and files are only as safe as its own sandbox, and it reads untrusted pages. `unguarded = true` says you know;
without it the entry is not offered. `LAUNCH_ENGINES` filters it like the others.

### The AI included (Browsie Plus)

For someone who has no AI at all. A free try, then €12 a month ([terms](https://browsie.dev/terms)). The app is complete
without it: nothing is asked of its server before you press the button, `BROWSIE_PLUS_URL=` in `.env` takes the button away,
and a local-only instance never shows it.

- "Use the AI included" on the first screen ("Try it free" in Settings) asks that server for a code (`BROWSIE_PLUS_KEY`, kept in `.env` like any
  other key), puts OpenCode on the computer when it has none (one version, its SHA-256 checked before it is opened) and
  makes `plus` the default of "Run with". No account, no card.
- Settings, Plan and usage, puts it next to your own setup: its price before you click anything, which of the two is in use,
  and what is left, in percent. One click gives your tasks back to your own AI. Subscribing, topping up and cancelling happen on the payment company's page,
  never here. With nothing left the task stops and says so; your own AI keeps working.
- "Use it on another computer" shows the code, to paste on the same page there: both share what is left. A computer
  lost, or a code someone else has: the recovery key, written on every invoice sent by email, gives a new code, and the
  old one stops.
- Jev comes with it: `admin jev` asks it through that server (`POST /v1/systemone`, the questions of a browser step and no
  other) and nobody needs a TypeSafe key. It counts in what is left like the rest. While it does your
  tasks, your own TypeSafe key waits: everything is included, or everything is yours. A click model you chose yourself stays.
- The same code answers the small questions (reading a request, typing a text) as long as you chose no
  other model for them, and `plus@engine` names it for the autopilot.
- What it costs you in privacy: the task and the pages it reads go through that server, then OpenRouter, then the
  companies that run the two models, asked on terms where they keep nothing (rule 4 of `policy.md`).
- It runs with its own OpenCode settings folder (`data/plus/`): yours may allow only some providers.

## From an app that speaks MCP

`bin/admin mcp` is an MCP server over stdio, started by the app itself. `bin/admin mcp config` prints what to paste in each one (Settings shows the
same), `install` writes it for Claude Desktop and Cursor (the file is kept next to it as `.before-browsie`) and prints the command for Claude Code
and Codex, `uninstall` takes it out. On Windows the command goes through `wsl.exe`, on a Mac through the small Linux.

The AI of the app is the pilot: its tools run the same `admin` commands as a launched run, with the same refusals, and no other model is called.
`delegate_task` and `schedule_task` (once, or on a cron expression) are the exceptions: they start runs of Browsie's own AI. It sees only the tasks and schedules made from that app, no tool approves, and a last click waits for
the user in Browsie unless **Let it finish without asking** (`MCP_FINISH=1`) is on and the request asks for it. `upload_files` takes files from
Downloads, Pictures, Videos and Desktop, or from `MCP_FOLDERS`; on a Mac, files are dropped in the app.

What the page says goes to the AI of that app. The app may give it other tools (a shell, other servers): Browsie does not limit those.
A server over HTTP does not exist: claude.ai and the phone apps cannot connect.

## From your own coding agent

The bundled skill (`.claude/skills/browsie/`) follows the open [Agent Skills](https://agentskills.io) format.
`bin/admin skill install` links it into `~/.claude/skills/` and `~/.agents/skills/`, and creates `~/.local/bin/browsie`, which
points to this checkout's `bin/admin`. `bin/admin skill status` checks it, and `uninstall` removes only what it wrote.
Inside this repository no install is needed. An agent without skills can read
[`SKILL.md`](../.claude/skills/browsie/SKILL.md) directly: every action goes through `bin/admin`.

| Agent | Finds the skill in | In the app |
|---|---|---|
| Claude Code | `~/.claude/skills/`, `.claude/skills/` | Built in, limited to `bin/admin`. The optional **My Claude** switch removes that limit: full access to your machine, with your own skills, MCP servers and keys |
| OpenCode | `~/.claude/skills/`, `~/.agents/skills/` | Built in, with its providers and models in Settings |
| Antigravity | `~/.agents/skills/`, `.agents/skills/` | Built in, with its models in Settings |
| Pi | `~/.agents/skills/` | Built in (a local server or an API) |
| Codex, Gemini CLI, others | `~/.agents/skills/`, `.agents/skills/` | As a command line program (`unguarded = true`, above) |
| An OpenAI-compatible API | not needed | The autopilot, `admin run` |

Two optional helpers are used when they are on the machine: `egpu` queues local model runs on the GPU, and
`limite-claude` tells when a Claude subscription's limit resets, so that a capped run starts again by itself.

## Every other use

No model is built in. Each use reads its environment setting, else its key under `[use]`, else what is said below.
`admin doctor` lists what each one would ask; `admin config` shows the same without any secret.

| Use | Environment setting (wins) | `[use]` key | Without both |
|---|---|---|---|
| Autopilot | `BRAIN_MODELS` | `autopilot` | `models`, else `[engine]` |
| Reading a task written in one sentence | `ORCHESTRATOR_MODEL` | `read` | the autopilot's (direct call); `LOCAL_MODEL` (pi) |
| Take-over translation | `TRANSLATE_MODELS` (`TRANSLATE_MODEL` replaces the first remote one) | `translate` | the autopilot's |
| jev: which control to click | `DECISION_PROVIDER` | `click`: `"jev"`, `"openrouter/<model>"` or an `[engines.NAME]` of type `openai` | an `[engine]` of type `openai`, or Jev with the AI included |
| jev: the text to type | `TEXT_MODEL`, `TEXT_MODEL_BASE_URL`, `TEXT_MODEL_API_KEY` | `type`: an `[engines.NAME]` of type `openai` | an `[engine]` of type `openai` |
| Images (`admin image`) | `--model` | `image`: a model id, or an `[engines.NAME]` | nothing: it says so |
| Default **Run with** | the one picked | `run` (`resume`: a task that names none) | you pick |

```toml
[use]
click = "jev"
image = "<image model id>"
run = "<a Run with key>"
```

A task may name its own model for the clicks (« Who picks the clicks », `--decision`): `jev` is TypeSafe's Jev (your key, else the AI included) whatever
is configured, `openrouter/<model>` that model. Left on « Default », it follows the row above, and the select says what
that is. An OpenRouter `click` under `[use]` wins over `DECISION_PROVIDER`.

jev's two models and images need an HTTP endpoint: a command line engine cannot serve them.

## Coming from an older install

The reconciler does this by itself, once, the first time it starts on this version. By hand:

```bash
uv run --project browsie python -m browsie.migrate_engines   # BROWSIE_HOME for another instance
```

It writes to `config.toml` what the code asked before for every use your settings do not already answer. A file you
edited is left alone and the block to add is printed.
