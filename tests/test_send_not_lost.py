"""A press on « Send » while an update waits: the page must not be drawn during the click (the form would leave before
the browser submits it, and the request is lost without a word)."""
import re
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "browsie" / "browsie" / "static" / "ui.js"


class SendNotLost(unittest.TestCase):
    def test_the_click_handler_never_draws_during_the_click(self):
        js = UI.read_text()
        self.assertIn('document.addEventListener("click", closeAllPickers);', js)
        body = re.search(r"function closeAllPickers\(\) \{(.*?)\n\}", js, re.S).group(1)
        self.assertIn("setTimeout(flushPendingRender, 0)", body)
        self.assertNotRegex(body, r"\brender\(")


if __name__ == "__main__":
    unittest.main()
