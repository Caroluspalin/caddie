"""Koodikatselmoinnin löydökset 1–6. Jokainen testi kaatui ennen korjausta."""

import pytest
from pydantic import ValidationError

from app import engine, explain, parsing
from app.models import ShotFeedback, ShotInput

from .conftest import FakeLLM
from .test_engine import random_shots

BAG = engine.default_bag()


# --- 1. Selityksen tarkistin -----------------------------------------------------------

@pytest.fixture
def crosswind():
    shot = ShotInput(distance_m=150, wind_speed_ms=6, wind_clock=3)  # tuuli oikealta → tähtää oikealle
    a = engine.advise(shot, BAG)
    assert a.aim.direction == "right" and a.strategy == "direct"
    return shot, a


def test_explain_number_words_are_checked(crosswind):
    shot, a = crosswind
    assert not explain.is_consistent(f"Pelimatka on satayhdeksänkymmentä metriä. {a.club.label} riittää.", shot, a)


@pytest.mark.parametrize("slang", ["seiska", "kasilla", "ysi", "puttari", "wedge", "kutonen", "kiila"])
def test_explain_rejects_club_slang(crosswind, slang):
    shot, a = crosswind
    assert not explain.is_consistent(f"Pelimatka on {a.plays_like_m} m. Ota {slang}, se riittää.", shot, a)


def test_explain_rejects_club_in_words_not_in_result(crosswind):
    shot, a = crosswind
    other = "seitsemän raudalla" if a.club.id != "7i" else "kuuden raudalla"
    assert not explain.is_consistent(f"Pelimatka on {a.plays_like_m} m. Lyö {other}.", shot, a)


def test_explain_direction_must_match_aim(crosswind):
    shot, a = crosswind
    base = f"Pelimatka on {a.plays_like_m} m. {a.club.label} riittää, tähtää {a.aim.meters} m"
    assert not explain.is_consistent(base + " vasemmalle.", shot, a)
    assert explain.is_consistent(base + " oikealle.", shot, a)


def test_explain_layup_must_match_strategy(crosswind):
    shot, a = crosswind
    assert not explain.is_consistent(f"Pelimatka on {a.plays_like_m} m. Pelaa layup mailalla {a.club.label}.", shot, a)
    lshot = ShotInput(distance_m=150, hazard={"front_m": 120, "back_m": 146})
    la = engine.advise(lshot, BAG)
    assert la.strategy == "layup"
    assert not explain.is_consistent(f"Pelimatka on {la.plays_like_m} m. Lyö suoraan mailalla {la.club.label}.", lshot, la)
    assert explain.is_consistent(f"Pelaa layup {la.target_m} metriin. {la.club.label} kantaa {la.club.carry_m} m.", lshot, la)


def test_explain_margin_10_only_when_it_is_the_fact():
    # Ennen: "10" oli aina sallittu, joten "marginaali 10 m" meni läpi, vaikka oikea on 17 m.
    shot = ShotInput(distance_m=170, hazard={"front_m": 140, "back_m": 158})
    a = engine.advise(shot, BAG)
    assert a.strategy == "direct" and a.hazard_margin_m == 17
    assert not explain.is_consistent(f"Pelimatka on {a.plays_like_m} m. {a.club.label} ylittää esteen 10 m varalla.", shot, a)


def test_rules_text_still_passes_stricter_checker():
    for shot in random_shots(400, seed=5):
        a = engine.advise(shot, BAG)
        assert explain.is_consistent(explain.rules_text(shot, a), shot, a), (shot, explain.rules_text(shot, a))


# --- 2. Pelimatkan rajat ---------------------------------------------------------------

def test_elevation_larger_than_distance_is_rejected(client):
    with pytest.raises(ValidationError):
        ShotInput(distance_m=10, elevation_m=-60)
    r = client.post("/api/advice", json={"distance_m": 10, "elevation_m": -60})
    assert r.status_code == 422
    assert r.json()["fields"][0]["field"] == "elevation_m"
    assert "Korkeusero" in r.json()["error"]


def test_plays_like_never_negative_and_sums():
    shots = [ShotInput(distance_m=d, elevation_m=-d, wind_speed_ms=w, wind_clock=6)
             for d in (10, 20, 40, 60) for w in (0, 10, 25)]
    for shot in shots + random_shots(300, seed=9):
        a = engine.advise(shot, BAG)
        assert a.plays_like_m >= 0, shot
        assert a.target_m + sum(x.meters for x in a.adjustments) == a.plays_like_m, shot


def test_extreme_plays_like_is_accepted_by_shots(client):
    a = client.post("/api/advice", json={"distance_m": 350, "wind_speed_ms": 25, "lie": "bunker"}).json()["advice"]
    assert a["plays_like_m"] > 400
    r = client.post("/api/shots", json={"club_id": a["club"]["id"], "result": "good", "plays_like_m": a["plays_like_m"]})
    assert r.status_code == 201


def test_plays_like_limit_has_finnish_label(client):
    r = client.post("/api/shots", json={"club_id": "7i", "result": "good", "plays_like_m": -1})
    assert r.status_code == 422
    assert r.json()["error"].startswith("Pelimatka:")
    with pytest.raises(ValidationError):
        ShotFeedback(club_id="7i", result="good", plays_like_m=engine.MAX_PLAYS_LIKE_M + 1)


def test_max_plays_like_bound_holds():
    worst = ShotInput(distance_m=350, wind_speed_ms=25, wind_clock=12, elevation_m=60, lie="bunker")
    assert engine.advise(worst, BAG).plays_like_m <= engine.MAX_PLAYS_LIKE_M


# --- 3. Layup ei voi olla mailan kantoa pidempi -----------------------------------------

def test_layup_target_within_club_reach_example():
    a = engine.advise(ShotInput(distance_m=300, hazard={"front_m": 250, "back_m": 270}), BAG)
    assert a.strategy == "layup"
    assert a.plays_like_m <= a.club.carry_m + engine.CALM_TOLERANCE_M
    assert a.risk in ("medium", "high")
    assert any("kantaa" in n for n in a.notes)


def test_layup_target_within_club_reach_everywhere():
    for shot in random_shots(600, seed=11, with_hazard=True):
        a = engine.advise(shot, BAG)
        if a.strategy == "layup" and not a.partial_swing:
            assert a.plays_like_m <= a.club.carry_m + engine.CALM_TOLERANCE_M, shot
            assert a.target_m <= shot.hazard.front_m - 10


def test_layup_alternatives_reach_their_target():
    for shot in random_shots(600, seed=13, with_hazard=True):
        a = engine.advise(shot, BAG)
        for o in a.alternatives:
            if o.kind == "layup":
                assert o.plays_like_m <= o.club.carry_m + engine.CALM_TOLERANCE_M, (shot, o)


# --- 4. LLM-jäsennin: etumerkki, nollat ja ristiriidat sääntöjäsentimen kanssa ----------

def reply(**kw):
    base = {k: None for k in parsing.LLMParsed.model_fields}
    base.update(kw)
    return base


def test_llm_elevation_sign_must_match_direction():
    res = parsing.parse_text("150 m, 5 m alamäkeen", FakeLLM(json_reply=reply(distance_m=150, elevation_m=5, elevation_dir="alamäki")))
    assert res.source == "llm" and res.input.elevation_m == 0 and res.check == {"elevation_m": "alamäki"}


def test_llm_zero_needs_support_in_text():
    res = parsing.parse_text("150 m kovaa vastaan", FakeLLM(json_reply=reply(distance_m=150, wind_speed_ms=0, wind_clock=12)))
    assert "wind_speed_ms" in res.check
    calm = parsing.parse_text("150 m, tyyntä", FakeLLM(json_reply=reply(distance_m=150, wind_speed_ms=0)))
    assert calm.check == {} and calm.input.wind_speed_ms == 0


def test_llm_lie_conflict_with_rules_is_flagged():
    res = parsing.parse_text("150 m karheikosta", FakeLLM(json_reply=reply(distance_m=150, lie="bunker")))
    assert "lie" in res.check


def test_llm_wind_clock_conflict_with_rules_is_flagged():
    res = parsing.parse_text("150 m, myötätuuli 4 m/s", FakeLLM(json_reply=reply(distance_m=150, wind_speed_ms=4, wind_clock=12)))
    assert "wind_clock" in res.check


def test_llm_agreeing_with_rules_has_no_flags():
    res = parsing.parse_text("150 m karheikosta, myötätuuli 4 m/s",
                             FakeLLM(json_reply=reply(distance_m=150, lie="rough", wind_speed_ms=4, wind_clock=6)))
    assert res.check == {}


# --- 5. Pyyntöraja ja oletushost --------------------------------------------------------

def test_rate_limit_on_llm_routes(make_client):
    client = make_client(rate_limit=3)
    codes = [client.post("/api/parse", json={"text": "150 m"}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    r = client.post("/api/explain", json={"distance_m": 150})
    assert r.status_code == 429 and "hetki" in r.json()["error"]
    # Deterministinen laskenta ei ole rajoitettu.
    assert all(client.post("/api/advice", json={"distance_m": 150}).status_code == 200 for _ in range(10))


def test_readme_default_host_is_localhost():
    from pathlib import Path

    readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    first_block = readme.split("```")[1]
    assert "--host 127.0.0.1" in first_block and "0.0.0.0" not in first_block


# --- 6. Pienet ---------------------------------------------------------------------------

def test_wind_range_is_not_a_hazard():
    res = parsing.parse_text("150 m, tuuli 3-5 m/s vastaan", None)
    assert res.input.hazard is None and res.input.distance_m == 150 and res.input.wind_speed_ms == 5


def test_empty_bag_is_clear_error():
    with pytest.raises(engine.NoClubError):
        engine.advise(ShotInput(distance_m=150), [BAG[0]])  # vain driver, väylältä


def test_api_docs_off_by_default(make_client, monkeypatch):
    assert make_client().get("/api/docs").status_code == 404
    monkeypatch.setenv("CADDIE_DOCS", "1")
    assert make_client().get("/api/docs").status_code == 200


def test_rate_limiter_memory_is_bounded(monkeypatch):
    # Turvakatselmointi: siivous poisti vain jo tyhjät jonot, joten vanhat IP:t jäivät muistiin.
    from app import main

    now = [1000.0]
    monkeypatch.setattr(main.time, "monotonic", lambda: now[0])
    rl = main.RateLimiter(limit=5, window_s=60, max_keys=100)
    for i in range(1000):
        rl.allow(f"10.0.{i // 256}.{i % 256}")
        now[0] += 0.001
    assert len(rl.hits) <= 100
    now[0] += 61  # kaikki vanhenevat
    rl.allow("10.9.9.9")
    rl.allow("10.9.9.10")
    assert len(rl.hits) <= 100


def test_rate_limiter_groups_ipv6_by_prefix():
    from app import main

    rl = main.RateLimiter(limit=2)
    assert rl.allow("2001:db8:1:2::1") and rl.allow("2001:db8:1:2::ffff")
    assert not rl.allow("2001:db8:1:2:aaaa::3")  # sama /64-verkko
    assert rl.allow("2001:db8:1:3::1")
