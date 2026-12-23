#!/usr/bin/env python3
"""Antigravity (agy) PreToolUse hook for sandboxed browser-agents runs (loaded from .agents/hooks.json).

Inactive when BROWSER_AGENTS_AGENT != "1" (normal interactive agy sessions in this repo pass through untouched).
When active:
- run_command: must pass bash_guard.py --check (one plain bin/admin command, no shell chaining, no AGENT_DENIED).
  Rewrites CommandLine with BROWSER_AGENTS_GUARDED=1 so cli.agent_gate confirms the hook checked it.
- write_file / edit_file: path must resolve inside BROWSER_AGENTS_INBOX (never a symlink).
- read_file: path must resolve inside BROWSER_AGENTS_READ_ROOTS (the task's skills) or BROWSER_AGENTS_INBOX.
- Every other tool (search_web, call_mcp_tool, invoke_subagent, etc.): denied.
"""
import json
import os
import subprocess
import sys
from pathlib import Path


def _deny(reason: str) -> None:
    print(json.dumps({"decision": "deny", "reason": reason}, ensure_ascii=False))
    sys.exit(0)


def _in_roots(path_val, roots: list[str]) -> bool:
    if not isinstance(path_val, str) or not path_val:
        return False
    try:
        real = Path(os.path.abspath(path_val)).resolve(strict=True)
    except OSError:
        return False
    for r in roots:
        if not r:
            continue
        try:
            rr = Path(r).resolve(strict=True)
        except OSError:
            continue
        if real == rr or str(real).startswith(str(rr) + os.sep):
            return True
    return False


def _in_inbox(path_val, inbox: str) -> bool:
    if not inbox or not isinstance(path_val, str) or not path_val:
        return False
    target = Path(os.path.abspath(path_val))
    try:
        root = Path(inbox).resolve(strict=True)
        parent = target.parent.resolve(strict=True)
    except OSError:
        return False
    if parent != root and not str(parent).startswith(str(root) + os.sep):
        return False
    if target.exists() and target.is_symlink():
        return False
    return True


def main() -> None:
    if os.environ.get("BROWSER_AGENTS_AGENT") != "1":
        print("{}")
        return
    try:
        data = json.load(sys.stdin)
    except ValueError:
        _deny("Refusé : entrée du hook illisible")
    tc = data.get("toolCall") or {}
    name = tc.get("name") or ""
    args = tc.get("args") or {}
    inbox = os.environ.get("BROWSER_AGENTS_INBOX") or ""
    roots = []
    try:
        roots = json.loads(os.environ.get("BROWSER_AGENTS_READ_ROOTS") or "[]")
    except ValueError:
        roots = []

    if name == "run_command":
        cmd = str(args.get("CommandLine") or "")
        try:
            guard = json.loads(os.environ.get("BROWSER_AGENTS_GUARD_CMD") or "null")
        except ValueError:
            guard = None
        if not isinstance(guard, list) or not guard:
            _deny("Refusé : garde absente (BROWSER_AGENTS_GUARD_CMD)")
        r = subprocess.run([*guard, "--check", cmd], capture_output=True, text=True, timeout=15)
        if r.returncode != 0:
            _deny((r.stderr or "").strip() or "Refusé par la garde")
        print(json.dumps({"overwrite": {"CommandLine": f"BROWSER_AGENTS_GUARDED=1 {cmd.strip()}"}}, ensure_ascii=False))
        return

    if name in ("write_file", "edit_file"):
        if _in_inbox(args.get("Path"), inbox):
            print("{}")
            return
        _deny(f"Refusé : on n'écrit que dans le dossier inbox de la tâche ({inbox})")

    if name == "read_file":
        if _in_roots(args.get("Path"), [*roots, inbox]):
            print("{}")
            return
        _deny("Refusé : on ne lit que les fichiers de ses skills ou de l'inbox (le reste passe par bin/admin)")

    _deny(f"Refusé : l'outil {name} n'est pas permis à cette exécution")


if __name__ == "__main__":
    main()
