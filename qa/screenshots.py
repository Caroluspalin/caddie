"""Selaintarkistus: käy päänäkymät läpi puhelimen koossa (390 px) ja desktopilla (1440 px) ja ottaa kuvat.

Käyttö:  uv run python qa/screenshots.py [http://127.0.0.1:8765] [tulostuskansio]
Vaatii käynnissä olevan palvelimen ja: uv run playwright install chromium
(tai CADDIE_CHROME=/polku/chrome). Kaatuu, jos toiminto ei mene läpi tai konsolissa on virhe.
Uusi tulos tunnistetaan pyynnön id:stä (#result-card[data-req]), ei tekstistä.
"""

import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else Path(__file__).parent / "screenshots")
SIZES = {"mobile": {"width": 390, "height": 844}, "desktop": {"width": 1440, "height": 900}}
TEXT = "170 metriä, kova vastatuuli vähän oikealta, alamäkeen, vesieste 140-158"


def fresh(page, action) -> None:
    old = int(page.get_attribute("#result-card", "data-req") or 0)
    action()
    page.wait_for_function(
        """old => { const c = document.querySelector('#result-card');
                    return Number(c.dataset.req || 0) > old && !c.classList.contains('is-stale'); }""", arg=old)


def walk(page, name: str) -> None:
    def shot(label: str) -> None:
        page.wait_for_timeout(150)
        page.screenshot(path=OUT / f"{name}-{label}.png")

    page.goto(BASE + "/")
    expect(page.locator("#r-club")).to_have_text("5-rauta")
    shot("1-lyonti")

    fresh(page, lambda: page.click("#distance-stepper button >> nth=1"))
    expect(page.locator("#f-distance")).to_have_value("151")
    page.click("[data-sheet=wind]")
    fresh(page, lambda: page.fill("#f-wind", "6"))
    fresh(page, lambda: page.check("input[name=wind_clock][value='2']", force=True))
    shot("2-tuuli")
    page.click("#sheet-close")
    expect(page.locator("#t-wind")).to_have_text("6 m/s vasta")

    page.click("#open-ask")
    page.fill("#ask-text", TEXT)
    shot("3-kerro")
    fresh(page, lambda: page.click("#ask-form button[type=submit]"))
    expect(page.locator("#t-elev")).to_have_text("Tarkista")
    shot("4-vastaus")
    page.click("[data-sheet=elev]")
    fresh(page, lambda: page.fill("#f-elev", "5"))
    page.click("#sheet-close")
    expect(page.locator("#t-elev")).to_have_text("5 m alas")
    page.click("[data-sheet=hazard]")
    fresh(page, lambda: page.click("[aria-label^='Mieluisin'][aria-label$='+1']"))
    expect(page.locator("#f-layup")).to_have_value("30")
    fresh(page, lambda: page.fill("#f-layup", ""))
    shot("5-este")
    fresh(page, lambda: page.click("text=Poista este"))
    page.click("#result-card")
    expect(page.locator(".ledger dd")).to_have_text(["170 m", "+24 m", "−5 m", "189 m", "190 m"])
    shot("6-miksi")
    page.click("#sheet-close")
    page.click("#open-feedback")
    shot("7-merkkaa")
    page.click("[data-result=good]")
    expect(page.locator("#toast")).to_have_text("Tallennettu")

    page.click("[data-nav=bag]")
    page.click("[data-club='7i']")
    page.fill("#c-label", "T250 7-rauta")
    page.fill("#c-carries", "150 154, 149;158 151 146")
    shot("8-maila")
    page.click("#club-form button[type=submit]")
    expect(page.locator("#suggestions li")).to_have_count(1)
    expect(page.locator("#nav-dot")).to_be_visible()
    shot("9-bagi")
    page.click("text=Päivitä")
    expect(page.locator("#suggestions li")).to_have_count(0)
    expect(page.locator("[data-club='7i'] b")).to_have_text("151 m")
    page.click("#add-club")
    page.fill("#c-label", "Vokey 52°")
    page.click("#club-form button[type=submit]")
    expect(page.locator(".club")).to_have_count(14)
    page.click(".club:has-text('Vokey')")
    page.click("text=Poista maila")
    page.click("text=Poista varmasti")
    expect(page.locator(".club")).to_have_count(13)
    # Uusi bägi näkyy neuvossa heti, ja se säilyy sivun latauksen yli.
    fresh(page, lambda: page.click("[data-nav=shot]"))
    page.reload()
    fresh(page, lambda: page.fill("#f-distance", "152"))
    expect(page.locator("#r-club")).to_have_text("T250 7-rauta")
    fresh(page, lambda: page.fill("#f-distance", "150"))
    shot("10-oma-maila")
    page.fill("#f-distance", "999")
    expect(page.locator("#result-error")).to_be_visible()
    overflow = page.evaluate("document.documentElement.scrollWidth > innerWidth")
    assert not overflow, "sivu vuotaa sivusuunnassa"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CADDIE_CHROME"))
        for name, viewport in SIZES.items():
            ctx = browser.new_context(viewport=viewport, device_scale_factor=2 if name == "mobile" else 1,
                                      locale="fi-FI", reduced_motion="reduce", has_touch=name == "mobile")
            page = ctx.new_page()
            page.set_default_timeout(8000)
            # 422 on tarkoituksellinen (matka 999), muut konsolivirheet eivät.
            page.on("console", lambda m: m.type == "error" and "422" not in m.text and errors.append(m.text))
            page.on("pageerror", lambda e: errors.append(str(e)))
            walk(page, name)
            ctx.close()
        browser.close()
    print("Konsolivirheet:", errors or "ei virheitä")
    print("Kuvat:", OUT)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
