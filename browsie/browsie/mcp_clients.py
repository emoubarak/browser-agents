"""How the user's own AI reaches `admin mcp`: the command for this machine, the lines each app wants, and `admin mcp install`, which
writes them where that is a plain settings file. Claude Code and Codex have a command for it, which is shown, never run: nothing here
starts an AI nor opens a file that holds its sign-in."""
import json
import os
import re
import shlex
import subprocess
import time
from pathlib import Path

from .runtime import CODE, DATA, HOME, in_mac_vm, in_wsl

NAME = "browsie"
ADMIN = CODE / "bin" / "admin"
DEFAULT_FOLDERS = ("Downloads", "Pictures", "Videos", "Desktop")


def _distro() -> str:
    """The name Windows gives to this Linux."""
    if os.environ.get("WSL_DISTRO_NAME"):
        return os.environ["WSL_DISTRO_NAME"]
    try:   # « \\\\wsl.localhost\\Ubuntu\\ »
        said = subprocess.run(["wslpath", "-w", "/"], capture_output=True, text=True, timeout=5).stdout
        return [x for x in said.strip().split("\\") if x][1]
    except (OSError, IndexError, subprocess.SubprocessError):
        return ""


def command() -> dict:
    """{command, args} as an app of this computer starts it: from Windows through WSL, from a Mac through the command install.sh left."""
    if in_wsl():
        name = _distro()
        return {"command": "wsl.exe", "args": [*(["-d", name] if name else []), "-u", Path.home().owner(), "--exec", str(ADMIN), "mcp"]}
    if in_mac_vm():   # the Mac's own home folder is not known in here
        return {"command": "/bin/sh", "args": ["-c", 'exec "$HOME/.browsie/admin" mcp']}
    home = [] if HOME == CODE else ["/usr/bin/env", f"BROWSIE_HOME={HOME}"]
    line = [*home, str(ADMIN), "mcp"]
    return {"command": line[0], "args": line[1:]}


def _block() -> str:
    return json.dumps({"mcpServers": {NAME: command()}}, indent=2)


def ways() -> list[dict]:
    """What the app shows to connect an AI: {id, name, text (to copy), how}."""
    c = command()
    line = shlex.join([c["command"], *c["args"]]) if not in_wsl() else " ".join([c["command"], *c["args"]])
    return [
        {"id": "claude-desktop", "name": "Claude Desktop", "text": _block(),
         "how": "In Claude: Settings, Developer, Edit Config. Paste this in the file, save it, then quit Claude and open it again."},
        {"id": "claude-code", "name": "Claude Code", "text": f"claude mcp add --scope user {NAME} -- {line}", "how": "Run this in a terminal, then start Claude Code again."},
        {"id": "cursor", "name": "Cursor", "text": _block(), "how": "In Cursor: Settings, MCP, Add new global MCP server. Paste this in the file and save it."},
        {"id": "codex", "name": "Codex", "text": f"codex mcp add {NAME} -- {line}", "how": "Run this in a terminal, then start Codex again."},
        {"id": "other", "name": "Another AI", "text": _block(), "how": "Any AI that takes MCP servers on this computer reads these lines."}]


def files() -> dict[str, Path]:
    """The settings files that are written by `install`: the apps that are here."""
    homes, found = [Path.home()], {}
    if in_wsl():
        homes = [p for p in Path("/mnt/c/Users").glob("*") if (p / "AppData").is_dir()] if Path("/mnt/c/Users").is_dir() else []
    for h in homes:
        spots = [h / "AppData/Roaming/Claude", *h.glob("AppData/Local/Packages/Claude_*/LocalCache/Roaming/Claude")] if in_wsl() else [h / ".config/Claude"]
        for d in spots:
            if _dir(d):
                found.setdefault("Claude Desktop", d / "claude_desktop_config.json")
        if _dir(h / ".cursor"):
            found.setdefault("Cursor", h / ".cursor" / "mcp.json")
    return found


def _dir(p: Path) -> bool:
    try:
        return p.is_dir()
    except OSError:   # another person's folder
        return False


def _write(path: Path, add: bool) -> str:
    """Browsie's entry in or out of one file; the rest of it stays. A file that does not read as JSON is left alone."""
    try:
        text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
        data = json.loads(text) if text.strip() else {}
        if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
            raise ValueError
    except (ValueError, OSError):
        return f"left as it is, it could not be read: {path}"
    servers = data.get("mcpServers", {})
    if add and servers.get(NAME) == command():
        return f"already there: {path}"
    if not add and NAME not in servers:
        return f"nothing to remove: {path}"
    if add:
        data["mcpServers"] = {**servers, NAME: command()}
    else:
        del servers[NAME]
    target = path.resolve()   # a link keeps pointing where it does
    tmp = target.with_name(f".{target.name}.{os.getpid()}")
    if text:
        target.with_name(f"{target.name}.before-browsie").write_text(text, encoding="utf-8")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if target.exists():
        tmp.chmod(target.stat().st_mode & 0o777)
    tmp.replace(target)
    return f"{'added to' if add else 'removed from'} {path}"


def install(add: bool = True) -> None:
    here = files()
    for app, path in here.items():
        print(f"{app}: {_write(path, add)}")
    if add:
        if here:
            print("Quit these apps and open them again.\n")
        for w in ways():
            if w["id"] in ("claude-code", "codex") or (w["id"] == "other" and not here):
                print(f"{w['name']}: {w['how']}\n\n{w['text']}\n")
    else:
        print("Claude Code: claude mcp remove --scope user browsie\nCodex: codex mcp remove browsie")


# ---- the files an AI may hand over --------------------------------------------------------------------------------------

def _user_folders() -> list[Path]:
    """Downloads, Pictures, Videos and Desktop, in the language of the computer; in WSL, those of Windows."""
    home = Path.home()
    if in_wsl():
        return [p / n for p in Path("/mnt/c/Users").glob("*") for n in DEFAULT_FOLDERS if _dir(p / "AppData")]
    named = {}
    try:
        for key, v in re.findall(r'^XDG_(\w+)_DIR="\$HOME/([^"]+)"', (home / ".config/user-dirs.dirs").read_text(), re.M):
            named[key] = home / v
    except OSError:
        pass
    return [named.get(key, home / n) for key, n in zip(("DOWNLOAD", "PICTURES", "VIDEOS", "DESKTOP"), DEFAULT_FOLDERS)]


def folders(said: str) -> list[Path]:
    """The folders of Settings (MCP_FOLDERS, separated by commas), else the usual ones."""
    given = [_local(x.strip()) for x in (said or "").split(",") if x.strip()]
    return [p.resolve() for p in given or _user_folders()]


def _local(path: str) -> Path:
    """A path as the person or their AI writes it: `~`, or « C:\\Users\\... » in WSL."""
    m = re.match(r"^([A-Za-z]):[\\/](.*)", path)
    if m and in_wsl():
        return Path(f"/mnt/{m[1].lower()}") / m[2].replace("\\", "/")
    return Path(path).expanduser()


def own_file(path: str, said: str = "") -> Path:
    """A file the connected AI may hand to a page: a page it reads could ask for a key or a password file, so only from the folders
    above, nothing hidden, no link that leads elsewhere, nothing of Browsie's own. ToolError says what to do."""
    from mcp.server.mcpserver.exceptions import ToolError
    if in_mac_vm():
        raise ToolError("on a Mac, Browsie cannot read your computer's files: ask the user to drop them in the task, in Browsie, then call wait")
    p, allowed = _local(path), folders(said)
    real = p.resolve()
    base = next((d for d in allowed if real.is_relative_to(d)), None)
    if not p.is_absolute() or base is None or real.is_relative_to(DATA.resolve()):
        raise ToolError(f"{path}: Browsie takes files from {', '.join(map(str, allowed))} only. The user can put the file there, drop it in the task in "
                        "Browsie, or add a folder in Settings")
    if any(part.startswith(".") for part in real.relative_to(base).parts):
        raise ToolError(f"{path}: hidden files are not taken")
    if not real.is_file():
        raise ToolError(f"{path}: no such file")
    return real
