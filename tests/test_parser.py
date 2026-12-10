"""Jäsennin: eval-taulukko (10 lausetta) + LLM-polun validointi valeasiakkaalla."""

import json
from pathlib import Path

import pytest

from app import parsing
from app.parsing import ParseError

from .conftest import FakeLLM

EVAL = json.loads((Path(__file__).parent / "parser_eval.json").read_text(encoding="utf-8"))["cases"]
DEFAULTS = {
    "wind_speed_ms": 0, "wind_clock": 12, "elevation_m": 0, "lie": "fairway",
    "hazard": None, "layup_pref_m": None,
}


def expected_full(case):
    exp = dict(DEFAULTS)
    exp.update(case["expected"])
    return exp


def actual_fields(shot):
    d = shot.model_dump()
    if d["hazard"]:
        d["hazard"] = {"front_m": d["hazard"]["front_m"], "back_m": d["hazard"]["back_m"]}
    return {k: d[k] for k in ["distance_m", *DEFAULTS]}


def test_eval_table_has_at_least_ten_cases():
    assert len(EVAL) >= 15


@pytest.mark.parametrize("case", EVAL, ids=[c["text"][:30] for c in EVAL])
def test_rule_parser_eval_table(case):
    res = parsing.parse_text(case["text"], llm=None)
    assert res.source == "rules"
    assert actual_fields(res.input) == expected_full(case)
    assert sorted(res.check) == sorted(case["check"])


def test_llm_parser_valid_json_is_used():
    reply = {
        "distance_m": 150, "wind_speed_ms": 8, "wind_strength": None, "wind_clock": 1, "elevation_m": -5,
        "elevation_dir": "alamäki", "lie": None, "hazard_front_m": None, "hazard_back_m": None, "layup_pref_m": None,
    }
    llm = FakeLLM(json_reply=reply)
    res = parsing.parse_text("150 m, tuuli 8 m/s vähän oikealta, 5 m alamäkeen", llm=llm)
    assert res.source == "llm"
    assert res.input.distance_m == 150 and res.input.wind_clock == 1
    assert res.input.lie == "fairway"


@pytest.mark.parametrize(
    "bad_reply",
    [
        "tämä ei ole JSONia",
        {"distance_m": 9999, "wind_speed_ms": 0, "wind_strength": None, "wind_clock": 12, "elevation_m": 0,
         "elevation_dir": None, "lie": None, "hazard_front_m": None, "hazard_back_m": None, "layup_pref_m": None},
        {"distance_m": 150, "lie": "puu"},
        {"distance_m": 135, "wind_speed_ms": 0, "wind_strength": None, "wind_clock": 12, "elevation_m": 0,
         "elevation_dir": None, "lie": "fairway", "hazard_front_m": 160, "hazard_back_m": 140, "layup_pref_m": None,
         "evil": "<script>"},
    ],
)
def test_llm_invalid_output_falls_back_to_rules(bad_reply):
    llm = FakeLLM(json_reply=bad_reply)
    res = parsing.parse_text("135 m karheikosta", llm=llm)
    assert res.source == "rules"
    assert res.input.distance_m == 135 and res.input.lie == "rough"


def test_llm_error_falls_back_to_rules():
    res = parsing.parse_text("135 m karheikosta", llm=FakeLLM(raise_error=True))
    assert res.source == "rules"


def test_no_distance_raises_clear_error():
    with pytest.raises(ParseError) as e:
        parsing.parse_text("kova vastatuuli", llm=None)
    assert "matka" in str(e.value).lower()


def test_recognized_fields_reported():
    res = parsing.parse_text("135 m karheikosta", llm=None)
    assert set(res.recognized) == {"distance_m", "lie"}


# --- Bugi 2: tekoäly ei keksi lukuja ------------------------------------------------------

def llm_reply(**kw):
    base = {k: None for k in parsing.LLMParsed.model_fields}
    base.update(kw)
    return base


def test_llm_invented_elevation_is_dropped_and_flagged():
    # "alamäkeen" ilman lukua: LLM antoi −3 tai −5. Luku ei esiinny tekstissä → 0 ja "tarkista".
    llm = FakeLLM(json_reply=llm_reply(distance_m=170, elevation_m=-5, elevation_dir="alamäki"))
    res = parsing.parse_text("170 metriä alamäkeen", llm=llm)
    assert res.source == "llm"
    assert res.input.elevation_m == 0
    assert res.check == {"elevation_m": "alamäki"}


def test_llm_number_that_is_in_text_is_kept():
    llm = FakeLLM(json_reply=llm_reply(distance_m=170, elevation_m=-6, elevation_dir="alamäki"))
    res = parsing.parse_text("170 metriä, 6 metriä alamäkeen", llm=llm)
    assert res.input.elevation_m == -6 and res.check == {}


def test_llm_number_words_count_as_said():
    llm = FakeLLM(json_reply=llm_reply(distance_m=160, elevation_m=10, elevation_dir="ylämäki"))
    res = parsing.parse_text("satakuusikymmentä metriä, ylämäkeen kymmenen metriä", llm=llm)
    assert res.input.distance_m == 160 and res.input.elevation_m == 10 and res.check == {}


def test_llm_invented_hazard_and_layup_are_dropped():
    llm = FakeLLM(json_reply=llm_reply(distance_m=180, hazard_front_m=140, hazard_back_m=160, layup_pref_m=90))
    res = parsing.parse_text("180 m, vesieste edessä", llm=llm)
    assert res.input.hazard is None and res.input.layup_pref_m is None
    assert set(res.check) == {"hazard", "layup_pref_m"}


def test_llm_invented_wind_speed_is_dropped():
    llm = FakeLLM(json_reply=llm_reply(distance_m=150, wind_speed_ms=5, wind_clock=12))
    res = parsing.parse_text("150 m vastatuuleen", llm=llm)
    assert res.input.wind_speed_ms == 0 and res.input.wind_clock == 12
    assert "wind_speed_ms" in res.check


def test_llm_wind_word_is_mapped_by_code():
    # Sanallinen voimakkuus muutetaan luvuksi koodissa (kova = 8), ei tekoälyssä.
    llm = FakeLLM(json_reply=llm_reply(distance_m=150, wind_strength="kova", wind_clock=12))
    res = parsing.parse_text("150 m, kova vastatuuli", llm=llm)
    assert res.input.wind_speed_ms == 8 and res.check == {}


def test_llm_invented_distance_falls_back_to_rules():
    llm = FakeLLM(json_reply=llm_reply(distance_m=150))
    res = parsing.parse_text("135 m karheikosta", llm=llm)
    assert res.source == "rules" and res.input.distance_m == 135


@pytest.mark.parametrize("text,field,label", [
    ("170 metriä alamäkeen", "elevation_m", "alamäki"),
    ("140, jyrkkä ylämäki", "elevation_m", "ylämäki"),
    ("150 m vastatuuli", "wind_speed_ms", "tuuli"),
])
def test_rule_parser_flags_missing_numbers(text, field, label):
    res = parsing.parse_text(text, llm=None)
    assert getattr(res.input, field) == 0
    assert res.check == {field: label}


def test_number_words_to_digits():
    assert parsing.numbers_in_text("satakuusikymmentä, kymmenen ja kaksisataaviisitoista 7,5") == {160, 10, 215, 7.5}
    assert parsing.numbers_in_text("viisi kolmetoista yhdeksänkymmentäyhdeksän") == {5, 13, 99}
    assert parsing.numbers_in_text("satama ja kuusikko") == set()
