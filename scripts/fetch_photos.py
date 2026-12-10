"""Hakee sovelluksen kuvat Unsplash API:sta ohjeiden mukaisesti ja kirjoittaa assets/photos.json.

Unsplash API -ohjeet (help.unsplash.com, API guidelines):
  - Kuvat näytetään hotlinkattuina API:n palauttamista photo.urls-osoitteista.
  - Kun kuva otetaan käyttöön (esim. otsikko- tai taustakuvaksi), kutsutaan links.download_location.
  - Kuvaaja ja Unsplash mainitaan linkkeineen: ?utm_source=<sovelluksen_nimi>&utm_medium=referral
  - Access Key pysyy salaisena: sitä käytetään vain tässä skriptissä, ei koskaan selaimessa.

Käyttö:  uv run python scripts/fetch_photos.py
Vaatii .env-tiedostoon UNSPLASH_ACCESS_KEY ja UNSPLASH_APP_NAME.
"""

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlencode

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "photos.json"

# Paikka sovelluksessa → Unsplash-kuvan id, alt-teksti ja paikallinen varakuva (offline).
PHOTOS = {
    "hero": ("RI5g7U0kwpM", "Tyhjä väylä illan valossa, mäntyjä molemmin puolin.", "/assets/img/hero-fairway-800.jpg"),
    "band": ("JZRD8_oBq_s", "Viheriö ja lippu meren rannalla aamun valossa.", "/assets/img/links-green-1400.jpg"),
    "bag": ("0KmACspzIFc", "Viheriö ja punainen lippu, edessä korkeaa heinää.", "/assets/img/flag-green-1000.jpg"),
}
SIZES = {"hero": (800, 1600), "band": (1400, 1400), "bag": (400, 400)}


def with_params(url: str, **params) -> str:
    return url + ("&" if "?" in url else "?") + urlencode(params)


def main() -> int:
    load_dotenv(ROOT / ".env")
    key = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
    app_name = os.environ.get("UNSPLASH_APP_NAME", "").strip() or "caddie"
    if not key:
        print("UNSPLASH_ACCESS_KEY puuttuu .env-tiedostosta.")
        return 1
    utm = {"utm_source": app_name, "utm_medium": "referral"}
    out = {}
    with httpx.Client(base_url="https://api.unsplash.com", timeout=15,
                      headers={"Authorization": f"Client-ID {key}", "Accept-Version": "v1"}) as api:
        for slot, (photo_id, alt, fallback) in PHOTOS.items():
            r = api.get(f"/photos/{photo_id}")
            r.raise_for_status()
            p = r.json()
            small, large = SIZES[slot]
            raw = p["urls"]["raw"]  # sisältää ixid-parametrin; koko säädetään imgix-parametreilla
            out[slot] = {
                "id": p["id"],
                "alt": alt,
                "src": with_params(raw, w=small, q=72, fm="jpg", fit="max"),
                "src_large": with_params(raw, w=large, q=72, fm="jpg", fit="max"),
                "fallback": fallback,
                "width": p["width"],
                "height": p["height"],
                "photographer": p["user"]["name"],
                "profile": with_params(p["user"]["links"]["html"], **utm),
                "photo_page": with_params(p["links"]["html"], **utm),
                "unsplash": with_params("https://unsplash.com/", **utm),
            }
            # Kuva otetaan käyttöön sovelluksen taustakuvana → ilmoitetaan lataus.
            api.get(p["links"]["download_location"]).raise_for_status()
            print(f"{slot}: {p['user']['name']} ({p['id']}), lataus ilmoitettu")
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Kirjoitettu {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
