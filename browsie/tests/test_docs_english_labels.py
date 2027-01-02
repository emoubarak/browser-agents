"""The docs (README, docs/index.html, docs/policy.md) must say what the interface actually says.

The jev admin interface went to English on 2026-11-21 (Run with, Done, Skip, Settings,
#wake…). Docs written before that still cite the old French labels between « » / “ ” and the old addresses
(#taches, /reveil). A doc that names a button the user never sees is a doc the user cannot follow.

The French twin of docs/index.html (the data-fr attributes) keeps its French wording: it is a translation of
the English text, and the reader switching to French is not reading the interface. Only the English text —
what the page shows by default — is checked here.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]

# old label in the docs -> the label the interface shows now
RENAMED = {
    "Lancer avec": "Run with",
    "lancer avec": "run with",
    "Lancer": "Run",
    "Reprendre la main": "Take over",
    "Reprendre": "Resume",
    "C'est fait": "Done",
    "C’est fait": "Done",
    "Ignorer": "Skip",
    "Valider le résultat": "Done",
    "Valider": "Done",
    "Renvoyer à l'IA": "Hand back to the AI",
    "Renvoyer à l’IA": "Hand back to the AI",
    "Se reconnecter": "Log back in",
    "Lever la pause": "Lift pause",
    "Ouvrir": "Open",
    "Réglages": "Settings",
    "Planifiées": "Scheduled",
    "Comprendre la phrase": "Understand my sentence",
    "Résultat complet": "Full result",
    "Confier une tâche": "New task",
    "Autre moteur": "Other model",
    "Consigne": "Instruction",
    "Supprimer": "Delete",
    "Arrêter": "Stop",
    "Modifier": "Edit",
    "Détails de la tâche": "Task details",
    "Version PC": "PC version",
    "Version téléphone": "Phone version",
    "Navigateur complet (Neko)": "Full browser",
    "Voir l'original": "Show original",
    "Voir l’original": "Show original",
    "Traduire": "Translate",
    "Sortie": "Internet exit",
    "Empreinte des navigateurs": "Browser fingerprint",
    "Session Claude": "Claude session",
    "Chronologie": "Timeline",
    "Résultats précédents": "Previous results",
    "Diagnostic": "Diagnostics",
    "Sites autorisés": "Allowed sites",
    "Sites précis": "Allowed sites",
    "Mon Claude": "My Claude",
    "mon Claude": "my Claude",
    "Éphémère": "Ephemeral",
    "Niveau": "Level",
    "Décision": "Who picks the clicks",
    "Envoyer": "Send",
    "Fermer": "Close",
    "Avancé": "Advanced",
    "Exporter": "Export",
    "À traiter": "Needs you",
    "Ouvertes": "Open",
    "Terminées": "Finished",
}

OLD_ADDRESSES = ["#taches", "#profils", "#reglages", "/reveil"]
NEW_ADDRESSES = ["#tasks", "#accounts", "#settings", "/wake"]

DOCS = ["README.md", "docs/policy.md", "docs/index.html"]


def english_text(path: Path) -> str:
    """The page's own text, without the data-fr twins: what a reader who never switches to French reads."""
    text = path.read_text(encoding="utf-8")
    if path.name != "index.html":
        return text
    return "".join(m for m in re.split(r'(data-fr="[^"]*")', text) if not m.startswith("data-fr="))


def test_docs_no_longer_quote_the_old_french_labels():
    for name in DOCS:
        text = english_text(ROOT / name)
        for old, new in RENAMED.items():
            found = re.search(r"[«“]\s*" + re.escape(old) + r"\s*[»”]", text)
            if found:
                # the label is quoted as a label of the interface: it must be the one on the screen
                assert False, (
                    f"{name}: the docs still quote the old interface label “{old}” "
                    f"(context: …{text[max(0, found.start() - 60):found.end() + 20]}…). "
                    f"The interface says “{new}”."
                )


def test_docs_cite_the_addresses_the_back_office_serves():
    for name in DOCS:
        text = english_text(ROOT / name)
        for old in OLD_ADDRESSES:
            assert old not in text, f"{name}: {old} is an old address, kept only as a redirect"
    pointed = english_text(ROOT / "docs/index.html") + (ROOT / "README.md").read_text(encoding="utf-8")
    for new in NEW_ADDRESSES:
        assert new in pointed, f"the docs never point to {new}, the address the back-office answers on"


def test_docs_match_the_labels_the_code_draws():
    """The English labels the docs now use are really the ones the interface prints, never invented ones."""
    ui = (ROOT / "browsie/browsie/static/ui.js").read_text(encoding="utf-8")
    tg = (ROOT / "browsie/browsie/telegram.py").read_text(encoding="utf-8")
    hm = (ROOT / "browsie/browsie/human.py").read_text(encoding="utf-8")
    remote = (ROOT / "browsie/browsie/remote.html").read_text(encoding="utf-8")
    page = (ROOT / "browsie/browsie/page.html").read_text(encoding="utf-8")
    app = (ROOT / "browsie/browsie/app.py").read_text(encoding="utf-8")

    assert "Run with" in ui and all(f'"{page}"' in ui for page in ("AI", "Clicks", "Plan and usage", "Notifications", "Connections", "This computer"))
    assert "Done" in hm and "Skip" in hm
    assert "Hand back to the AI" in hm and "Hand back to the AI" in remote
    assert "Skip this step" in remote and "Take over" in ui
    assert "Log back in" in ui and "Full result" in tg and "Lift pause" in ui
    assert "What should Browsie do?" in ui and "Start it as I wrote it" in ui
    assert "Full browser" in remote and "Task details" in remote and "Show original" in remote
    assert "#tasks" in ui and "#accounts" in ui and "#profiles" in ui and "#scheduled" in ui and "#settings" in ui
    assert "/wake/" in app
    assert "Don't run" in ui
    assert "Scheduled" in ui and "Previous results" in ui and "Waiting for you" in ui

    docs = english_text(ROOT / "docs/index.html") + (ROOT / "README.md").read_text(encoding="utf-8")
    for label in ("Run with", "Done", "Skip", "Settings", "Waiting for you", "Accounts", "Scheduled", "Take over",
                  "Hand back to the AI", "Full result", "Task details", "Lift pause", "Plan and usage", "Notifications", "Connections", "This computer"):
        assert label in docs, f"the docs never mention “{label}”, the label the interface shows"
