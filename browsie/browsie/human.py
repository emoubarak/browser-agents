"""What a human does on a waiting task, the same from every place (the back-office, the take-over page, Telegram):
a login, captcha, 2FA or blocked page done by hand or skipped, a final click done, a result accepted.

Every one of them puts a pilot back on the task, so it never stays « en cours » with nobody driving it: its harness is asked
again (the task's engine, else the instance's default), or, when a run is still finishing its turn, told to go on at
the end of it (a follow-up). « Skip » on a task that is only a sign-in ends the task instead: no pilot is put
back on it. Ending a task is a wish (`wish='termine'`): the host ends it the normal way (cookies kept,
browser copy released, phone told), so the back-office, which runs nothing, can ask for it too."""
import re
import time

from . import db
from .runtime import INSTANCE
from .service import Refused, site_of, source_label

GO_ON = "Pick the task up where it left off."   # ends a note with nothing in it but « go on » (launcher.taken_up)
HUMAN_STEPS = ("login", "captcha", "2fa", "bloque")   # « C'est fait » and « Ignorer » apply
# the step's name in a sentence (cli.py says « resumed after <step> »; the task's detail says « <step> done by hand » or « <step> skipped »)
STEP_FR = {"login": "login", "captcha": "captcha", "2fa": "2FA code", "bloque": "blocked site"}
IGNORED = """create table if not exists ignored_sites (instance text not null, task_id integer not null, site text not null,
  at real not null, primary key (instance, task_id, site))"""


def _shared():
    con = db.shared()
    con.execute(IGNORED)
    return con


def ignored_sites(tid: int) -> set[str]:
    """Sites the human chose to skip on this task: its reads and steps leave them out."""
    sh = _shared()
    try:
        return {r[0] for r in sh.execute("select site from ignored_sites where instance=? and task_id=?", (INSTANCE, tid))}
    finally:
        sh.close()


def _task(con, tid: int):
    t = con.execute("select * from tasks where id=?", (tid,)).fetchone()
    if not t:
        raise Refused(f"task #{tid} not found")
    return t


def step_site(t) -> str:
    """The site of the human step: the first address in its detail (« login needed on https://… », or the French
    « connexion requise sur https://… » of an older row)."""
    m = re.search(r"https?://\S+", t["detail"] or "")
    return site_of(m.group(0).rstrip(":;,)")) if m else ""


def _give_back(tid: int) -> None:
    """The take-over page's hold on the tab (its phone size and browser, the translated text) goes before the pilot comes back,
    whichever place the human tapped in (Telegram, the back-office, the take-over page): the reconciler's sweep would do it
    within 3 s, a pilot started from a terminal reads sooner. A process with no take-over session has nothing to drop."""
    try:
        from . import remote
        remote.drop(tid)
    except Exception:
        pass


def terminal_drives(con, t) -> bool:
    """Its pages were read or driven from a terminal since the last AI of ours on it, if any (#49): one started on it would
    take the page the terminal is about to read. Every run leaves a `launch` event when it ends, after its own steps: a
    step later than that one came from a terminal. A connected app's task is connected.drives."""
    from . import connected
    if t["launch"] in ("demandee", "en_cours") or connected.name_of(t["created_by"]):
        return False
    last = con.execute("select kind from events where task_id=? and kind in ('read','jev','launch') order by id desc limit 1",
                       (t["id"],)).fetchone()
    return bool(last) and last[0] != "launch"


def resume_pilot(con, t, why: str, source: str, note: str = "") -> str:
    """The task's harness takes it up again (its engine, else the instance's default), unless a connected app or a
    terminal drives the task. Returns the line said back to the human (no commit)."""
    from . import connected
    if connected.drives(t):   # its pilot is the person's own AI: a second one would take its page
        return connected.leave_note(con, t, note or f"{why}. {GO_ON}")
    if terminal_drives(con, t):
        db.add_event(con, t["id"], "note", f"No AI started: this task is driven from a terminal ({source_label(source)})")
        return "No AI was started: go on from your terminal."
    from .launcher import engine_entry, resume_engine, local_key
    engine = local_key(t["launch_engine"]) if engine_entry(t["launch_engine"]) else resume_engine()
    entry = engine_entry(engine)
    if not entry:
        return ""
    from .decision import conflict
    why_not = conflict(entry, t["decision_engine"])
    if why_not:   # e.g. a Qwen and a local decision model on one GPU: say it, launch nothing
        db.add_event(con, t["id"], "launch", f"No automatic restart: {why_not}")
        return f"No automatic restart: {why_not}."
    note = note or f"{why}. {GO_ON}"
    if t["launch"] in ("demandee", "en_cours"):   # its run is still going: it gets the note when its turn ends
        pending = f"{t['followup']}\n\n{note}" if t["followup"] else note
        con.execute("update tasks set followup=? where id=?", (pending, t["id"]))
        at = db.waiting_until(t)
        if at:   # Claude's usage limit: the run starts after the reset (a manual Run in the back-office starts it now)
            when = db.waiting_text(at)
            db.add_event(con, t["id"], "launch", f"The run starts after Claude's usage limit resets, at {when} "
                         f"({source_label(source)})")
            return f"The run starts after Claude's usage limit resets, at {when}."
        db.add_event(con, t["id"], "launch", f"The run will take it up at the end of its turn ({source_label(source)})")
        return "The run will pick the task up at the end of its turn."
    con.execute("update tasks set launch='demandee', launch_engine=?, launch_at=? where id=?",
                (engine, time.time(), t["id"]))
    db.add_event(con, t["id"], "launch", f"Restarted from {source_label(source)}: {entry['label']}")
    return f"{entry['label']} resumes the task."


def step_done(con, tid: int, source: str) -> str:
    """« C'est fait » on a login, captcha, 2FA or blocked page: the task goes on, a pilot with it. A blocked site the
    human got through has its pause lifted (else the next step would be refused)."""
    t = _task(con, tid)
    if t["wish"]:
        raise Refused(f"task #{tid}: a request is already in progress")
    _not_signing(t)
    if t["status"] not in HUMAN_STEPS:
        raise Refused(f"task #{tid}: nothing to resume ({_fr(t['status'])})")
    site = step_site(t)
    if t["status"] == "bloque" and site:
        from .service import clear_cooldown
        clear_cooldown(site)
    why = f"{STEP_FR[t['status']]} done by hand{f' on {site}' if site else ''}"
    _give_back(tid)
    if t["status"] == "login" and site:
        from .service import SAID, add_account, note_signed
        note_signed(con, t["identity"], [site, SAID + site])
        add_account(con, t["identity"], site)
    con.execute("update tasks set status='en_cours', detail=?, updated_at=? where id=?", (why, time.time(), tid))
    db.add_event(con, tid, "status", f"en_cours {why} (from {source_label(source)})")
    if t["status"] == "login" and _sign_in_only_goal(t) and not t["followup"] and t["launch"] not in ("demandee", "en_cours"):
        # nothing else was asked: no AI is started to look at a page the person just used (20 s of « Working... », trial of 31/12/2026)
        con.execute("update tasks set result=?, wish='termine' where id=?",
                    (f"You said you are signed in{f' to {site}' if site else ''}. Write below what to do there.", tid))
        con.commit()
        return f"{why[0].upper()}{why[1:]}."
    said = resume_pilot(con, t, why, source)
    con.commit()
    return f"{why[0].upper()}{why[1:]}. {said}".strip()


def _not_signing(t) -> None:
    from .signing import busy
    if busy(t):
        raise Refused(f"task #{t['id']}: you approved it, its button is being pressed")


def _is_sample(t) -> bool:
    try:
        return t["launch_engine"] == "sample"
    except (IndexError, KeyError):
        return False


def _end_sample(con, tid: int, source: str) -> str:
    """« Skip » or « Can't do it » on the sample task (sample.py): a script has nobody to hand the page back to, so it ends there."""
    from .service import request_stop
    said = "The sample stopped before the last click: no order was placed."
    _give_back(tid)
    con.execute("update tasks set result=?, final_click='' where id=?", (said, tid))
    request_stop(con, tid, source)
    return said


def _sign_in_only_goal(t) -> bool:
    """The goal is exactly « Sign in to SITE » / « Log back in to SITE »: without the site it has nothing left to do
    (a plain task can carry that goal without ever getting a « watch » event)."""
    try:
        return just_sign_in(t["goal"])
    except (IndexError, KeyError):
        return False


def just_sign_in(goal: str) -> bool:
    return bool(re.fullmatch(r"(?:Sign in|Log back in) to \S+", (goal or "").strip()))


def sign_in_only(con, t) -> bool:
    """A task that is only « sign in to SITE »: either that exact goal, or a reconnect of a watched account
    (service.reconnect_profile, the bell) not given to an AI since."""
    if _sign_in_only_goal(t):
        return True
    return not t["launch"] and bool(con.execute("select 1 from events where task_id=? and kind='watch'", (t["id"],)).fetchone())


def ignore(con, tid: int, source: str) -> str:
    """« Ignorer »: the human will not do this step; the task goes on without that site (its pages are skipped). On
    a_valider: the final click will not be made (nothing is sent); the IA goes on with what is left of the goal (the
    next directory, the next post), else ends the task saying what was not done."""
    t = _task(con, tid)
    if t["wish"]:
        raise Refused(f"task #{tid}: a request is already in progress")
    _not_signing(t)
    if _is_sample(t) and t["status"] in db.NEEDS_HUMAN:
        return _end_sample(con, tid, source)
    if t["status"] == "a_valider":
        click = final_click(t)
        why = f"{f'click “{click}”' if click else 'final click'} skipped by you: nothing is sent"
        note = (f"The user will not make the prepared {f'click “{click}”' if click else 'final click'} ({t['detail'] or 'to review'}): "
                "do not make it and do not ask for it again. If another part of the task is left, carry on with it; otherwise "
                "end the task (`admin task result` then `annulee`) saying what was not done.")
        _give_back(tid)
        con.execute("update tasks set status='en_cours', detail=?, final_click='', updated_at=? where id=?",
                    (why, time.time(), tid))
        db.add_event(con, tid, "status", f"en_cours {why} (from {source_label(source)})")
        said = resume_pilot(con, t, why, source, note)
        con.commit()
        return f"{why[0].upper()}{why[1:]}. {said}".strip()
    if t["status"] not in HUMAN_STEPS:
        raise Refused(f"task #{tid}: nothing to skip ({_fr(t['status'])})")
    site = step_site(t)
    if sign_in_only(con, t):   # nothing but the sign-in was asked: without it nothing is left, and no AI is behind it
        from .service import request_stop
        why = f"{STEP_FR[t['status']]} skipped{f' on {site}' if site else ''}: the task ends here"
        _give_back(tid)
        con.execute("update tasks set result=iif(result='', ?, result) where id=?",
                    (f"You did not sign in{f' to {site}' if site else ''}.", tid))
        db.add_event(con, tid, "status", f"annulee {why} (from {source_label(source)})")
        request_stop(con, tid, source)
        return f"Not signed in{f' to {site}' if site else ''}. The task is ending."
    if site:
        sh = _shared()
        try:
            sh.execute("insert or ignore into ignored_sites (instance, task_id, site, at) values (?, ?, ?, ?)",
                       (INSTANCE, tid, site, time.time()))
            sh.commit()
        finally:
            sh.close()
    why = f"{STEP_FR[t['status']]} skipped{f' on {site}' if site else ''}: the task goes on without this site"
    _give_back(tid)
    con.execute("update tasks set status='en_cours', detail=?, updated_at=? where id=?", (why, time.time(), tid))
    db.add_event(con, tid, "status", f"en_cours {why} (from {source_label(source)})")
    said = resume_pilot(con, t, why, source)
    con.commit()
    return f"{why[0].upper()}{why[1:]}. {said}".strip()


def finish(con, tid: int, source: str) -> str:
    """The final click done by hand (« J'ai cliqué « Submit » », else « C'est fait »), « Valider » on a result to check: the task ends « terminé » through
    the host (launcher.wishes), with a result saying what the human did when the task had none."""
    t = _task(con, tid)
    if t["status"] not in ("a_valider", "a_verifier"):
        raise Refused(f"task #{tid}: nothing to approve ({_fr(t['status'])})")
    if t["wish"]:
        raise Refused(f"task #{tid}: a request is already in progress")
    _not_signing(t)
    if t["status"] == "a_valider":
        click = final_click(t)
        why = f"click “{click}” done by hand" if click else "last click done by hand"
        result = f"Done by hand by you ({t['detail'] or why})." if not t["result"] else after_the_click(t["result"], click) if click else ""
        if click:
            from . import memory
            memory.sent(con, t, click)
    else:
        why, result = "result approved by you", ""
    con.execute("update tasks set wish='termine', detail=?, result=iif(?='', result, ?), updated_at=? where id=?",
                (why, result, result, time.time(), tid))
    db.add_event(con, tid, "note", f"{why[0].upper()}{why[1:]} (from {source_label(source)})")
    con.commit()
    return f"{why[0].upper()}{why[1:]}: the task is ending."


def after_the_click(result: str, click: str) -> str:
    """What Browsie wrote before the last click (« nothing is published yet ») stayed as the answer of a task whose post was online
    (two beginners checked again and again, 31/12/2026): the click comes first, the rest is told as older."""
    return f"**You pressed “{click}”.** What Browsie wrote just before:\n\n{result}"


NO_PAGE = "nothing prepared in the browser"   # the head of an a_valider detail set with --no-page (cli.py)
NO_PAGE_FR = "rien de préparé dans le navigateur"   # the same head in a row written before the English wording
SEND_BACK = "Hand back to the AI"
SIGNED_IN = "I'm signed in"


def final_click(t) -> str:
    """The site's own label of the click left to the human (`admin task set N a_valider --click`, or the final click
    `admin click` refused), "" when nobody said it."""
    try:
        return (t["final_click"] or "").strip()[:40]
    except (IndexError, KeyError):
        return ""


# why a human cannot do the step: what « Can't do it » offers, before a free text
REASONS = {"login": ["I don't have the password", "The site refuses my login", "I don't have an account there"],
           "captcha": ["The captcha keeps coming back", "The captcha does not load"],
           "2fa": ["I did not get a code", "The code is refused"],
           "bloque": ["The check never passes", "The page does not load"],
           "a_valider": ["Something is wrong on the page", "The button does not work", "I don't want to send this"],
           "a_verifier": ["The result is wrong", "Something is missing"]}


def actions(t, site: str = "") -> dict:
    """What a waiting task asks of the human and what its buttons say: the one source the take-over page, the
    back-office and Telegram draw from (never « C'est posté » on a form, a listing or a cart).
    todo: the sentence above the page; done: the main button ("" = none); confirm: its question; skip: « Ignorer »
    applies (on a_valider too: the click is not made), skip_confirm: its question; back: « Renvoyer à l'IA » applies (any human step: the IA takes the page back with what the human says);
    back_hint: the placeholder of that text; reasons: the usual ones, one tap each (« Can't do it »); click: the site's own
    label of the final click; nopage: an a_valider with nothing in the browser (--no-page): the page
    shows the result to copy instead of the tab. A row with `terminal` set (terminal_drives) promises no AI."""
    status, on = t["status"], f"on {site}" if site else "on the site"
    try:
        terminal = t["terminal"]
    except (IndexError, KeyError):
        terminal = False
    out = {"todo": "", "done": "", "confirm": "", "skip": status in db.NEEDS_HUMAN, "back": status in db.NEEDS_HUMAN,
           "skip_confirm": ("This task only asks for this sign-in: skipping it ends the task."
                            if _sign_in_only_goal(t) else
                            "The task goes on without this site: what was to be done there will not be done."),
           "back_hint": "What is wrong or what is left to do (e.g. “use the Google account instead”)"}
    out["reasons"] = REASONS.get(status, [])
    out["click"] = final_click(t) if status == "a_valider" else ""
    if status in HUMAN_STEPS:
        out["todo"] = {"login": f"Sign in {f'to {site}' if site else 'on the site'}, then tap “{SIGNED_IN}”.",
                       "captcha": f"Solve the captcha {on}, then tap “Done”.",
                       "2fa": f"Enter the code you received (SMS or app) {on}, then tap “Done”.",
                       "bloque": f"{(site or 'The site')[0].upper() + (site or 'The site')[1:]} has blocked the task's browser: "
                                 "pass the check yourself, then tap “Done”; or “Skip” to continue without this site."}[status]
        after = "No AI is started: go on from your terminal." if terminal else "The AI resumes the task."
        out.update(done=SIGNED_IN if status == "login" else "Done", confirm=f"Step “{STEP_FR[status]}” done by hand? {after}")
    elif status == "a_valider":
        click = final_click(t)
        if (t["detail"] or "").startswith((NO_PAGE, NO_PAGE_FR)):
            out["todo"] = "Nothing to click in the browser: use the text of the result, then tap “Done”."
            out["nopage"] = True
            out.update(done="Done", confirm="Done on your side? The task ends.")
        elif click:
            out["todo"] = f"Check the page, click “{click}” yourself, then tap “Done”."
            out.update(done="Done",
                       confirm=f"Did you click “{click}”? The task ends. This button sends nothing.")
        else:
            out["todo"] = "Check the page, make the last click yourself (send, publish…), then tap “Done”."
            out.update(done="Done", confirm="Did you make the last click on the site? The task ends. "
                                            "This button sends nothing.")
        from .signing import shown
        try:
            out["sign"], unsure = shown(t), t["signing"] == "unsure"
        except (KeyError, IndexError):   # a row read before the column was there
            out["sign"], unsure = None, False
        if out["sign"]:
            out["todo"] = f"“{out['sign']['approve']}” in the conversation does it. Or click “{click}” here yourself, then tap “Done”."
        if unsure:   # pressed once: only eyes can tell
            out["todo"] = f"“{click}” was pressed, but the site did not confirm it. Take over to look, then tap “Done” if it went through."
            out["confirm"] = "Did it go through on the site? The task ends. This button sends nothing."
        if not out["sign"] and (t["detail"] or "").startswith(("Nothing was sent", "The button was pressed")):
            out["todo"] = t["detail"]   # why the signature did not end it: on the card, not only in the timeline
        out["skip_confirm"] = ("You will not make this click: nothing is sent. The AI carries on with the task if anything "
                               "else is left, otherwise it closes it saying what was not done.")
        if terminal:
            out["skip_confirm"] = "You will not make this click: nothing is sent. No AI is started: go on from your terminal."
        if _is_sample(t):
            out["skip_confirm"] = "You will not make this click: no order is placed, and the sample ends."
            out["back"] = False   # no AI behind it to hand the page back to: « Skip » ends it
        out["back_hint"] = "What is wrong or what is left to do (e.g. “use the Home category”, “I published the first one, do the rest”)"
    elif status == "a_verifier":
        out["todo"] = "Read the result, then tap “Done”."
        out.update(done="Done", confirm="Is the result right? The task ends as “done” without a check by the AI.")
    return out


def _cannot(t, text: str) -> str:
    """What the AI is told when the human answers « Can't do it »: why, and that asking for the same thing again is no answer."""
    text = text.strip()
    text += "" if text[-1:] in ".!?" else "."
    if t["status"] == "a_valider":
        click = final_click(t)
        return (f"The user stopped at the final click{f' (“{click}”)' if click else ''} and did not confirm it. Their words: {text} "
                "The click may have been made all the same: read the page first, and if it went through, never do it or ask for it "
                "again. If something is to be put right, do it and stop at the same point; if they do not want it, or it cannot be put "
                "right, carry on with what is left or end the task saying what was not done.")
    if t["status"] == "a_verifier":
        return f"The user does not accept the result. Their words: {text}"
    site = step_site(t)
    return (f"The user could not do this step ({STEP_FR.get(t['status'], t['status'])}{f' on {site}' if site else ''}). Their words: {text} "
            "Do not ask for the same step again as it is: find another way, carry on with what does not need it, or end the "
            "task saying what was not done.")


def send_back(con, tid: int, text: str, source: str, engine: str = "", cant: bool = False, files: list | None = None) -> str:
    """« Renvoyer à l'IA » on a waiting task: what the human says goes to the IA (a consigne) and the task is
    « en cours » again, so the page stops offering « C'est fait » while the IA works on it (task 114 was sent back
    four times while still « à valider »). `cant`: the human answers « Can't do it », `text` is why. On a task a terminal
    drives, the words are kept for it and no AI is started. Returns the line said back."""
    t = _task(con, tid)
    if t["status"] not in db.NEEDS_HUMAN:
        raise Refused(f"task #{tid}: nothing to send back ({_fr(t['status'])}); an instruction is enough")
    if t["wish"]:
        raise Refused(f"task #{tid}: a request is already in progress")
    _not_signing(t)
    if _is_sample(t):
        return _end_sample(con, tid, source)
    from .service import keep_for_terminal, request_followup
    if cant and not text.strip():
        raise Refused("say why first")
    terminal = terminal_drives(con, t)
    said = "not done by you" if cant else "kept for your terminal" if terminal else "handed back to the AI"
    why = f"{said} ({STEP_FR.get(t['status'], 'to review')}): {' '.join(text.split())[:160]}"
    _give_back(tid)
    # one transaction: the status first, then the consigne (request_followup commits both), so a run the launcher
    # starts on it never sees « a_valider » with its consigne; the click label goes (the next a_valider names its own)
    con.execute("update tasks set status='en_cours', detail=?, final_click='', updated_at=? where id=?",
                (why, time.time(), tid))
    db.add_event(con, tid, "status", f"en_cours {why} (from {source_label(source)})")
    words = _cannot(t, text) if cant else text
    try:
        if terminal:
            keep_for_terminal(con, t, words, source, files)
            return "Kept for the terminal that drives this task: no AI was started."
        given_to = request_followup(con, tid, words, engine, source, files)   # checks the text and the engine
    except Exception:
        con.rollback()
        raise
    from . import connected
    if who := connected.name_of(given_to):
        return f"{who} goes on with your instruction." if connected.here(con, tid) else f"Kept for {who}: go back to it and tell it to continue."
    return "The AI resumes the task with your instruction."


def _fr(status: str) -> str:
    return db.status_label(status)
