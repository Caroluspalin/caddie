"""Caddien selitys: 2–3 lausetta suomeksi.

LLM saa valmiin tuloksen ja kirjoittaa siitä selityksen. Koodi tarkistaa tekstin:
jos siinä on lukuja tai mailoja, joita tuloksessa ei ole, tai lauseita on väärä määrä,
käytetään sääntöpohjaista tekstiä. Ilman LLM:ää käytetään aina sääntöpohjaista tekstiä.
"""

from __future__ import annotations

import json
import logging
import re

from .engine import round_m
from .llm import LLM
from .models import Advice, Explanation, ShotInput

log = logging.getLogger("caddie.explain")

MAX_CHARS = 420
SIDE = {"right": "oikealle", "left": "vasemmalle"}
FROM_SIDE = {"right": "oikealta", "left": "vasemmalta"}
ADJ_PHRASE = {
    "Vastatuuli": "vastatuuli lisää {} m",
    "Myötätuuli": "myötätuuli vähentää {} m",
    "Ylämäki": "ylämäki lisää {} m",
    "Alamäki": "alamäki vähentää {} m",
    "Karheikko": "karheikko lisää {} m",
    "Bunkkeri": "bunkkeri lisää {} m",
}


def count_sentences(text: str) -> int:
    parts = [p for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p.strip()]
    return len(parts)


def rules_text(shot: ShotInput, a: Advice) -> str:
    s: list[str] = []
    phrases = [ADJ_PHRASE[x.label].format(abs(x.meters)) for x in a.adjustments]
    adj = " ja ".join([", ".join(phrases[:-1]), phrases[-1]]) if len(phrases) > 1 else "".join(phrases)
    if a.strategy == "layup":
        front = round_m(shot.hazard.front_m) if shot.hazard else a.target_m
        s.append(f"Esteen ylitys ei onnistu 10 metrin varalla, joten pelaa layup {a.target_m} metriin, "
                 f"turvallisesti ennen esteen etureunaa ({front} m).")
        if a.partial_swing:
            s.append(f"Lyö vajaa lyönti mailalla {a.club.label}, pelimatka on {a.plays_like_m} m.")
        else:
            tail = f" ({adj})" if adj else ""
            s.append(f"{a.club.label} kantaa {a.club.carry_m} m, ja pelimatka on {a.plays_like_m} m{tail}.")
    else:
        if adj:
            s.append(f"Pelimatka on {a.plays_like_m} m, koska {adj}.")
        else:
            s.append(f"Olosuhteet eivät muuta matkaa, joten pelimatka on {a.plays_like_m} m.")
        if a.short_of_target:
            s.append(f"{a.club.label} on pisin mailasi ({a.club.carry_m} m), joten varaudu lähestymiseen.")
        elif a.hazard_margin_m is not None:
            s.append(f"{a.club.label} kantaa {a.club.carry_m} m ja ylittää esteen {a.hazard_margin_m} metrin varalla.")
        else:
            s.append(f"{a.club.label} kantaa {a.club.carry_m} m, eli se on lyhyin maila, joka riittää.")
    if a.aim.direction != "center":
        s.append(f"Sivutuuli puhaltaa {FROM_SIDE['right' if a.aim.direction == 'right' else 'left']}, "
                 f"joten tähtää {a.aim.meters} m {SIDE[a.aim.direction]}.")
    elif len(s) < 3 and a.risk == "low":
        s.append("Tähtää suoraan kohteeseen ja lyö normaali svingi.")
    return " ".join(s[:3])


# --- Tarkistin ---------------------------------------------------------------------------

_CLUB_RE = re.compile(r"(\d+)\s*-?\s*(raut|raud|puu|puul|hybrid)\w*", re.I)
_WEDGE_RE = re.compile(r"\b(pw|gw|sw|lw|aw)\b", re.I)
_DRIVER_RE = re.compile(r"\b(driver\w*|draiveri\w*)", re.I)
# Raakadatan englanninkieliset arvot eivät kuulu golfarille näytettävään tekstiin.
_ENGLISH_RE = re.compile(r"\b(center\w*|fairway\w*|rough|bunker|low|medium|high|direct|wind_\w+)\b", re.I)
_KIND = {"raut": "rauta", "raud": "rauta", "puu": "puu", "puul": "puu", "hybrid": "hybridi"}


def _allowed(shot: ShotInput, a: Advice):
    clubs = [a.club] + [o.club for o in a.alternatives]
    numbers: set[str] = {"10"}  # esteen marginaali on sääntö, jonka saa mainita
    for v in [a.target_m, a.plays_like_m, a.aim.meters, a.hazard_margin_m, round_m(shot.distance_m),
              round_m(shot.elevation_m), shot.layup_pref_m, *[c.carry_m for c in clubs],
              *[x.meters for x in a.adjustments], *[o.target_m for o in a.alternatives],
              *[o.plays_like_m for o in a.alternatives]]:
        if v is not None:
            numbers.add(str(abs(round_m(v))))
    if shot.hazard:
        numbers |= {str(round_m(shot.hazard.front_m)), str(round_m(shot.hazard.back_m))}
    ws = shot.wind_speed_ms
    numbers |= {f"{ws:g}", f"{ws:g}".replace(".", ","), str(round_m(ws))}
    labels = {c.label.lower() for c in clubs}
    club_keys = set()
    for c in clubs:
        m = _CLUB_RE.fullmatch(c.label)
        if m:
            club_keys.add((m.group(1), _KIND[m.group(2).lower()]))
    return numbers, labels, club_keys, any(c.id == "D" for c in clubs)


def is_consistent(text: str, shot: ShotInput, a: Advice) -> bool:
    if not text or len(text) > MAX_CHARS or not 2 <= count_sentences(text) <= 3:
        return False
    if _ENGLISH_RE.search(text):
        return False
    numbers, labels, club_keys, driver_ok = _allowed(shot, a)
    rest = text
    for m in _CLUB_RE.finditer(text):
        if (m.group(1), _KIND[m.group(2).lower()]) not in club_keys:
            return False
    rest = _CLUB_RE.sub(" ", rest)
    for m in _WEDGE_RE.finditer(rest):
        if m.group(1).lower() not in labels:
            return False
    if _DRIVER_RE.search(rest) and not driver_ok:
        return False
    for n in re.findall(r"\d+(?:[.,]\d+)?", rest):
        if n not in numbers:
            return False
    return True


# --- LLM-selitys -------------------------------------------------------------------------

SYSTEM = """Olet golfcaddie. Kirjoita golfarille valmiista lyöntineuvosta selitys suomeksi.

Muoto: 2–3 lyhyttä lausetta, yhtenäistä tekstiä. Ei markdownia, luetteloita eikä tervehdyksiä.
1. lause: miksi pelimatka eroaa kohteen matkasta (mainitse säädöt metreinä). Jos säätöjä ei ole, sano lyhyesti, että olosuhteet eivät muuta matkaa.
2. lause: valittu maila ja miksi se sopii (esteen marginaali tai layup, jos ne on annettu).
3. lause (vapaaehtoinen): tähtäys tai riski.

Säännöt:
- Älä laske mitään itse. Käytä vain faktoissa annettuja lukuja ja mailan nimeä täsmälleen sellaisenaan.
- Älä mainitse muita mailoja, kellonsuuntia tai lukuja.
- Kirjoita kaikki suomeksi: ei englanninkielisiä sanoja (esim. center, fairway, low, risk)."""

RISK_FI = {"low": "matala", "medium": "keskitaso", "high": "korkea"}
LIE_FI = {"tee": "tiiltä", "fairway": "väylältä", "rough": "karheikosta", "bunker": "bunkkerista"}


def _payload(shot: ShotInput, a: Advice) -> str:
    wind = "tyyni" if not shot.wind_speed_ms else f"{shot.wind_speed_ms:g} m/s"
    facts = {
        "strategia": "suoraan kohteeseen" if a.strategy == "direct" else "layup esteen eteen",
        "lyöntipaikka": LIE_FI[shot.lie],
        "tuuli": wind,
        "maila": a.club.label,
        "mailan_kanto_m": a.club.carry_m,
        "kohteen_matka_m": a.target_m,
        "pelimatka_m": a.plays_like_m,
        "säädöt": [f"{x.label.lower()} {'+' if x.meters > 0 else '−'}{abs(x.meters)} m" for x in a.adjustments],
        "tähtäys": "suoraan kohteeseen" if a.aim.direction == "center"
                   else f"{a.aim.meters} m {SIDE[a.aim.direction]}",
        "riski": RISK_FI[a.risk],
    }
    if shot.hazard:
        facts["este_m"] = f"{round_m(shot.hazard.front_m)}–{round_m(shot.hazard.back_m)}"
    if a.hazard_margin_m is not None:
        facts["marginaali_esteen_yli_m"] = a.hazard_margin_m
    if a.notes:
        facts["huomiot"] = a.notes
    return "Faktat:\n" + json.dumps(facts, ensure_ascii=False, indent=1)


def explain(shot: ShotInput, a: Advice, llm: LLM | None) -> Explanation:
    if llm is not None:
        try:
            text = llm.complete_text(SYSTEM, _payload(shot, a)).strip()
            if is_consistent(text, shot, a):
                return Explanation(text=text, source="llm")
            log.info("LLM-selitys hylättiin tarkistuksessa: %r", text[:200])
        except Exception as exc:
            log.warning("LLM-selitys epäonnistui: %s", type(exc).__name__)
    return Explanation(text=rules_text(shot, a), source="rules")
