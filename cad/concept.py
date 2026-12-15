"""Export both finishes from the offline design sketch with headless Chromium."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

DOCS = Path(__file__).resolve().parents[1] / "docs"
if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True, executable_path=os.getenv("CHROMIUM_HEADLESS_SHELL")
        )
        page = browser.new_page(
            viewport={"width": 960, "height": 1100}, device_scale_factor=2
        )
        page.goto((DOCS / "concept.html").as_uri())
        page.evaluate("document.fonts.ready")
        assert page.evaluate(
            """Array.from(document.fonts).filter(f => f.status === 'loaded').length === 2"""
        )
        for finish in ["silver", "charcoal"]:
            page.get_by_role("button", name=finish.upper(), exact=False).click()
            assert page.locator("#sheet").get_attribute("data-finish") == finish
            assert page.locator("#svg-open text").count() == 51
            page.locator("#sheet").screenshot(
                path=DOCS / "images" / f"concept_{finish}.png", animations="disabled"
            )
        browser.close()
