"""An AI of the user's own, connected through MCP (mcp_server.py), that drives a task from outside Browsie.

Such a task has `created_by = mcp:<client>` and no `launch_engine`. Once Browsie's own AI is asked on it (« Run », a
message while the other one is gone), it has one, and is a task like any other. Browsie cannot start the connected AI: what the
person says in the app waits in `tasks.followup`, and the AI gets it with its next tool call. No dependency on the MCP package:
the back-office container reads this file too."""
import time

from . import db

PREFIX = "mcp:"
HERE_S = db.RESUME_AFTER   # a tool call (or a wait, which says so every few seconds) this recent: it is still there to answer
SAY_S = 5
# the name each client gives of itself (lower case) -> what the person calls it
NAMES = {"claude-ai": "Claude Desktop", "claude-code": "Claude Code", "cursor-vscode": "Cursor", "cursor": "Cursor", "codex-mcp-client": "Codex",
         "windsurf-client": "Windsurf", "visual-studio-code": "VS Code", "opencode": "opencode", "gemini-cli-mcp-client": "Gemini CLI"}


def name_of(created_by: str) -> str:
    """`mcp:claude-ai` -> « Claude Desktop »; '' when no connected AI made the task."""
    if not (created_by or "").startswith(PREFIX):
        return ""
    own = created_by[len(PREFIX):]
    return NAMES.get(own) or own.replace("-", " ").capitalize() or "Your AI"


def drives(t) -> bool:
    """A connected AI is this task's pilot: nothing of ours may be started on it behind its back."""
    return bool(name_of(t["created_by"])) and not t["launch_engine"]


def _key(tid: int) -> str:
    return f"mcp:{tid}"


def seen(con, tid: int) -> None:
    if not here(con, tid, time.time() + HERE_S - SAY_S):   # said every few seconds at most
        db.set_meta(con, _key(tid), 1)


def gone(con, tid: int) -> None:
    con.execute("delete from meta where key=?", (_key(tid),))
    con.commit()


def here(con, tid: int, now: float | None = None) -> bool:
    r = con.execute("select updated from meta where key=?", (_key(tid),)).fetchone()
    return bool(r) and (time.time() if now is None else now) - (r[0] or 0) < HERE_S


def all_here(con, now: float) -> set[str]:
    """The tasks whose AI is there now, in one read (the page lists many)."""
    try:
        return {r[0][len(PREFIX):] for r in con.execute("select key from meta where key like 'mcp:%' and updated > ?", (now - HERE_S,))}
    except Exception:   # a database no newer Browsie wrote to
        return set()


def sweep(con) -> None:
    """The marks of tasks left without a word (the client was closed)."""
    con.execute("delete from meta where key like 'mcp:%' and updated < ?", (time.time() - 86400,))
    con.commit()


def leave_note(con, t, note: str) -> str:
    """What the person just did or said waits for the connected AI (no commit). Returns the line said back to the person."""
    row = con.execute("select followup from tasks where id=?", (t["id"],)).fetchone()
    con.execute("update tasks set followup=? where id=?", (f"{row[0]}\n\n{note}" if row[0] else note, t["id"]))
    who = name_of(t["created_by"])
    return f"{who} goes on." if here(con, t["id"]) else f"Go back to {who} and tell it to continue."


def take_notes(con, tid: int) -> str:
    """What waits for the connected AI, given once."""
    while True:
        row = con.execute("select followup from tasks where id=?", (tid,)).fetchone()
        if not row or not row[0]:
            return ""
        taken = con.execute("update tasks set followup='' where id=? and followup=?", (tid, row[0])).rowcount
        con.commit()
        if taken:   # else another call took it, or a sentence was added meanwhile: read again
            return row[0]
