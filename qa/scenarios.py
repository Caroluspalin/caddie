"""Realistiset skenaariot käynnissä olevaa API:a vasten. Odotetut luvut on laskettu käsin.

Käyttö:  uv run python qa/scenarios.py [http://127.0.0.1:8765]
Olettaa oletusbägin (driver 210, 3-puu 190, 5-puu 175, 4-hybridi 165, raudat 155…115, PW 105, GW 92, SW 78, LW 62).
"""

import sys

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"

SCENARIOS = [
    (
        "A. 135 m väylältä, tyyni",
        {"distance_m": 135},
        # 7-rauta 135 ≥ 135 − 3; 8-rauta 125 ei riitä.
        {"club": "7-rauta", "plays_like_m": 135, "adj": {}, "aim": ("center", 0), "risk": "low", "strategy": "direct"},
    ),
    (
        "B. 150 m karheikosta, myötätuuli 6 m/s, ylämäki 4 m",
        {"distance_m": 150, "wind_speed_ms": 6, "wind_clock": 6, "elevation_m": 4, "lie": "rough"},
        # tuuli 150 × −6 % = −9; korkeus +4; 145 / 0,9 − 145 = 16,1 → +16; pelimatka 161.
        # tarvitaan ≥ 158 → 4-hybridi 165 (5-rauta 155 ei riitä).
        {"club": "4-hybridi", "plays_like_m": 161, "adj": {"wind": -9, "elevation": 4, "lie": 16}, "aim": ("center", 0), "risk": "low", "strategy": "direct"},
    ),
    (
        "C. Tiiltä 200 m, sivutuuli vasemmalta 6 m/s",
        {"distance_m": 200, "wind_speed_ms": 6, "wind_clock": 9, "lie": "tee"},
        # ei vasta/myötäkomponenttia → pelimatka 200; driver 210 ≥ 197 (3-puu 190 ei).
        # tähtäys 0,5 % × 200 × 6 = 6 m vasemmalle.
        {"club": "Driver", "plays_like_m": 200, "adj": {}, "aim": ("left", 6), "risk": "low", "strategy": "direct"},
    ),
    (
        "D. Bunkkerista 95 m, vastatuuli 4 m/s, ylämäki 6 m",
        {"distance_m": 95, "wind_speed_ms": 4, "wind_clock": 12, "elevation_m": 6, "lie": "bunker"},
        # tuuli 95 × 8 % = 7,6 → +8; korkeus +6; 109 / 0,85 − 109 = 19,2 → +19; pelimatka 128.
        # tarvitaan ≥ 125 → 8-rauta 125. Bunkkeri → riski keskitaso.
        {"club": "8-rauta", "plays_like_m": 128, "adj": {"wind": 8, "elevation": 6, "lie": 19}, "aim": ("center", 0), "risk": "medium", "strategy": "direct"},
    ),
    (
        "E. 180 m, vesieste 150–165, vastatuuli 5 m/s, lempimatka 90",
        {"distance_m": 180, "wind_speed_ms": 5, "wind_clock": 12, "hazard": {"front_m": 150, "back_m": 165}, "layup_pref_m": 90},
        # suora pelimatka 198 → mikään väylämaila ei riitä; esteen takareuna pelimatkana 181,5 + 10 → 3-puu 190 ei ylitä.
        # layup: kohde min(180 − 90, 150 − 10) = 90; tuuli +9 → pelimatka 99.
        # turvalliset mailat kanto ≤ 165 − 10 = 155; lähin 99:ää on PW 105.
        {"club": "PW", "plays_like_m": 99, "adj": {"wind": 9}, "aim": ("center", 0), "risk": "low", "strategy": "layup", "target_m": 90},
    ),
    (
        "F. 120 m, oja 30–60 m, tyyni",
        {"distance_m": 120, "hazard": {"front_m": 30, "back_m": 60}},
        # pelimatka 120 → 8-rauta 125 (9-rauta 115 < 117). Marginaali 125 − 60 = 65 → matala riski.
        {"club": "8-rauta", "plays_like_m": 120, "adj": {}, "aim": ("center", 0), "risk": "low", "strategy": "direct", "margin": 65},
    ),
]


def main() -> int:
    failures = 0
    with httpx.Client(base_url=BASE, headers={"X-Caddie": "1"}) as client:
        for title, payload, exp in SCENARIOS:
            r = client.post("/api/advice", json=payload)
            r.raise_for_status()
            body = r.json()
            a = body["advice"]
            got = {
                "club": a["club"]["label"],
                "plays_like_m": a["plays_like_m"],
                "adj": {x["key"]: x["meters"] for x in a["adjustments"]},
                "aim": (a["aim"]["direction"], a["aim"]["meters"]),
                "risk": a["risk"],
                "strategy": a["strategy"],
            }
            if "target_m" in exp:
                got["target_m"] = a["target_m"]
            if "margin" in exp:
                got["margin"] = a["hazard_margin_m"]
            ok = got == exp
            summed = a["target_m"] + sum(x["meters"] for x in a["adjustments"]) == a["plays_like_m"]
            failures += (not ok) + (not summed)
            print(f"{'OK ' if ok and summed else 'VIRHE'} {title}")
            print(f"      {a['club']['label']}, pelimatka {a['plays_like_m']} m, säädöt {got['adj']}, "
                  f"tähtäys {got['aim']}, riski {a['risk']}, strategia {a['strategy']}")
            print(f"      vaihtoehdot: {[(o['club']['label'], o['kind']) for o in a['alternatives']]}")
            print(f"      selitys ({body['explanation']['source']}): {body['explanation']['text']}")
            if not ok:
                print(f"      odotettu: {exp}")
    print(f"\n{len(SCENARIOS) - failures}/{len(SCENARIOS)} skenaariota oikein" if failures == 0 else f"\n{failures} virhettä")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
