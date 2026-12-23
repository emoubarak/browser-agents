// opencode plugin of the « Lancer avec » runs on OpenRouter / Opencode models (launcher.opencode_guard_env, issue #3).
// opencode's own shell rules let `bin/admin x > ~/.bashrc`, `bin/admin task result N - < .env` and host globs through
// (measured on opencode 2.2.5): every shell command first passes the same check as Claude Code's hook
// (bash_guard.py --check), and only a command it passed carries BROWSER_AGENTS_GUARDED=1, without which admin refuses to
// run in such a run (cli.agent_gate). Loaded, it writes BROWSER_AGENTS_GUARD_MARKER: the launcher stops a run without it
// (launcher.wait_for_guard), so opencode's own, looser rules never drive a run alone.
// Any tool but shell, write/edit (in the task's inbox only) and skill is refused.
import { spawnSync } from "node:child_process"
import { existsSync, lstatSync, realpathSync, writeFileSync } from "node:fs"
import path from "node:path"

const GUARD = JSON.parse(process.env.BROWSER_AGENTS_GUARD_CMD || "null")   // [python, "-I", ".../bash_guard.py"]
const INBOX = process.env.BROWSER_AGENTS_INBOX || ""
const TOOLS = new Set(["shell", "write", "edit", "skill"])

function check(command) {
  if (!Array.isArray(GUARD) || !GUARD.length) throw new Error("Refusé : garde absente (BROWSER_AGENTS_GUARD_CMD)")
  const r = spawnSync(GUARD[0], [...GUARD.slice(1), "--check", String(command)], { encoding: "utf8", timeout: 15000 })
  if (r.status !== 0) throw new Error((r.stderr || "").trim() || "Refusé par la garde")
}

// A file of the task's inbox, never through a link: the parent folder resolved, the file itself not a symlink.
function inInbox(file, cwd) {
  if (!INBOX || typeof file !== "string" || !file) return false
  const target = path.resolve(cwd, file)
  let root, dir
  try {
    root = realpathSync(INBOX)
    dir = realpathSync(path.dirname(target))
  } catch {
    return false
  }
  if (dir !== root && !dir.startsWith(root + path.sep)) return false
  return !(existsSync(target) && lstatSync(target).isSymbolicLink())
}

export default {
  id: "jev-guard",
  async setup(ctx) {
    const cwd = ctx.location?.directory || process.cwd()
    await ctx.shell.hook("create.before", (event) => {
      check(event.command)
      event.env = { ...(event.env || {}), BROWSER_AGENTS_GUARDED: "1" }
    })
    await ctx.tool.hook("execute.before", (event) => {
      const tool = event.tool
      if (!TOOLS.has(tool)) throw new Error(`Refusé : l'outil ${tool} n'est pas permis à cette exécution`)
      if (tool === "shell") check(event.input?.command)
      if ((tool === "write" || tool === "edit") && !inInbox(event.input?.path ?? event.input?.filePath, cwd))
        throw new Error(`Refusé : on n'écrit que dans le dossier inbox de la tâche (${INBOX})`)
    })
    // both hooks in place: the launcher may let the run go on (launcher.wait_for_guard)
    if (process.env.BROWSER_AGENTS_GUARD_MARKER) writeFileSync(process.env.BROWSER_AGENTS_GUARD_MARKER, String(process.pid))
  },
}
