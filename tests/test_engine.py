"""Hyväksymiskriteerit laskentamoottorille. Kirjoitettu ennen toteutusta."""

import random
from typing import Any

import pytest

from app import engine
from app.models import ShotInput

BAG = engine.default_bag()
CARRY = {c.id: c.carry_m for c in BAG}


def advise(**kw):
    return engine.advise(ShotInput(**kw), BAG)


def random_shots(n=400, seed=7, with_hazard=None):
    rnd = random.Random(seed)
    out = []
    while len(out) < n:
        d = rnd.randint(40, 300)
        kw: dict[str, Any] = dict(
            distance_m=d,
            wind_speed_ms=rnd.choice([0, 0, 2, 4, 6, 9, 12]),
            wind_clock=rnd.randint(1, 12),
            elevation_m=rnd.choice([0, 0, -12, -5, 3, 8, 15]),
            lie=rnd.choice(["tee", "fairway", "rough", "bunker"]),
        )
        if with_hazard is not False and (with_hazard or rnd.random() < 0.6) and d > 60:
            front = rnd.randint(25, d - 20)
            back = rnd.randint(front + 3, min(front + 40, d - 1))
            kw["hazard"] = {"front_m": front, "back_m": back}
            if rnd.random() < 0.5:
                kw["layup_pref_m"] = rnd.choice([50, 70, 90, 110])
        out.append(ShotInput(**kw))
    return out


# --- Tyynellä valitaan lyhyin maila, joka kantaa vähintään matkan −3 m ---------------


@pytest.mark.parametrize("distance", range(60, 194))  # 3-puu 190 m on pisin väylältä
def test_calm_picks_shortest_club_reaching_distance_minus_3(distance):
    a = advise(distance_m=distance, lie="fairway")
    eligible = sorted((c for c in BAG if c.id != "D"), key=lambda c: c.carry_m)
    reaching = [c for c in eligible if c.carry_m >= distance - 3]
    assert a.plays_like_m == distance
    assert a.adjustments == [] or all(adj.meters == 0 for adj in a.adjustments)
    assert a.club.id == reaching[0].id
    assert a.strategy == "direct"


def test_calm_exact_boundary():
    # 7-rauta kantaa 135: 138 m → 7-rauta riittää (135 ≥ 135), 139 m → 6-rauta.
    assert advise(distance_m=138).club.id == "7i"
    assert advise(distance_m=139).club.id == "6i"


def test_driver_only_from_tee():
    assert advise(distance_m=215, lie="fairway").club.id != "D"
    assert advise(distance_m=215, lie="tee").club.id == "D"
    for shot in random_shots():
        a = engine.advise(shot, BAG)
        clubs = [a.club] + [o.club for o in a.alternatives]
        if shot.lie != "tee":
            assert all(c.id != "D" for c in clubs)


def test_too_far_uses_longest_club_and_flags_it():
    a = advise(distance_m=300, lie="fairway")
    assert a.club.id == "3w"
    assert a.short_of_target is True
    assert a.risk == "high"


# --- Nyrkkisäännöt ----------------------------------------------------------------------


def test_headwind_plus_2_percent_per_ms():
    a = advise(distance_m=150, wind_speed_ms=5, wind_clock=12)
    wind = next(x for x in a.adjustments if x.key == "wind")
    assert wind.meters == 15
    assert a.plays_like_m == 165


def test_tailwind_minus_1_percent_per_ms():
    a = advise(distance_m=150, wind_speed_ms=4, wind_clock=6)
    wind = next(x for x in a.adjustments if x.key == "wind")
    assert wind.meters == -6
    assert a.plays_like_m == 144


def test_elevation_one_to_one():
    up = advise(distance_m=130, elevation_m=8)
    down = advise(distance_m=130, elevation_m=-8)
    assert up.plays_like_m == 138
    assert down.plays_like_m == 122


@pytest.mark.parametrize("lie,adj", [("rough", 15), ("bunker", 24)])
def test_lie_reduces_club_distance(lie, adj):
    # Karheikko: maila kantaa 90 % → tarvitaan 135 / 0,90 = 150 → +15.
    # Bunkkeri: 85 % → 135 / 0,85 = 158,8 → +24.
    a = advise(distance_m=135, lie=lie)
    assert next(x for x in a.adjustments if x.key == "lie").meters == adj


def test_crosswind_aim_half_percent_per_ms():
    a = advise(distance_m=150, wind_speed_ms=4, wind_clock=3)
    assert a.aim.direction == "right"
    assert a.aim.meters == 3
    b = advise(distance_m=150, wind_speed_ms=8, wind_clock=9)
    assert b.aim.direction == "left"
    assert b.aim.meters == 6
    assert advise(distance_m=150).aim.direction == "center"


# --- Säädöt summautuvat pelimatkaksi, myös layupissa ----------------------------------


def test_adjustments_sum_to_plays_like_everywhere():
    layups = 0
    for shot in random_shots(600):
        a = engine.advise(shot, BAG)
        assert a.target_m + sum(x.meters for x in a.adjustments) == a.plays_like_m, shot
        layups += a.strategy == "layup"
    assert layups > 50  # varmistetaan, että layup-polku oikeasti testattiin


def test_adjustments_sum_in_specific_layup():
    a = advise(
        distance_m=200, wind_speed_ms=6, wind_clock=1, elevation_m=-5, lie="rough",
        hazard={"front_m": 150, "back_m": 175}, layup_pref_m=90,
    )
    assert a.strategy == "layup"
    assert a.target_m + sum(x.meters for x in a.adjustments) == a.plays_like_m


# --- Esteen ylitys vaatii 10 m marginaalin, layup aina esteen edessä --------------------


def test_hazard_carry_with_enough_margin_goes_direct():
    # Tyyni, väylä: 150 m → 5-rauta (155). Takareuna 145 → marginaali 10 → suoraan.
    a = advise(distance_m=150, hazard={"front_m": 120, "back_m": 145})
    assert a.strategy == "direct"
    assert a.club.id == "5i"
    assert a.hazard_margin_m == 10


def test_hazard_carry_without_margin_lays_up():
    # Takareuna 146 → marginaali 9 → layup.
    a = advise(distance_m=150, hazard={"front_m": 120, "back_m": 146})
    assert a.strategy == "layup"
    assert a.target_m < 120
    assert a.club.carry_m <= 120 - 10


def test_layup_target_respects_favourite_distance():
    a = advise(distance_m=220, lie="fairway", hazard={"front_m": 180, "back_m": 200}, layup_pref_m=90)
    assert a.strategy == "layup"
    assert a.target_m == 130


def test_layup_target_always_before_hazard():
    seen = 0
    for shot in random_shots(600, seed=11, with_hazard=True):
        a = engine.advise(shot, BAG)
        front_pl, back_pl = engine.hazard_window(shot)
        if a.strategy == "layup":
            seen += 1
            assert a.target_m <= shot.hazard.front_m - 10, shot
            if not a.partial_swing:
                assert a.club.carry_m <= front_pl - 10, shot
        else:
            assert a.club.carry_m >= back_pl + 10, shot
    assert seen > 50


# --- Vaihtoehtomailat eivät riko esteen rajaa ------------------------------------------


def test_alternatives_never_break_hazard_window():
    for shot in random_shots(600, seed=3, with_hazard=True):
        a = engine.advise(shot, BAG)
        front_pl, back_pl = engine.hazard_window(shot)
        assert len(a.alternatives) <= 2
        for opt in a.alternatives:
            c = opt.club.carry_m
            assert c >= back_pl + 10 or c <= front_pl - 10, (shot, opt)
            if opt.kind == "layup":
                assert opt.target_m < shot.hazard.front_m
            assert opt.club.id != a.club.id or opt.kind != a.strategy


def test_two_alternatives_without_hazard():
    a = advise(distance_m=140)
    assert len(a.alternatives) == 2
    ids = {o.club.id for o in a.alternatives}
    assert a.club.id not in ids


# --- Riskitaso -------------------------------------------------------------------------


def test_risk_levels():
    assert advise(distance_m=140).risk == "low"
    assert advise(distance_m=140, lie="bunker").risk == "medium"
    # Marginaali 10–20 → keskitaso.
    assert advise(distance_m=150, hazard={"front_m": 120, "back_m": 140}).risk == "medium"
    # Marginaali yli 20 → matala.
    assert advise(distance_m=150, hazard={"front_m": 100, "back_m": 120}).risk == "low"


def test_round_half_away_from_zero():
    assert engine.round_m(2.5) == 3
    assert engine.round_m(-2.5) == -3
    assert engine.round_m(7.49) == 7


def test_deterministic():
    for s in random_shots(50, seed=5):
        assert engine.advise(s, BAG) == engine.advise(s.model_copy(), BAG)


def test_shorter_alternative_offered_when_it_also_clears_hazard():
    a = advise(distance_m=120, hazard={"front_m": 30, "back_m": 60})
    assert a.club.id == "8i"
    assert "9i" in {o.club.id for o in a.alternatives}
