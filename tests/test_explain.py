"""Caddien selitys: LLM:n teksti tarkistetaan koodilla, muuten sääntöpohjainen."""

import pytest

from app import engine, explain
from app.models import ShotInput

from .conftest import FakeLLM

BAG = engine.default_bag()


@pytest.fixture
def advice():
    shot = ShotInput(distance_m=150, wind_speed_ms=5, wind_clock=12, hazard={"front_m": 120, "back_m": 140})
    return shot, engine.advise(shot, BAG)


def test_rules_text_without_llm(advice):
    shot, a = advice
    e = explain.explain(shot, a, llm=None)
    assert e.source == "rules"
    assert a.club.label in e.text
    assert 2 <= explain.count_sentences(e.text) <= 3
    assert explain.is_consistent(e.text, shot, a)


def test_rules_text_consistent_across_many_scenarios():
    from .test_engine import random_shots

    for shot in random_shots(300, seed=21):
        a = engine.advise(shot, BAG)
        text = explain.rules_text(shot, a)
        assert explain.is_consistent(text, shot, a), (shot, text)
        assert 2 <= explain.count_sentences(text) <= 3, text


def test_llm_text_accepted_when_consistent(advice):
    shot, a = advice
    text = (
        f"Vastatuuli pidentää lyöntiä, joten pelimatka on {a.plays_like_m} metriä. "
        f"{a.club.label} ylittää esteen turvallisesti. Tähtää suoraan lippuun."
    )
    e = explain.explain(shot, a, llm=FakeLLM(text_reply=text))
    assert e.source == "llm"
    assert e.text == text


@pytest.mark.parametrize(
    "bad",
    [
        "Pelimatka on 171 metriä, lyö rauhassa. Hyvä lyönti.",  # luku, jota tuloksessa ei ole
        "Ota 4-rauta ja lyö pehmeästi. Tuuli auttaa.",  # maila, jota tuloksessa ei ole
        "Ota 3-puu. Se riittää.",
        "",
        "Yksi. Kaksi. Kolme. Neljä. Viisi lausetta on liikaa.",
        "Lyö suoraan centeriin. Riski on low.",  # englantia raakadatasta
    ],
)
def test_llm_text_rejected_falls_back(advice, bad):
    shot, a = advice
    e = explain.explain(shot, a, llm=FakeLLM(text_reply=bad))
    assert e.source == "rules"


def test_llm_error_falls_back(advice):
    shot, a = advice
    assert explain.explain(shot, a, llm=FakeLLM(raise_error=True)).source == "rules"


def test_finnish_words_like_riski_and_tee_are_allowed(advice):
    shot, a = advice
    text = f"Riski on keskitaso, joten tee rauhallinen svingi. {a.club.label} kantaa {a.club.carry_m} m."
    assert explain.is_consistent(text, shot, a)
