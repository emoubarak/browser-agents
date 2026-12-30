"""Telegram mirrors the back-office in what it lets you do (not in everything it shows): every action route of the
page has its button in the bot, or a written reason why the phone does without. A new route fails here until it is
given one or the other."""
from pathlib import Path

from browsie import app, telegram

# route -> the bot's callback codes that do the same thing (telegram.on_tap)
MIRROR = {
    "POST /api/tasks": ["dok"],
    "POST /api/tasks/{task_id}/launch": ["tL", "ee", "eo", "kk"],
    "POST /api/tasks/{task_id}/followup": ["tc"],
    "POST /api/tasks/{task_id}/sendback": ["tc"],
    "POST /api/tasks/{task_id}/ignore": ["ti", "tix"],
    "POST /api/tasks/{task_id}/done": ["tf"],
    "POST /api/tasks/{task_id}/finish": ["tV", "tVx"],
    "POST /api/tasks/{task_id}/stop": ["tS", "tSx"],
    "DELETE /api/tasks/{task_id}": ["tD", "tDx"],
    "DELETE /api/cooldowns/{site}": ["cdc", "cdx"],
    "POST /api/schedules": ["dW", "dw"],
    "PATCH /api/schedules/{sid}": ["sP"],
    "POST /api/schedules/{sid}/run": ["sN"],
    "DELETE /api/schedules/{sid}": ["sD", "sDx"],
    "POST /api/profiles": ["np"],
    "PUT /api/profiles/{name}/accounts": ["pax", "paa", "pX"],
    "PUT /api/profiles/{name}/watch": ["pw"],
    "PUT /api/profiles/{name}/undercover": ["pu"],
    "POST /api/profiles/{name}/reconnect": ["pR"],
    "POST /api/profiles/{name}/start": ["ps"],
    "POST /api/profiles/{name}/stop": ["pp"],
    "POST /api/profiles/{name}/rename": ["pr"],
    "DELETE /api/profiles/{name}": ["pd", "pdk", "pdx"],
    "POST /api/tasks/{task_id}/sign": ["tG", "tGx"],
    "POST /api/tasks/{task_id}/refuse": ["tc", "ti"],   # with the reason as a text, or without one
    "POST /api/asks": ["aC", "aR"],   # and any text typed outside a question (on_text)
    "POST /api/asks/{aid}/create": ["ac"],
    "POST /api/asks/{aid}/cancel": ["aX"],
}
WITHOUT = {   # what the phone does without, and why
    "POST /api/tasks/{task_id}/edit": "correcting a prepared text needs a field already filled with it, which a chat has not: the page does it on the phone too",
    "PUT /api/profiles/{name}/skills": "a list of checkboxes over dozens of skills: a PC setting",
    "POST /api/profiles/{name}/export": "a zip of the profile's logins to download: a PC file",
    "PUT /api/profiles/{name}/avatar": "an image to pick and crop: the back-office page does it on the phone too (its picker opens the gallery or the camera)",
    "PUT /api/profiles/{name}/tags": "filing a profile under a category: tidying the back-office list, done on the page (it works on the phone too)",
    "PUT /api/profiles/{name}/appearance": "orb color, badge mode and vector mark: visual back-office customization (works on phone web UI too)",
    "POST /api/sample": "the first minute with the app (the welcome screen's « Try a sample task »): before Telegram is even set up",
    "PUT /api/settings": "API keys and the bot's own token: never typed into a chat that keeps them (and the bot may be what is being set)",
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
