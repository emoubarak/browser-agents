"""The bot keeps what needs a quick answer; the app has the rest. Every action route of the page has its button in the bot, or
a written reason why the phone does without. A new route fails here until it is given one or the other."""
from pathlib import Path

from browsie import app, telegram

# route -> the bot's callback codes that do the same thing (telegram.on_tap)
MIRROR = {
    "POST /api/tasks": ["dok"],
    "POST /api/tasks/{task_id}/launch": ["tL"],
    "POST /api/tasks/{task_id}/followup": ["tc"],
    "POST /api/tasks/{task_id}/sendback": ["tc"],
    "POST /api/tasks/{task_id}/ignore": ["ti", "tix"],
    "POST /api/tasks/{task_id}/done": ["tf"],
    "POST /api/tasks/{task_id}/finish": ["tV", "tVx"],
    "POST /api/tasks/{task_id}/stop": ["tS", "tSx"],
    "POST /api/tasks/{task_id}/sign": ["tG", "tGx"],
    "POST /api/tasks/{task_id}/refuse": ["tc", "ti"],   # with the reason as a text, or without one
    "POST /api/asks": ["aC", "aR"],   # and any text typed outside a question (on_text)
    "POST /api/asks/{aid}/create": ["ac"],
    "POST /api/asks/{aid}/as-written": ["aT"],
    "POST /api/asks/{aid}/cancel": ["aX"],
    "POST /api/asks/{aid}/account": ["aP"],
}
SETUP = "setting an agent up, done in the app (its page works on a phone): the bot only answers what cannot wait"
TIDY = "tidying up or planning, done in the app: nothing waits for it"
WITHOUT = {   # what the phone does without, and why
    "DELETE /api/tasks/{task_id}": TIDY,
    "POST /api/schedules": "said in the sentence (« every Monday at 8:30 »): the bot plans it from there",
    "PATCH /api/schedules/{sid}": TIDY,
    "POST /api/schedules/{sid}/run": TIDY,
    "DELETE /api/schedules/{sid}": TIDY,
    "POST /api/memory": TIDY,
    "PUT /api/memory/{mid}": TIDY,
    "DELETE /api/memory/{mid}": TIDY,
    "DELETE /api/memory": TIDY,
    "DELETE /api/cooldowns/{site}": "« Done » on the blocked task lifts its site's pause; the list of paused sites is in the app",
    "POST /api/profiles": SETUP,
    "POST /api/accounts": SETUP,
    "DELETE /api/accounts/{identity}/{site}": "it erases a sign-in: never from a chat",
    "PUT /api/accounts/{identity}/{site}": SETUP,
    "PUT /api/profiles/{name}/client": SETUP,
    "PUT /api/profiles/{name}/accounts": SETUP,
    "PUT /api/profiles/{name}/watch": SETUP,
    "PUT /api/profiles/{name}/undercover": SETUP,
    "POST /api/undercover/check": "trying the proxy login again, beside where it is typed",
    "POST /api/profiles/{name}/reconnect": SETUP,
    "POST /api/profiles/{name}/start": "a task starts its agent's browser by itself",
    "POST /api/profiles/{name}/stop": "an unused browser goes to sleep by itself",
    "POST /api/profiles/{name}/rename": SETUP,
    "DELETE /api/profiles/{name}": "it erases logins: never from a chat",
    "POST /api/tasks/{task_id}/edit": "correcting a prepared text needs a field already filled with it, which a chat has not: the page does it on the phone too",
    "PUT /api/profiles/{name}/skills": "a list of checkboxes over dozens of skills: a PC setting",
    "POST /api/profiles/{name}/export": "a zip of the profile's logins to download: a PC file",
    "PUT /api/profiles/{name}/avatar": "an image to pick and crop: the back-office page does it on the phone too (its picker opens the gallery or the camera)",
    "PUT /api/profiles/{name}/tags": "filing a profile under a category: tidying the back-office list, done on the page (it works on the phone too)",
    "PUT /api/profiles/{name}/appearance": "orb color, badge mode and vector mark: visual back-office customization (works on phone web UI too)",
    "POST /api/sample": "the first minute with the app (the welcome screen's « Try a sample task »): before Telegram is even set up",
    "PUT /api/settings": "API keys and the bot's own token: never typed into a chat that keeps them (and the bot may be what is being set)",
    "PUT /api/tasks/{task_id}/autofinish": "letting a task finish without asking: chosen in the app; the bot's way is one tap on « Approve and post »",
    "POST /api/uploads": "handing files to a task: done in the app, on the phone too (its picker opens the gallery or the camera)",
    "DELETE /api/uploads/{uid}": "taking off a file before it is sent: same box of the app",
    "PUT /api/plus": "starting, paying or stopping the AI included: a payment page to open, done in the app (it works on the phone too)",
    "POST /api/plus/code": "a code that gives what is left of the AI included: never in a chat that keeps it",
    "PUT /api/config": "editing config.toml engines and default click/run models: structured form done in the back-office Settings",
}


def test_every_action_of_the_page_is_in_the_bot():
    routes = {f"{m} {r.path}" for r in app.app.routes for m in getattr(r, "methods", ()) or ()
              if m in ("POST", "PUT", "PATCH", "DELETE") and r.path.startswith("/api/")}
    missing = routes - set(MIRROR) - set(WITHOUT)
    assert not missing, f"back-office actions with no Telegram equivalent (add them to MIRROR or WITHOUT): {sorted(missing)}"
    assert not (set(MIRROR) | set(WITHOUT)) - routes, "routes that no longer exist: remove them from here"
    src = Path(telegram.__file__).read_text()
    for route, codes in MIRROR.items():
        for code in codes:
            assert f'"{code}"' in src, f"{route}: the button {code} no longer exists in telegram.py"
