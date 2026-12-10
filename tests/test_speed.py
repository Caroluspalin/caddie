"""Bugi 1: maila palautetaan heti. LLM-selitys haetaan erikseen /api/explain-reitiltä."""

import time

from .conftest import FakeLLM

SHOT = {"distance_m": 170, "wind_speed_ms": 8, "wind_clock": 1, "elevation_m": -5,
        "hazard": {"front_m": 140, "back_m": 158}, "layup_pref_m": 80}


class SlowLLM(FakeLLM):
    def complete_text(self, system, user):
        time.sleep(2)
        return super().complete_text(system, user)


def test_advice_does_not_wait_for_llm(make_client):
    llm = SlowLLM(text_reply="ei käytetä")
    client = make_client(llm)
    t0 = time.perf_counter()
    r = client.post("/api/advice", json=SHOT)
    elapsed = time.perf_counter() - t0
    assert r.status_code == 200
    assert elapsed < 0.3, elapsed
    assert llm.calls == []  # neuvo ei kutsu LLM:ää lainkaan
    body = r.json()
    assert body["explanation"]["source"] == "rules"  # sääntöteksti heti mukana
    assert body["advice"]["club"]["label"]


def test_explain_endpoint_uses_llm_when_consistent(make_client):
    client = make_client()
    a = client.post("/api/advice", json=SHOT).json()["advice"]
    text = f"Pelimatka on {a['plays_like_m']} m. {a['club']['label']} on oikea valinta."
    client = make_client(FakeLLM(text_reply=text))
    r = client.post("/api/explain", json=SHOT)
    assert r.status_code == 200
    assert r.json() == {"text": text, "source": "llm"}


def test_explain_endpoint_falls_back_to_rules(make_client):
    client = make_client(FakeLLM(text_reply="Ota 4-rauta. Pelimatka 999 m."))
    r = client.post("/api/explain", json=SHOT)
    assert r.status_code == 200
    assert r.json()["source"] == "rules"
    assert make_client().post("/api/explain", json=SHOT).json()["source"] == "rules"


def test_explain_endpoint_validates_input(make_client):
    r = make_client().post("/api/explain", json={"distance_m": 5000})
    assert r.status_code == 422
    assert r.json()["fields"][0]["field"] == "distance_m"
