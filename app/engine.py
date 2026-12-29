"""Deterministinen lyöntilaskenta. Tekoäly ei koskaan laske mailaa tai matkoja, vain tämä moduuli.

NYRKKISÄÄNNÖT (tuoteomistajan hyväksymät):
  1. Vastatuuli pidentää: +2 % matkasta jokaista m/s kohden.
  2. Myötätuuli lyhentää: −1 % matkasta jokaista m/s kohden.
  3. Tuuli jaetaan komponentteihin kellotaulun mukaan (12 = vastatuuli, 3 = oikealta):
     vasta/myötä = nopeus × cos(kulma), sivu = nopeus × sin(kulma).
  4. Korkeusero 1:1: kohde 5 m ylempänä → pelimatka +5 m. Koskee vain viheriötä, ei
     layup-pistettä eikä estettä (niiden korkeutta ei tiedetä).
  5. Lyöntipaikka: karheikossa maila kantaa 90 %, bunkkerissa 85 % normaalista. Tämä
     näytetään pelimatkan säätönä: tarvittava kanto = matka / 0,90 (tai / 0,85).
  6. Tyynellä valitaan lyhyin maila, jonka kanto on vähintään pelimatka − 3 m.
  7. Driver vain tiiltä.
  8. Esteen ylitys vaatii, että kanto ≥ esteen takareuna (pelimatkana) + 10 m.
     Muuten layup: kohde vähintään 10 m ennen esteen etureunaa, ja mailan kanto
     enintään etureuna (pelimatkana) − 10 m.
  9. Sivutuulen tähtäys: 0,5 % kantomatkasta jokaista sivutuulen m/s kohden, tuulen puolelle.
 10. Riski: korkea, jos mikään maila ei riitä; keskitaso, jos marginaali esteeseen on alle
     20 m, lyönti on bunkkerista, vajaa lyönti tai layup jää lempimatkaa lyhyemmäksi; muuten matala.
 11. Layup-kohde ei voi olla pidempi kuin valitun mailan kanto: jos pisin turvallinen maila
     ei yllä kohteeseen, kohdetta lyhennetään, kunnes maila riittää (huomio + riski keskitaso).
 12. Pelimatka on aina vähintään 0 m: jyrkkä alamäki rajataan niin, ettei summa mene negatiiviseksi.
     Korkeusero ei saa olla suurempi kuin matka (syötteen validointi).
 13. Jos mailan hajonta on mitattu, lasketaan osuus lyönneistä, joka jää esteeseen (kanto
     normaalijakautunut). Vähintään 10 % nostaa riskin keskitasolle ja vähintään 25 % korkeaksi.
     Hajonta ei vaihda mailaa. Ilman mittauksia prosenttia ei arvata.

Pyöristys: jokainen säätö pyöristetään kokonaisiksi metreiksi (puolikkaat poispäin nollasta),
ja pelimatka on matka + pyöristettyjen säätöjen summa. Näin näytetyt luvut summautuvat aina.
"""

from __future__ import annotations

import math

from .models import (
    LIMITS,
    Adjustment,
    Advice,
    Aim,
    Club,
    LIE_LABELS,
    Option,
    ShotInput,
    WindComponents,
)

HEADWIND_PCT_PER_MS = 0.02
TAILWIND_PCT_PER_MS = 0.01
LIE_CARRY_FACTOR = {"tee": 1.0, "fairway": 1.0, "rough": 0.90, "bunker": 0.85}
CALM_TOLERANCE_M = 3
HAZARD_CARRY_MARGIN_M = 10
LAYUP_MARGIN_M = 10
AIM_PCT_PER_MS = 0.005
LOW_RISK_MARGIN_M = 20
HAZARD_MEDIUM_PCT = 10
HAZARD_HIGH_PCT = 25
MAX_PLAYS_LIKE_M = LIMITS["plays_like_m"][1]


class NoClubError(ValueError):
    """Bägissä ei ole yhtään mailaa, jota voi käyttää tästä lyöntipaikasta."""

DEFAULT_BAG: list[tuple[str, str, str, int]] = [
    ("D", "Driver", "driver", 210),
    ("3w", "3-puu", "wood", 190),
    ("5w", "5-puu", "wood", 175),
    ("4h", "4-hybridi", "hybrid", 165),
    ("5i", "5-rauta", "iron", 155),
    ("6i", "6-rauta", "iron", 145),
    ("7i", "7-rauta", "iron", 135),
    ("8i", "8-rauta", "iron", 125),
    ("9i", "9-rauta", "iron", 115),
    ("PW", "PW", "wedge", 105),
    ("GW", "GW", "wedge", 92),
    ("SW", "SW", "wedge", 78),
    ("LW", "LW", "wedge", 62),
]


def default_bag() -> list[Club]:
    return [Club(id=i, label=label, kind=kind, carry_m=c) for i, label, kind, c in DEFAULT_BAG]


def round_m(x: float) -> int:
    """Pyöristys kokonaisiksi metreiksi, puolikkaat poispäin nollasta (2,5 → 3, −2,5 → −3)."""
    return int(math.copysign(math.floor(abs(x) + 0.5), x))


def wind_components(shot: ShotInput) -> tuple[float, float]:
    """Palauttaa (vastatuuli, sivutuuli oikealta) m/s. Negatiivinen vastatuuli = myötätuuli."""
    angle = math.radians((shot.wind_clock % 12) * 30)
    head = shot.wind_speed_ms * math.cos(angle)
    cross = shot.wind_speed_ms * math.sin(angle)
    # Poistetaan liukulukujen kohina (esim. cos 90° = 6e-17).
    return round(head, 6), round(cross, 6)


def _wind_pct(head_ms: float) -> float:
    if head_ms > 0:
        return HEADWIND_PCT_PER_MS * head_ms
    return TAILWIND_PCT_PER_MS * head_ms  # head_ms < 0 → negatiivinen


def _adjustments(target: int, shot: ShotInput, head_ms: float, include_elevation: bool):
    wind = round_m(target * _wind_pct(head_ms))
    elev = round_m(shot.elevation_m) if include_elevation else 0
    elev = max(elev, -(target + wind))  # pelimatka ei mene negatiiviseksi (sääntö 12)
    base = target + wind + elev
    lie = round_m(base / LIE_CARRY_FACTOR[shot.lie] - base)
    items = []
    if wind:
        items.append(Adjustment(key="wind", label="Vastatuuli" if wind > 0 else "Myötätuuli", meters=wind))
    if elev:
        items.append(Adjustment(key="elevation", label="Ylämäki" if elev > 0 else "Alamäki", meters=elev))
    if lie:
        items.append(Adjustment(key="lie", label=LIE_LABELS[shot.lie], meters=lie))
    return items, target + wind + elev + lie


def hazard_window(shot: ShotInput) -> tuple[float, float]:
    """Esteen etu- ja takareuna pelimatkana (tuuli ja lyöntipaikka huomioitu, korkeus ei)."""
    if shot.hazard is None:
        return (math.inf, -math.inf)
    head, _ = wind_components(shot)
    factor = (1 + _wind_pct(head)) / LIE_CARRY_FACTOR[shot.lie]
    return shot.hazard.front_m * factor, shot.hazard.back_m * factor


def _eligible(bag: list[Club], lie: str) -> list[Club]:
    clubs = [c for c in bag if lie == "tee" or c.kind != "driver"]
    return sorted(clubs, key=lambda c: c.carry_m)


def _safe(club: Club, window: tuple[float, float]) -> bool:
    front_pl, back_pl = window
    return club.carry_m >= back_pl + HAZARD_CARRY_MARGIN_M or club.carry_m <= front_pl - LAYUP_MARGIN_M


def hazard_pct(club: Club, window: tuple[float, float]) -> int | None:
    """Osuus (%) lyönneistä, joiden kanto osuu esteeseen (sääntö 13)."""
    if club.spread_m is None or window[1] < window[0]:
        return None

    def below(x: float) -> float:
        return 0.5 * (1 + math.erf((x - club.carry_m) / (club.spread_m * math.sqrt(2))))

    return round_m(100 * (below(window[1]) - below(window[0])))


def _layup_plan(shot: ShotInput, clubs: list[Club], head: float, window):
    """Layup-kohde ja maila. Kohde on aina vähintään 10 m ennen esteen etureunaa."""
    assert shot.hazard is not None
    max_target = shot.hazard.front_m - LAYUP_MARGIN_M
    if shot.layup_pref_m is not None:
        target = min(max(shot.distance_m - shot.layup_pref_m, 10), max_target)
    else:
        target = max_target
    target = min(round_m(target), math.floor(max_target))
    adjustments, plays_like = _adjustments(target, shot, head, include_elevation=False)
    front_pl, _ = window
    safe = [c for c in clubs if c.carry_m <= front_pl - LAYUP_MARGIN_M]
    if safe:
        club = min(safe, key=lambda c: (abs(c.carry_m - plays_like), -c.carry_m))
        # Sääntö 11: kohde lyhenee, jos pisinkään turvallinen maila ei yllä siihen.
        shortened = False
        while target > 10 and plays_like > club.carry_m + CALM_TOLERANCE_M:
            target -= 1
            adjustments, plays_like = _adjustments(target, shot, head, include_elevation=False)
            shortened = True
        return target, adjustments, plays_like, club, False, safe, shortened
    return target, adjustments, plays_like, clubs[0], True, [], False


def advise(shot: ShotInput, bag: list[Club]) -> Advice:
    head, cross = wind_components(shot)
    clubs = _eligible(bag, shot.lie)
    if not clubs:
        raise NoClubError("Bägissä ei ole mailaa, jolla voi lyödä tästä lyöntipaikasta.")
    window = hazard_window(shot)
    notes: list[str] = []

    target = round_m(shot.distance_m)
    adjustments, plays_like = _adjustments(target, shot, head, include_elevation=True)
    reaching = [c for c in clubs if c.carry_m >= plays_like - CALM_TOLERANCE_M]
    club = reaching[0] if reaching else clubs[-1]
    short_of_target = not reaching
    strategy = "direct"
    partial = False
    margin: int | None = None
    layup = None

    if shot.hazard is not None:
        layup = _layup_plan(shot, clubs, head, window)
        if club.carry_m >= window[1] + HAZARD_CARRY_MARGIN_M:
            margin = round_m(club.carry_m - window[1])
        else:
            strategy = "layup"
            target, adjustments, plays_like, club, partial, _, shortened = layup
            short_of_target = False
            if shortened:
                notes.append(f"Pisin turvallinen maila {club.label} kantaa {club.carry_m} m, "
                             f"joten layup jää {target} metriin ja seuraava lyönti on pidempi.")
            if partial:
                notes.append("Mikään täysi lyönti ei jää esteen eteen: lyö vajaa lyönti lyhyimmällä mailalla.")
            if shot.elevation_m:
                notes.append("Korkeusero koskee viheriötä, joten layupissa sitä ei huomioida.")

    if plays_like == 0 and shot.elevation_m < 0:
        notes.append("Alamäki on niin jyrkkä, että pelimatka rajattiin nollaan. Tarkista korkeusero.")
    if short_of_target:
        notes.append(f"Mikään maila ei yllä pelimatkaan {plays_like} m: lyö pisimmällä ja varaudu lähestymiseen.")

    alternatives = _alternatives(shot, clubs, club, strategy, plays_like, window, layup, head)

    risk = "low"
    if short_of_target:
        risk = "high"
    else:
        if strategy == "direct" and margin is not None and margin < LOW_RISK_MARGIN_M:
            risk = "medium"
        if shot.lie == "bunker" or partial or (strategy == "layup" and layup[6]):
            risk = "medium"

    in_hazard = None if partial else hazard_pct(club, window)
    if in_hazard is not None:
        if in_hazard >= HAZARD_HIGH_PCT:
            risk = "high"
        elif in_hazard >= HAZARD_MEDIUM_PCT and risk == "low":
            risk = "medium"

    aim_m = round_m(AIM_PCT_PER_MS * target * abs(cross))
    aim = Aim(direction="center" if aim_m == 0 else ("right" if cross > 0 else "left"), meters=aim_m)

    return Advice(
        strategy=strategy,
        club=club,
        target_m=target,
        plays_like_m=plays_like,
        adjustments=adjustments,
        aim=aim,
        risk=risk,
        short_of_target=short_of_target,
        partial_swing=partial,
        hazard_margin_m=margin,
        hazard_pct=in_hazard,
        wind=WindComponents(head_ms=round(head, 1), cross_ms=round(cross, 1)),
        alternatives=alternatives,
        notes=notes,
    )


def _alternatives(shot, clubs, club, strategy, plays_like, window, layup, head) -> list[Option]:
    """Kaksi vaihtoehtoa. Kumpikaan ei laskeudu esteeseen (kanto esteen rajojen ulkopuolella)."""
    out: list[Option] = []

    def add(opt: Option):
        if len(out) < 2 and all(o.club.id != opt.club.id or o.kind != opt.kind for o in out):
            if not (opt.club.id == club.id and opt.kind == strategy):
                out.append(opt)

    def direct_opt(c: Club, note: str) -> Option:
        return Option(kind="direct", club=c, target_m=round_m(shot.distance_m),
                      plays_like_m=plays_like if strategy == "direct" else _direct_pl(shot, head),
                      note=note)

    idx = clubs.index(club)
    longer = [c for c in clubs[idx + 1:] if _safe(c, window)]
    shorter = [c for c in reversed(clubs[:idx]) if _safe(c, window)]

    if strategy == "direct":
        if longer:
            c = longer[0]
            add(direct_opt(c, f"Varmempi pituus: kantaa {c.carry_m} m, voi mennä yli täydellä osumalla."))
        if layup is not None and not layup[4]:
            l_target, _, l_pl, l_club, _, _, _ = layup
            add(Option(kind="layup", club=l_club, target_m=l_target, plays_like_m=l_pl,
                       note=f"Pelaa varman päälle: layup {l_target} metriin esteen eteen."))
        for c in shorter:
            # Lyhyempi suora vaihtoehto vain, jos se ylittää myös esteen 10 m varalla.
            if shot.hazard is None or c.carry_m >= window[1] + HAZARD_CARRY_MARGIN_M:
                add(direct_opt(c, f"Pehmeämpi: kantaa {c.carry_m} m, jää lyhyeksi ilman täyttä osumaa."))
        for c in longer[1:]:
            add(direct_opt(c, f"Reilusti pidempi: kantaa {c.carry_m} m."))
    else:
        l_target, _, l_pl, l_club, partial, safe, _ = layup
        over = [c for c in clubs if c.carry_m >= window[1] + HAZARD_CARRY_MARGIN_M]
        if over:
            c = over[0]
            add(direct_opt(c, f"Rohkea ylitys: kantaa {c.carry_m} m, vaatii puhtaan osuman."))
        if not partial:
            i = safe.index(l_club)
            for c in [*safe[i + 1:i + 2], *reversed(safe[:i])]:
                if c.carry_m < l_pl - CALM_TOLERANCE_M:
                    continue  # ei yllä layup-kohteeseen (sääntö 11)
                add(Option(kind="layup", club=c, target_m=l_target, plays_like_m=l_pl,
                           note=f"Layup toisella mailalla: kantaa {c.carry_m} m, jää esteen eteen."))
    return out


def _direct_pl(shot: ShotInput, head: float) -> int:
    _, pl = _adjustments(round_m(shot.distance_m), shot, head, include_elevation=True)
    return pl
