// pi extension of the « Lancer avec » runs on a local model (launcher.command, issue #3), loaded alone
// (`--no-extensions -e`): no other extension (the user's rtk rewriter) touches a command after this check.
// bash: the same check as Claude Code's hook (bash_guard.py --check); a command it passed runs with BROWSER_AGENTS_GUARDED=1,
// without which admin refuses to run in such a run (cli.agent_gate). write: the task's inbox only. read: the skills it
// was given only (pi reads a skill's SKILL.md with its read tool; task 761 looped on `cat SKILL.md` without it). Any
// other tool is refused. A handler error blocks the call (pi fails closed).
import { spawnSync } from "node:child_process"
import { existsSync, lstatSync, realpathSync, writeFileSync } from "node:fs"
import * as path from "node:path"

const GUARD: string[] | null = JSON.parse(process.env.BROWSER_AGENTS_GUARD_CMD || "null")
const INBOX = process.env.BROWSER_AGENTS_INBOX || ""
const SKILLS: string[] = JSON.parse(process.env.BROWSER_AGENTS_READ_ROOTS || "[]")

function problem(command: string): string | null {
  if (!Array.isArray(GUARD) || !GUARD.length) return "Refusé : garde absente (BROWSER_AGENTS_GUARD_CMD)"
  const r = spawnSync(GUARD[0], [...GUARD.slice(1), "--check", command], { encoding: "utf8", timeout: 15000 })
  return r.status === 0 ? null : (r.stderr || "").trim() || "Refusé par la garde"
}

function inSkills(file: unknown): boolean {
  if (typeof file !== "string" || !file) return false
  let real: string
  try {
    real = realpathSync(path.resolve(process.cwd(), file))
  } catch {
    return false
  }
  return SKILLS.some((root) => {
    try {
      const r = realpathSync(root)
      return real === r || real.startsWith(r + path.sep)
    } catch {
      return false
    }
  })
}

function inInbox(file: unknown): boolean {
  if (!INBOX || typeof file !== "string" || !file) return false
  const target = path.resolve(process.cwd(), file)
  let root: string, dir: string
  try {
    root = realpathSync(INBOX)
    dir = realpathSync(path.dirname(target))
  } catch {
    return false
  }
  if (dir !== root && !dir.startsWith(root + path.sep)) return false
  return !(existsSync(target) && lstatSync(target).isSymbolicLink())
}

export default function (pi: any) {
  if (process.env.BROWSER_AGENTS_GUARD_MARKER) writeFileSync(process.env.BROWSER_AGENTS_GUARD_MARKER, String(process.pid))   // loaded
  pi.on("tool_call", async (event: any) => {
    if (event.toolName === "bash") {
      const command = String(event.input?.command ?? "")
      const why = problem(command)
      if (why) return { block: true, reason: why }
      event.input.command = `BROWSER_AGENTS_GUARDED=1 ${command}`   // safe: the check above saw one plain bin/admin command
      return undefined
    }
    if (event.toolName === "write") {
      if (inInbox(event.input?.path)) return undefined
      return { block: true, reason: `Refusé : on n'écrit que dans le dossier inbox de la tâche (${INBOX})` }
    }
    if (event.toolName === "read") {
      if (inSkills(event.input?.path)) return undefined
      return { block: true, reason: "Refusé : on ne lit que les fichiers de ses skills (le reste passe par bin/admin)" }
    }
    return { block: true, reason: `Refusé : l'outil ${event.toolName} n'est pas permis à cette exécution` }
  })
}
