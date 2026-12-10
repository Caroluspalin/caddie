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


def test_eval_table_has_ten_cases():
    assert len(EVAL) == 10


@pytest.mark.parametrize("case", EVAL, ids=[c["text"][:30] for c in EVAL])
def test_rule_parser_eval_table(case):
    res = parsing.parse_text(case["text"], llm=None)
    assert res.source == "rules"
    assert actual_fields(res.input) == expected_full(case)


def test_llm_parser_valid_json_is_used():
    reply = {
        "distance_m": 150, "wind_speed_ms": 8, "wind_clock": 1, "elevation_m": -5,
        "lie": None, "hazard_front_m": None, "hazard_back_m": None, "layup_pref_m": None,
    }
    llm = FakeLLM(json_reply=reply)
    res = parsing.parse_text("mitä tahansa 150", llm=llm)
    assert res.source == "llm"
    assert res.input.distance_m == 150 and res.input.wind_clock == 1
    assert res.input.lie == "fairway"


@pytest.mark.parametrize(
    "bad_reply",
    [
        "tämä ei ole JSONia",
        {"distance_m": 9999, "wind_speed_ms": 0, "wind_clock": 12, "elevation_m": 0, "lie": None,
         "hazard_front_m": None, "hazard_back_m": None, "layup_pref_m": None},
        {"distance_m": 150, "lie": "puu"},
        {"distance_m": 150, "wind_speed_ms": 0, "wind_clock": 12, "elevation_m": 0, "lie": "fairway",
         "hazard_front_m": 160, "hazard_back_m": 140, "layup_pref_m": None, "evil": "<script>"},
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
