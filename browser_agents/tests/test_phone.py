"""The phone's browser (phone.py, issue #80): the Android identity built from the worker's own Chrome, how a page is told to be one built
for a phone or for a desktop, the width a desktop page is laid out at (task 874, 2026-11-22: Taobao's 1688 login, 762 px, centred, was
cut on both sides of a 448 px screen), and what is given back."""
import pytest

from browser_agents import phone


class Tab:
    """A stand-in for the tab's CDP connection: every call recorded."""

    def __init__(self):
        self.calls = []

    def call(self, method, **p):
        self.calls.append((method, p))
        return {}

    def names(self):
        return [m for m, _ in self.calls]


def test_the_identity_is_an_android_chrome_of_the_workers_own_version():
    brands, full = phone.brands_of("Chrome/158.0.8127.36")
    ident = phone.profile(brands, full, phone.chrome_major("Chrome/158.0.8127.36"))
    assert ident["userAgent"] == ("Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
                                  "Chrome/158.0.0.0 Mobile Safari/537.36")   # the reduced form a real Android Chrome sends
    assert ident["platform"] == "Linux armv81"
    meta = ident["userAgentMetadata"]
    assert meta["mobile"] is True and meta["platform"] == "Android" and meta["formFactors"] == ["Mobile"]   # Sec-CH-UA-Form-Factors too
    assert meta["model"] == "Pixel 8 Pro" and meta["architecture"] == "" and meta["bitness"] == ""
    assert meta["brands"] == brands and meta["fullVersionList"] == full   # the browser's own list, GREASE entry and order included
    assert {b["version"] for b in meta["brands"] if b["brand"] in ("Chromium", "Google Chrome")} == {"158"}
    assert {b["version"] for b in meta["fullVersionList"] if b["brand"] == "Google Chrome"} == {"158.0.8127.36"}


def test_the_major_follows_the_workers_chrome():
    assert phone.chrome_major("Chrome/161.0.9999.1") == "161" and phone.chrome_major("158.0.8127.36") == "158"
    assert "Chrome/161.0.0.0 Mobile" in phone.user_agent("161")
    with pytest.raises(ValueError):
        phone.chrome_major("not a version")


# what controls.js layout() measured on task 903 (the exact page of task 874), at 448 px: Chrome had widened the phone's layout to 605 px
# for what overflowed on the right, and the layout started at -157 (left 50%, margin-left -381)
AT_448 = {"sw": 605, "cw": 448, "iw": 605, "left": -157, "resp": True}


def test_what_the_screen_cuts_counts_both_sides():
    assert phone.overflow(AT_448) == 157 + 157
    assert phone.overflow({"sw": 762, "cw": 762, "left": 0}) == 0
    assert phone.overflow({"sw": 694, "cw": 625, "left": -68}) == 69 + 68   # « PC version » at 640 px with its scrollbar: x = -28 for the captcha


def test_the_next_width_takes_the_whole_cut_and_stops_at_the_widest():
    assert phone.wider(448, AT_448) == 762            # a centred layout: the whole cut at once, then nothing is cut (measured)
    assert phone.wider(762, {"sw": 762, "cw": 762, "left": 0}) == 762
    assert phone.wider(448, {"sw": 448 + 5000, "cw": 448, "left": 0}) == phone.WIDE_MAX
    assert phone.wider(448, {"sw": 448, "cw": 448, "left": 0}) == 448


def test_a_part_that_moves_with_the_screen_takes_two_steps_not_a_cut_that_halves():
    # the demo page of 2026-11-22: a 700 px box at left 50% holding a 700 px slider row 24 px in: its right edge is at W/2 + 374
    cut = lambda w: {"sw": max(w, w // 2 + 374), "cw": w, "left": min(0, w // 2 - 350)}
    w1 = phone.wider(448, cut(448))
    w2 = phone.wider(w1, cut(w1), (448, phone.overflow(cut(448))))
    w3 = phone.wider(w2, cut(w2), (w1, phone.overflow(cut(w1))))
    assert phone.overflow(cut(w3)) == 0 and w3 <= 752


def test_only_a_page_that_follows_the_device_and_is_not_cut_is_a_phone_page():
    assert phone.fits({"sw": 448, "cw": 448, "left": 0, "resp": True})
    assert not phone.fits(AT_448)                                   # a viewport, but 762 px wide: a desktop page
    assert not phone.fits({"sw": 448, "cw": 448, "left": 0, "resp": False})   # no viewport that follows the device


def test_a_page_laid_out_wider_keeps_about_the_phones_pixels():
    assert phone.scale_for(448, 448, 2.0) == 2.0
    assert phone.scale_for(448, 762, 2.0) == 1.47                    # 1120 px across for 448 CSS px shown: sharp, and zoomable
    assert phone.scale_for(448, 1600, 2.0) == 1.0


def test_the_size_and_the_browser_are_given_back_in_full():
    tab = Tab()
    phone.apply(tab, 448, 930, 2.0, ident={"userAgent": "UA", "platform": "p"})
    phone.clear(tab)
    names = tab.names()
    assert names[:5] == ["Emulation.setDeviceMetricsOverride", "Emulation.setUserAgentOverride", "Emulation.setTouchEmulationEnabled",
                         "Emulation.setHardwareConcurrencyOverride", "Emulation.setTouchEmulationEnabled"]
    assert ("Emulation.setScrollbarsHidden", {"hidden": False}) in tab.calls   # a desktop layout's hidden scrollbars come back
    assert ("Emulation.setUserAgentOverride", {"userAgent": ""}) in tab.calls   # the worker's own User-Agent again
    assert ("Emulation.setTouchEmulationEnabled", {"enabled": False}) in tab.calls
    assert names[-2:] == ["Emulation.setDeviceMetricsOverride", "Emulation.clearDeviceMetricsOverride"]   # "no override" first, then the clear
    assert tab.calls[-2][1]["width"] == 0


def test_a_desktop_layout_has_no_phone_rules_and_hides_its_bars_only_when_asked():
    tab = Tab()
    phone.desktop_size(tab, 762, 1487, 1.47, hide_bars=True)
    phone.desktop_size(tab, 1440, 850, 1.0, hide_bars=False)
    # the bars first: Chrome applies them at the next size change only (review of 2026-11-22)
    assert tab.calls == [("Emulation.setScrollbarsHidden", {"hidden": True}),
                         ("Emulation.setDeviceMetricsOverride", {"width": 762, "height": 1487, "deviceScaleFactor": 1.47, "mobile": False}),
                         ("Emulation.setScrollbarsHidden", {"hidden": False}),
                         ("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 850, "deviceScaleFactor": 1.0, "mobile": False})]


def test_the_screen_says_portrait_for_a_portrait_page_and_landscape_otherwise():
    tab = Tab()
    phone.apply(tab, 448, 930, 2.0)
    phone.apply(tab, 930, 448, 2.0)
    sizes = [p for m, p in tab.calls if m == "Emulation.setDeviceMetricsOverride"]
    assert sizes[0]["screenOrientation"] == {"type": "portraitPrimary", "angle": 0}   # it said landscape-primary for a portrait screen
    assert sizes[1]["screenOrientation"] == {"type": "landscapePrimary", "angle": 90}
    assert not [m for m, _ in tab.calls if m == "Emulation.setUserAgentOverride"]   # size only when no identity is asked
