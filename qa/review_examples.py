"""Koodikatselmoinnin esimerkit: ajetaan ennen ja jälkeen korjausten.

Käyttö:  uv run python qa/review_examples.py
Ei kutsu oikeaa API:a (LLM korvataan vastauksella, jonka katselmointi antoi esimerkiksi).
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app import engine, explain, parsing  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import ShotInput  # noqa: E402

BAG = engine.default_bag()
rows: list[tuple[str, str]] = []


def show(name, value):
    rows.append((name, value))


class Fake:
    def __init__(self, reply):
        self.reply = reply

    def complete_json(self, *_):
        return json.dumps(self.reply)


def llm_reply(**kw):
    base = {k: None for k in parsing.LLMParsed.model_fields}
    base.update(kw)
    return base


def try_(fn):
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001
        return f"{type(exc).__name__}: {str(exc)[:90]}"


# 1. Selityksen tarkistin
shot = ShotInput(distance_m=150, wind_speed_ms=6, wind_clock=3)
a = engine.advise(shot, BAG)
for label, text in [
    ("1a lukusana väärin", f"Pelimatka on satayhdeksänkymmentä metriä. {a.club.label} riittää."),
    ("1b slangi 'seiska'", f"Pelimatka on {a.plays_like_m} m. Ota seiska, se riittää."),
    ("1c väärä suunta", f"Pelimatka on {a.plays_like_m} m. {a.club.label} riittää, tähtää vasemmalle."),
    ("1d layup suoraan-neuvossa", f"Pelimatka on {a.plays_like_m} m. Pelaa layup mailalla {a.club.label}."),
]:
    show(label + f" (tähtäys {a.aim.direction})", "HYVÄKSYTTY" if explain.is_consistent(text, shot, a) else "hylätty")

# 2. Negatiivinen / liian suuri pelimatka
r = try_(lambda: engine.advise(ShotInput(distance_m=10, elevation_m=-60), BAG).plays_like_m)
show("2a 10 m, korkeusero −60 → pelimatka", str(r))
c = TestClient(create_app(db_path=str(Path(tempfile.mkdtemp()) / "r.db"), llm=None), headers={"X-Caddie": "1"})
r = c.post("/api/advice", json={"distance_m": 350, "wind_speed_ms": 25, "lie": "bunker"})
pl = r.json().get("advice", {}).get("plays_like_m") if r.status_code == 200 else r.json()
show("2b 350 m, 25 m/s vasta, bunkkeri → pelimatka", str(pl))
if isinstance(pl, int):
    s = c.post("/api/shots", json={"club_id": "7i", "result": "good", "plays_like_m": pl})
    show("2c /api/shots tällä pelimatkalla", f"{s.status_code} {s.json().get('error', '')}")

# 3. Layup yli mailan kannon
r = try_(lambda: engine.advise(ShotInput(distance_m=300, hazard={"front_m": 250, "back_m": 270}), BAG))
if not isinstance(r, str):
    r = f"{r.strategy} {r.target_m} m, {r.club.label} ({r.club.carry_m} m), riski {r.risk}, short={r.short_of_target}"
show("3 300 m, este 250–270", r)

# 4. LLM-jäsennin
for label, text, reply in [
    ("4a etumerkki vs. suunta", "150 m, 5 m alamäkeen", llm_reply(distance_m=150, elevation_m=5, elevation_dir="alamäki")),
    ("4b keksitty nolla tuuli", "150 m kovaa vastaan", llm_reply(distance_m=150, wind_speed_ms=0, wind_clock=12)),
    ("4c lie ristiriita", "150 m karheikosta", llm_reply(distance_m=150, lie="bunker")),
    ("4d kello ristiriita", "150 m, myötätuuli 4 m/s", llm_reply(distance_m=150, wind_speed_ms=4, wind_clock=12)),
]:
    res = try_(lambda: parsing.parse_text(text, Fake(reply)))
    if not isinstance(res, str):
        i = res.input
        res = f"korkeus {i.elevation_m}, tuuli {i.wind_speed_ms} kello {i.wind_clock}, lie {i.lie}, check {res.check}"
    show(f"4 {label}: '{text}'", res)

# 5. Pyyntöraja ja host
codes = [c.post("/api/parse", json={"text": "150 m"}).status_code for _ in range(35)]
show("5a 35 × /api/parse samasta IP:stä", f"{codes.count(200)} × 200, {codes.count(429)} × 429")
readme = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
show("5b README:n käynnistyskomento", "0.0.0.0" if "--host 0.0.0.0 --port 8000\n" in readme.split("```")[1] else "127.0.0.1")

# 6. Pienet
res = try_(lambda: parsing.parse_text("150 m, tuuli 3-5 m/s vastaan", None).input.model_dump())
show("6a '150 m, tuuli 3-5 m/s vastaan'", str(res if isinstance(res, str) else {k: res[k] for k in ("hazard", "wind_speed_ms")}))
r = try_(lambda: engine.advise(ShotInput(distance_m=150), [BAG[0]]).club.label)
show("6b bägissä vain driver, väylältä", str(r))
show("6c GET /api/docs", str(c.get("/api/docs").status_code))

w = max(len(n) for n, _ in rows)
for n, v in rows:
    print(f"{n:<{w}}  {v}")
