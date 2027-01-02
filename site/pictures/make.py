#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright", "pillow"]
# ///
"""Draw the pictures made from the first screen of the site: the top of the README (day and night) and the share pictures of the docs and of the site.

    site/pictures/make.py

Uses the newest Chromium that Playwright has on this computer (`uvx playwright install chromium-headless-shell` gets one)."""
import io
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "docs" / "assets"
README = dict(round="28px", top="84px", h1="104px", p="29px", sz="118px")
SHARE = dict(top="70px", h1="84px", p="24px", sz="92px")
PICTURES = [("hero.webp", 1600, 760, "light", README), ("hero-night.webp", 1600, 760, "dark", README), ("social.png", 1280, 640, "light", SHARE),
            ("../../site/public/assets/share.jpg", 1200, 630, "light", dict(top="112px", h1="84px", p="27px", sz="96px"))]

shells = sorted((Path.home() / ".cache" / "ms-playwright").glob("chromium_headless_shell-*/*/*headless-shell*"))

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=shells[-1] if shells else None)
    for name, width, height, theme, sizes in PICTURES:
        page = browser.new_page(viewport=dict(width=width, height=height))
        page.goto(f"{(HERE / 'cover.html').as_uri()}?{urlencode(dict(theme=theme, **sizes))}", wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        picture = Image.open(io.BytesIO(page.screenshot(omit_background=True)))
        if name.endswith(".webp"):
            picture.save(OUT / name, quality=90, method=6)
        else:
            picture.convert("RGB").save(OUT / name, optimize=True, quality=90)
        print(name, picture.size, (OUT / name).stat().st_size // 1024, "KB")
        page.close()
    browser.close()
