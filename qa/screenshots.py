"""Kuvakaappaukset mobiili- (390 px) ja desktop-koossa (1440 px) visuaalista tarkistusta varten.

Käyttö:  uv run python qa/screenshots.py [http://127.0.0.1:8765] [tulostuskansio]
Vaatii käynnissä olevan palvelimen ja: uv run playwright install chromium
Tulostaa myös selaimen konsolivirheet ja ajan klikkauksesta uuteen mailaan.

Uusi tulos tunnistetaan pyynnön id:stä (#result-card[data-req]), ei tekstistä: vanha tulos
näyttää samalta kuin uusi, joten tekstiin perustuva odotus ottaisi kuvan liian aikaisin.
"""

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else Path(__file__).parent / "screenshots")
OUT.mkdir(parents=True, exist_ok=True)

SIZES = {"mobile": {"width": 390, "height": 844}, "desktop": {"width": 1440, "height": 900}}
TEXT = "170 metriä, kova vastatuuli vähän oikealta, alamäkeen, vesieste 140-158, lempimatka 80"


def full(page, path) -> None:
    """Koko sivun kuva ylhäältä: muuten tarttuva yläpalkki piirtyy kesken sivun."""
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(100)
    page.screenshot(path=path, full_page=True)


def ask(page, name: str) -> dict:
    """Klikkaa Tulkitse ja odota, että UUSI tulos on ruudulla. Palauttaa mitatut ajat."""
    old_req = int(page.get_attribute("#result-card", "data-req") or 0)
    old_club = page.text_content("#r-club")
    t0 = time.perf_counter()
    page.click("#ask-form button[type=submit]")
    page.wait_for_function(
        """old => { const c = document.querySelector('#result-card');
                    return Number(c.dataset.req || 0) > old && !c.classList.contains('is-stale'); }""",
        arg=old_req, timeout=20000)
    click_to_club = time.perf_counter() - t0
    advice_ms = page.evaluate("performance.getEntriesByName('advice').at(-1)?.duration ?? null")
    new_club = page.text_content("#r-club")
    t = {"koko": name, "vanha": old_club, "uusi": new_club,
         "klikkaus_mailaan_s": round(click_to_club, 2),
         "laskenta_mailaan_ms": round(advice_ms) if advice_ms is not None else None}
    page.wait_for_timeout(400)  # lentoradan piirto ja fontit
    return t


def main() -> None:
    errors: list[str] = []
    timings: list[dict] = []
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
            page.wait_for_selector("#ask-text")
            page.fill("#ask-text", TEXT)
            page.screenshot(path=OUT / f"{name}-2-input.png", full_page=True)

            timings.append(ask(page, name))
            page.screenshot(path=OUT / f"{name}-3-answer.png")  # mobiilissa vieritetty vastaukseen
            full(page, OUT / f"{name}-3b-answer-full.png")

            page.click("#interp")
            page.wait_for_timeout(150)
            full(page, OUT / f"{name}-4-correct.png")
            page.click("#interp")

            page.click("#why summary")
            page.wait_for_function("document.querySelector('#r-explain').textContent && "
                                   "!document.querySelector('#r-explain').textContent.startsWith('Caddie kirjoittaa')",
                                   timeout=20000)
            full(page, OUT / f"{name}-5-why.png")

            for _ in range(5):
                page.click(".feedback [data-result=short]")
                page.wait_for_timeout(150)
                page.evaluate("document.querySelectorAll('.feedback .chip').forEach(b => b.disabled = false)")
            page.goto(BASE + "/#/bagi")
            page.wait_for_selector("#clubs .club")
            page.wait_for_timeout(200)
            page.screenshot(path=OUT / f"{name}-6-bag.png", full_page=True)
            page.click("#bag-edit")
            page.wait_for_selector("#clubs input[data-club]")
            page.screenshot(path=OUT / f"{name}-7-bag-edit.png", full_page=True)
            ctx.close()
        browser.close()
    for t in timings:
        print(f"{t['koko']}: {t['vanha']} → {t['uusi']}, klikkauksesta mailaan {t['klikkaus_mailaan_s']} s, "
              f"josta laskennan käynnistymisestä mailaan {t['laskenta_mailaan_ms']} ms")
    (OUT / "timing.json").write_text(json.dumps(timings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Konsolivirheet:", errors or "ei virheitä")
    print("Kuvat:", OUT)


if __name__ == "__main__":
    main()
