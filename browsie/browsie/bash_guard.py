"""PreToolUse hook of the runs « Lancer avec » starts (launcher.py passes it with --settings): a Bash command must be
ONE `bin/admin` command and nothing the host shell would run around it. `$(...)`, backticks, `|`, `;`, `&`, `>`, `<`
outside single quotes run on this machine before `admin exec` sends anything to the task's isolated terminal, so a
page that talks the agent into `bin/admin exec N -- echo $(cat .env)` would read the host. Inside single quotes all
of them are fine: that text goes to the terminal untouched. Exit 2 refuses the call (the reason goes to the model).
Run with `python3 -I`: stdlib only.

The same check guards opencode and pi (« Lancer avec » OpenRouter, Opencode or a local model, issue #3): their own
hooks (guard/opencode/index.js, guard/pi.ts) call `bash_guard.py --check COMMAND` before each shell command, and admin
refuses to run in such a run unless the hook passed it (cli.agent_gate)."""
import json
import shlex
import sys

PREFIX = "bin/admin"
# what a launched run never runs (any harness): start a harness again (around the cap and the claim), touch the services,
# plan tasks of its own or widen what it may reach. launcher.DENIED (Claude Code) and cli.agent_gate (every harness) read it
AGENT_DENIED = ("claude", "daemon", "start", "open", "serve", "build", "profile", "reconcile", "task add", "task followup", "task autofinish", "ask", "schedule",
                "cooldown", "egress", "brain", "skill", "mcp", "install", "uninstall")
OUTSIDE = set("|;&<>()`$\n\r")   # what the host shell acts on outside quotes
GLOB = set("*[")                  # expanded into the HOST's file names (a `?` too, except in a URL)
IN_DOUBLE = set("`$")            # still expanded inside double quotes
# Claude Code itself refuses (in « don't ask » mode, with no word why) a quoted line that starts with `#`: a Markdown
# heading. Said here instead, with the way out: the text in a file of the task's inbox, passed as @FILE (cli.arg_text).
HEADING = ("une ligne qui commence par « # » (titre Markdown) fait refuser toute la commande par Claude Code : écris le "
           "texte avec l'outil Write dans un nouveau fichier du dossier inbox de la tâche (voir tes consignes) et passe "
           "@ce-fichier à admin")


def problem(cmd: str) -> str | None:
    """None when the host shell can only run `bin/admin` with literal arguments, else why not (in French)."""
    cmd = cmd.strip()
    if cmd != PREFIX and not cmd.startswith(PREFIX + " "):
        return "seules les commandes `bin/admin` sont permises, seules"
    quote, i, token = "", 0, ""   # token: the current word so far (to tell a URL's `?` from a glob)
    while i < len(cmd):
        c = cmd[i]
        token = "" if (c in " \t" and not quote) else token + c
        if quote and c == "\n" and cmd[i + 1:].lstrip(" \t").startswith("#"):
            return HEADING
        if quote == "'":
            if c == "'":
                quote = ""
        elif c == "\\":
            i += 1   # the next character is literal
        elif quote == '"':
            if c in IN_DOUBLE:
                return f"« {c} » entre guillemets doubles est interprété par la machine : mets la commande entre guillemets simples"
            if c == '"':
                quote = ""
        elif c in "'\"":
            quote = c
        elif c in GLOB or (c == "?" and not token.lstrip("'\"").startswith(("http://", "https://"))) or (c == "~" and token == "~"):
            return (f"« {c} » hors guillemets est remplacé par des fichiers de la machine : "
                    "mets l'argument entre guillemets simples")
        elif c in OUTSIDE:
            return (f"« {c.strip() or 'retour à la ligne'} » hors guillemets s'exécute sur la machine : "
                    "une seule commande bin/admin, et pour le terminal tout entre guillemets simples "
                    "(bin/admin exec N -- 'a | b')")
        i += 1
    if quote:
        return "guillemet non fermé"
    try:
        words = shlex.split(cmd)[1:]
    except ValueError:
        return "commande illisible"
    for denied in AGENT_DENIED:
        if words[:len(denied.split())] == denied.split():
            return f"`bin/admin {denied}` n'est pas permis à une exécution lancée depuis le back-office"
    return None


def main() -> None:
    if sys.argv[1:2] == ["--check"]:   # opencode's plugin and pi's extension: the command as one argument, no JSON
        why = problem(" ".join(sys.argv[2:]))
        if why:
            print(f"Refusé : {why}.", file=sys.stderr)
            sys.exit(2)
        return
    try:
        data = json.load(sys.stdin)
    except ValueError:
        print("entrée du hook illisible", file=sys.stderr)
        sys.exit(2)
    if data.get("tool_name") != "Bash":
        return
    why = problem(str((data.get("tool_input") or {}).get("command") or ""))
    if why:
        print(f"Refusé : {why}.", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
