# Engines: which model, which agent

Nothing calls a model until you name one. Two places do: `BRAIN_MODELS` (the `.env`, or Settings in the back-office)
and `config.toml`. `admin install` writes a commented `config.toml`; `admin config --path` says where it is
(`BROWSER_AGENTS_CONFIG`; else `<BROWSER_AGENTS_HOME>/config.toml` for another instance; else
`~/.config/browser-agents/config.toml`, or a `config.toml` at the root of this checkout when it has one).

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

An instance made before this setting existed keeps its former models with
`uv run --project browser_agents python -m browser_agents.migrate_engines`.

## Run with

The built-in entries (Claude Code, opencode, pi on a local model, Antigravity) stay as they are; each is picked by
hand and runs under this project's guard. Add your own agent:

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

## Other model calls

These keep their own settings and built-in choices for now: reading a task written in one sentence
(`ORCHESTRATOR_HARNESS`, `ORCHESTRATOR_MODEL`), the take-over translator (`TRANSLATE_MODELS`), the click decision and
text typing of jev (`DECISION_PROVIDER`, `TEXT_MODEL*`) and image generation (`admin image --model`).
