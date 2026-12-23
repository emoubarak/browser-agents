"""#9: TikTok's Studio sidebar hides its labels below 1366 px wide (`Sidebar_Sidebar_HideWhenScreenLessThan1366`), so at
upstream's 1120 the agent sees only icons and answers BLOCKED. The repro opens the profile URL
`https://www.tiktok.com/@bouffon_lucide`, which the WIDE_SITES regex did not cover (only `/tiktokstudio` matched), so the
tab stayed at 1120. Every tiktok.com page is now laid out at 1366 x 780, the profile URL included.

Offline: tests `viewport_for` directly, no jev-ultrafast, no browser, no network. Unlike test_upstream_check.py (which
skips without jev-ultrafast), this runs in the plain `uv run --project browser_agents pytest`."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("upstream_check", ROOT / "bin" / "upstream_check.py")
upstream = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upstream)


def test_the_ticket_repro_url_is_laid_out_wide():
    """#9: the profile URL the task opens must clear TikTok's 1366 px threshold so the sidebar's labels are shown."""
    assert upstream.viewport_for("https://www.tiktok.com/@bouffon_lucide", {}) == (1366, 780)


def test_tiktok_studio_pages_are_still_wide():
    assert upstream.viewport_for("https://www.tiktok.com/tiktokstudio/content?tab=scheduled", {}) == (1366, 780)


def test_other_sites_keep_upstreams_window():
    for url in ("https://www.amazon.fr/", "https://example.test/tiktokstudio", "https://x.com/"):
        assert upstream.viewport_for(url, {}) is None, url