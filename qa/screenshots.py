"""Kuvakaappaukset mobiili- (390 px) ja desktop-koossa (1440 px) visuaalista tarkistusta varten.

Käyttö:  uv run python qa/screenshots.py [http://127.0.0.1:8765] [tulostuskansio]
Vaatii käynnissä olevan palvelimen ja: uv run playwright install chromium
Tulostaa myös selaimen konsolivirheet.
"""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else Path(__file__).parent / "screenshots")
OUT.mkdir(parents=True, exist_ok=True)

SIZES = {"mobile": {"width": 390, "height": 844}, "desktop": {"width": 1440, "height": 900}}
TEXT = "170 metriä, kova vastatuuli vähän oikealta, alamäkeen, vesieste 140-158, lempimatka 80"


def main() -> None:
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, vp in SIZES.items():
            ctx = browser.new_context(viewport=vp, device_scale_factor=2 if name == "mobile" else 1,
                                      locale="fi-FI", reduced_motion="reduce")
            page = ctx.new_page()
            page.on("console", lambda m: m.type == "error" and errors.append(f"{name}: {m.text}"))
            page.on("pageerror", lambda e: errors.append(f"{name}: {e}"))

            page.goto(BASE + "/")
            page.wait_for_load_state("networkidle")
            page.screenshot(path=OUT / f"{name}-1-home.png")

            page.goto(BASE + "/#/neuvo")
            page.wait_for_selector("#result-card:not([hidden])")
            page.screenshot(path=OUT / f"{name}-2-advice-calm.png", full_page=True)

            page.fill("#ask-text", TEXT)
            page.click("#ask-form button[type=submit]")
            page.wait_for_function("document.querySelector('#r-strategy').textContent.startsWith('Layup') || document.querySelector('#r-strategy').textContent.startsWith('Suoraan')")
            page.wait_for_timeout(400)
            page.screenshot(path=OUT / f"{name}-3-advice-parsed.png", full_page=True)
            page.screenshot(path=OUT / f"{name}-3b-advice-viewport.png")

            for _ in range(5):
                page.click(".feedback__btns [data-result=short]")
                page.wait_for_timeout(150)
                page.evaluate("document.querySelectorAll('.feedback__btns .btn').forEach(b => b.disabled = false)")
            page.goto(BASE + "/#/bagi")
            page.wait_for_selector("#clubs li")
            page.wait_for_timeout(200)
            page.screenshot(path=OUT / f"{name}-4-bag.png", full_page=True)
            ctx.close()
        browser.close()
    print("Konsolivirheet:", errors or "ei virheitä")
    print("Kuvat:", OUT)


if __name__ == "__main__":
    main()
