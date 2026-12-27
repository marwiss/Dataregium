# This file was generated with the assistance of an AI coding tool.
"""The pages' times in the reader's own zone, in a real browser. No server is needed: the script reads the page alone."""

from __future__ import annotations

from pathlib import Path

import pytest

_playwright = pytest.importorskip("playwright.sync_api", reason="browser tests need `uv sync --group ui`")

pytestmark = pytest.mark.ui

SCRIPT = Path(__file__).parents[2] / "dataregium" / "ui" / "static" / "js" / "time.js"
PAGE = """<!doctype html><html lang="sv"><body>
<time datetime="2026-12-26T23:30:00.000Z">2026-12-26 23:30 UTC</time>
<time datetime="2026-12-26T23:30:00.000Z">2026-12-26</time>
<time datetime="2026-12-26">2026-12-26</time></body></html>"""


def test_a_time_and_a_day_alone_are_the_readers_own() -> None:
    """Half past eleven in UTC is the day after in Sweden: the list of versions said another day than the version."""
    with _playwright.sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_context(timezone_id="Europe/Stockholm").new_page()
        page.set_content(PAGE)
        page.add_script_tag(content=SCRIPT.read_text(encoding="utf-8"), type="module")
        page.wait_for_function("document.querySelector('time').title !== ''")
        times = page.locator("time")
        assert "27" in times.nth(0).inner_text() and "00:30" in times.nth(0).inner_text()
        assert times.nth(1).inner_text() == "2026-12-27"
        assert times.nth(1).get_attribute("title") == "2026-12-26 23:30 UTC"
        assert times.nth(2).inner_text() == "2026-12-26", "a day without a time is no moment"
        browser.close()
