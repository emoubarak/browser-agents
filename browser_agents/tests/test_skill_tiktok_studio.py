"""#22: the TikTok Studio sheet of the skill (`bin/admin guide tiktok`) says what the 2026-11-15 tries on @bouffon_lucide (tasks 315-334)
showed — the « Importer » menu, the hour wheel, the red button under « Afficher moins », the « Ta marque » row.
Offline: it reads the skill text only, no browser, no network."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / ".claude" / "skills" / "browser-agents" / "references" / "tiktok.md"


def section() -> str:
    """The TikTok Studio block of the skill, from the photo post to « Reading TikTok »."""
    text = SKILL.read_text()
    start = text.index("TikTok Studio photo post")
    return text[start:text.index("Reading TikTok", start)].lower()


def test_importer_menu():
    s = section()
    assert "menu" in s and 'click n "vidéos" --near "photos"' in s, "the « Vidéos »/« Photos » menu needs --near"
    assert "317" in s and "319" in s, "the task that showed it (317, 319) must be cited"


def test_hour_wheel():
    s = section()
    assert '--near "13"' in s and '--near "55"' in s, "the hour and the minute of the wheel are aimed with --near"
    assert "by 5" in s, "the wheel offers minutes by 5"
    assert "2026" in s and "2026-11-15" in s and '--near "28"' in s, "the calendar day is clicked after the shown date"
    assert "315-334" in s, "the tasks that showed it must be cited"


def test_red_button_after_afficher_moins():
    s = section()
    assert 'click n "afficher moins"' in s, "the red button at the bottom only appears after « Afficher moins »"
    assert "296" in s, "the task that showed it must be cited"


def test_ta_marque_row():
    s = section()
    assert "ta marque" in s and "contenu généré par ia" in s, "the « Ta marque » case is in the section"
    assert 'click n "afficher moins"' in s and 'click n "afficher plus"' in s, "the row comes back with Afficher moins/plus"
    assert "327" in s and "330" in s, "the shots of the tasks that showed it are named"


def test_the_script_is_referenced():
    assert "publier_tiktok.py" in section(), "the section must point at tableau/publier_tiktok.py (contenu#6)"
