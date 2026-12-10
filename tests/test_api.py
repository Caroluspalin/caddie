"""API: validointi, selkeät virheet, ei kaatumisia."""

import pytest


def test_advice_happy_path_without_api_key(client):
    r = client.post("/api/advice", json={"distance_m": 150, "wind_speed_ms": 5, "wind_clock": 12})
    assert r.status_code == 200
    body = r.json()
    assert body["advice"]["plays_like_m"] == 165
    assert body["explanation"]["source"] == "rules"
    assert body["advice"]["club"]["label"] in body["explanation"]["text"]


@pytest.mark.parametrize(
    "payload,field",
    [
        ({}, "distance_m"),
        ({"distance_m": -20}, "distance_m"),
        ({"distance_m": 5000}, "distance_m"),
        ({"distance_m": "pitkä"}, "distance_m"),
        ({"distance_m": 150, "wind_speed_ms": 60}, "wind_speed_ms"),
        ({"distance_m": 150, "wind_clock": 13}, "wind_clock"),
        ({"distance_m": 150, "lie": "puu"}, "lie"),
        ({"distance_m": 150, "hazard": {"front_m": 140, "back_m": 120}}, "hazard"),
        ({"distance_m": 150, "hazard": {"front_m": 140, "back_m": 160}}, None),
        ({"distance_m": 150, "extra": 1}, "extra"),
    ],
)
def test_invalid_input_returns_clear_finnish_error(client, payload, field):
    r = client.post("/api/advice", json=payload)
    assert r.status_code == 422
    body = r.json()
    assert isinstance(body["error"], str) and body["error"]
    assert all(isinstance(e["message"], str) and e["message"] for e in body["fields"])
    if field:
        assert any(field in e["field"] for e in body["fields"]), body
    # Viestit ovat suomeksi eivätkä vuoda Pydanticin englantia.
    text = " ".join(e["message"] for e in body["fields"])
    assert "Input should" not in text and "Field required" not in text


def test_malformed_json_does_not_crash(client):
    r = client.post("/api/advice", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 422
    assert "error" in r.json()


def test_bag_crud_and_validation(client):
    bag = client.get("/api/bag").json()
    assert len(bag) == 13
    assert bag[0]["id"] == "D"
    r = client.put("/api/bag/7i", json={"carry_m": 140})
    assert r.status_code == 200
    assert next(c for c in client.get("/api/bag").json() if c["id"] == "7i")["carry_m"] == 140
    assert client.put("/api/bag/7i", json={"carry_m": 5}).status_code == 422
    assert client.put("/api/bag/xx", json={"carry_m": 140}).status_code == 404


def test_advice_uses_updated_bag(client):
    client.put("/api/bag/7i", json={"carry_m": 150})
    r = client.post("/api/advice", json={"distance_m": 150})
    assert r.json()["advice"]["club"]["id"] == "7i"


def test_parse_endpoint_rules(client):
    r = client.post("/api/parse", json={"text": "150 metriä, kova vastatuuli vähän oikealta, alamäkeen"})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "rules"
    assert body["input"]["distance_m"] == 150
    assert body["input"]["wind_clock"] == 1


def test_parse_without_distance_is_clear_error(client):
    r = client.post("/api/parse", json={"text": "kova tuuli"})
    assert r.status_code == 422
    assert "matka" in r.json()["error"].lower()


def test_parse_rejects_too_long_text(client):
    r = client.post("/api/parse", json={"text": "x" * 301})
    assert r.status_code == 422


def test_shot_feedback_validation(client):
    assert client.post("/api/shots", json={"club_id": "7i", "result": "good"}).status_code == 201
    assert client.post("/api/shots", json={"club_id": "7i", "result": "meh"}).status_code == 422
    assert client.post("/api/shots", json={"club_id": "zz", "result": "good"}).status_code == 404


def test_static_index_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Caddie" in r.text


def test_state_change_requires_custom_header(client):
    # Suojaa ristiinsivustopyynnöiltä (CSRF), koska sovelluksessa ei ole kirjautumista.
    r = client.post("/api/shots", json={"club_id": "7i", "result": "good"}, headers={"X-Caddie": ""})
    assert r.status_code == 403
    r = client.put("/api/bag/7i", json={"carry_m": 140}, headers={"X-Caddie": "0"})
    assert r.status_code == 403
    assert client.get("/api/bag").status_code == 200


def test_index_renders_photo_tokens_from_photos_json(tmp_path):
    import json

    from fastapi.testclient import TestClient

    from app.main import create_app

    photos = tmp_path / "photos.json"
    photos.write_text(json.dumps({"hero": {
        "src": "https://images.unsplash.com/photo-x?ixid=a&w=800",
        "photographer": 'Testi "<Kuvaaja>"',
        "profile": "https://unsplash.com/@testi?utm_source=caddie&utm_medium=referral",
    }}), encoding="utf-8")
    app = create_app(db_path=str(tmp_path / "t.db"), llm=None, photos_path=str(photos))
    text = TestClient(app).get("/").text
    assert "{{" not in text
    assert 'src="https://images.unsplash.com/photo-x?ixid=a&amp;w=800"' in text
    assert "Testi &quot;&lt;Kuvaaja&gt;&quot;" in text  # escapattu, ei HTML-injektiota
    assert 'data-fallback="/assets/img/hero-fairway-800.jpg"' in text
    assert "Tyhjä väylä illan valossa" in text  # puuttuvat kentät paikallisista tiedoista


def test_index_falls_back_without_photos_json(tmp_path):
    from fastapi.testclient import TestClient

    from app.main import create_app

    bad = tmp_path / "photos.json"
    bad.write_text("{rikki", encoding="utf-8")
    app = create_app(db_path=str(tmp_path / "t.db"), llm=None, photos_path=str(bad))
    text = TestClient(app).get("/").text
    assert "{{" not in text
    assert 'src="/assets/img/hero-fairway-800.jpg"' in text
    assert "Bryce Wendler" in text
