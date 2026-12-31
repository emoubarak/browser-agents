"""One pair of hands on a page (#29): while a person has the page a task waits on, the run that is still going keeps off it.

The take-over page tells the host it is open at each of its calls (remote.hold), the full browser is seen by its connection. A mark is
a file, `data/hands/<task>`: its date is the last sign of the person. The person typed their name in a sign-in page while the AI read it
again, which emptied the fields, then typed in them too (trial of 31/12/2026)."""
import time

from .runtime import DATA

HELD_S = 20   # the take-over page calls every few seconds; closed, it says so (clear)
WAITING = ("login", "captcha", "2fa", "bloque", "a_valider")   # the page is the person's to deal with
SAID = ("the user has this page open and is doing the step themselves: nothing was done on it. End your run here and leave the status "
        "as it is: you are started again after their step")


def mark(tid: int) -> None:
    try:
        folder = DATA / "hands"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / str(int(tid))).touch()
    except OSError:
        pass   # a full disk never takes the page away from the person


def clear(tid: int) -> None:
    (DATA / "hands" / str(int(tid))).unlink(missing_ok=True)


def held(t, novnc_port: int | None = None) -> bool:
    """A person has this task's page now."""
    if t["status"] not in WAITING:
        return False
    try:
        if time.time() - (DATA / "hands" / str(t["id"])).stat().st_mtime < HELD_S:
            return True
    except OSError:
        pass
    if not novnc_port:
        return False
    from .orphans import viewer_ports
    from .runtime import media_port
    return bool({novnc_port, media_port(novnc_port)} & viewer_ports())
