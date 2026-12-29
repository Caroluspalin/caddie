"""Oma bägi: mailojen hallinta, mitatut kannot, hajonta, evästeet ja vanhan kannan siirto."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import engine, explain
from app.main import BAG_COOKIE, NEW_BAGS_PER_HOUR, create_app
from app.models import Club, ShotInput
from app.store import MAX_CLUBS, Store


def club(client, club_id):
    return next(c for c in client.get("/api/bag/stats").json() if c["id"] == club_id)


def second_browser(client):
    return TestClient(client.app, headers={"X-Caddie": "1"})


# --- Mailojen hallinta -------------------------------------------------------------------

def test_add_rename_and_delete_club(client):
    r = client.post("/api/bag", json={"label": "  Vokey  52° ", "kind": "wedge", "carry_m": 100})
    assert r.status_code == 201
    new = r.json()
    assert new["label"] == "Vokey 52°"
    assert [c["carry_m"] for c in client.get("/api/bag").json()] == sorted(
        (c["carry_m"] for c in client.get("/api/bag").json()), reverse=True)
    assert client.put(f"/api/bag/{new['id']}", json={"label": "50°"}).json()["carry_m"] == 100
    assert client.post("/api/advice", json={"distance_m": 100}).json()["advice"]["club"]["label"] == "50°"
    assert client.delete(f"/api/bag/{new['id']}").status_code == 200
    assert client.delete(f"/api/bag/{new['id']}").status_code == 404


@pytest.mark.parametrize("body", [
    {"label": "   ", "kind": "iron", "carry_m": 100},
    {"label": "123", "kind": "iron", "carry_m": 100},
    {"label": "x" * 21, "kind": "iron", "carry_m": 100},
    {"label": "7-rauta", "kind": "putter", "carry_m": 100},
    {"label": "7-rauta", "kind": "iron", "carry_m": 500},
    {"label": "7-rauta", "kind": "iron"},
])
def test_invalid_club_is_finnish_error(client, body):
    r = client.post("/api/bag", json=body)
    assert r.status_code == 422
    assert r.json()["error"].startswith(("Nimi:", "Tyyppi:", "Kantomatka:", "Anna mailalle nimi"))


def test_bag_size_limits(client):
    for i in range(MAX_CLUBS - 13):
        assert client.post("/api/bag", json={"label": f"M{i}", "kind": "iron", "carry_m": 100}).status_code == 201
    assert client.post("/api/bag", json={"label": "liikaa", "kind": "iron", "carry_m": 100}).status_code == 409
    ids = [c["id"] for c in client.get("/api/bag").json()]
    assert [client.delete(f"/api/bag/{i}").status_code for i in ids] == [200] * (MAX_CLUBS - 1) + [409]


def test_added_driver_is_only_for_tee(client):
    client.post("/api/bag", json={"label": "Mini driver", "kind": "driver", "carry_m": 200})
    fairway = client.post("/api/advice", json={"distance_m": 200}).json()["advice"]
    tee = client.post("/api/advice", json={"distance_m": 200, "lie": "tee"}).json()["advice"]
    assert fairway["club"]["label"] == "3-puu" and tee["club"]["label"] == "Mini driver"


# --- Mitatut kannot ja hajonta --------------------------------------------------------------

def test_measured_carries_suggest_median_and_spread(client):
    r = client.post("/api/bag/7i/carries", json={"carries": [150, 152, 148, 151]})
    assert r.json()["suggestion"] is None and club(client, "7i")["spread_m"] is None
    r = client.post("/api/bag/7i/carries", json={"carries": [90]})  # huti ei vedä mediaania alas
    assert r.json()["suggestion"]["suggested_m"] == 150
    assert client.post("/api/suggestions/7i/accept").status_code == 200
    c = club(client, "7i")
    assert c["carry_m"] == 150 and c["measured"] == 5 and c["spread_m"] > 20
    assert client.get("/api/suggestions").json() == []


def test_measured_beats_feedback_and_dismiss_waits_for_new(client):
    for _ in range(5):
        client.post("/api/shots", json={"club_id": "7i", "result": "short"})
    client.post("/api/bag/7i/carries", json={"carries": [145] * 5})
    assert client.get("/api/suggestions").json()[0]["suggested_m"] == 145
    client.post("/api/suggestions/7i/dismiss")
    client.post("/api/bag/7i/carries", json={"carries": [145] * 4})
    assert client.get("/api/suggestions").json() == []
    client.post("/api/bag/7i/carries", json={"carries": [145]})
    assert client.get("/api/suggestions").json()[0]["suggested_m"] == 145


def test_manual_carry_change_resets_suggestion(client):
    client.post("/api/bag/7i/carries", json={"carries": [150] * 5})
    client.put("/api/bag/7i", json={"carry_m": 140})
    assert client.get("/api/suggestions").json() == []


@pytest.mark.parametrize("carries", [[], [5], ["x"], [150] * 51])
def test_invalid_carries(client, carries):
    r = client.post("/api/bag/7i/carries", json={"carries": carries})
    assert r.status_code == 422 and r.json()["error"].startswith("Kanto:")


def _bag(spread):
    return [Club(id="a", label="4-hybridi", kind="hybrid", carry_m=165, spread_m=spread),
            Club(id="b", label="PW", kind="wedge", carry_m=105)]


def test_spread_raises_hazard_risk_but_keeps_club():
    shot = ShotInput(distance_m=165, hazard={"front_m": 120, "back_m": 140})  # 25 m varaa
    plain, tight, wide = (engine.advise(shot, _bag(s)) for s in (None, 5, 30))
    assert (plain.risk, plain.hazard_pct) == ("low", None)
    assert (tight.risk, tight.hazard_pct) == ("low", 0)
    # P(120 < X < 140), X ~ N(165, 30): Φ(−0,833) − Φ(−1,5) = 0,2023 − 0,0668 = 13,5 %
    assert (wide.risk, wide.hazard_pct) == ("medium", 14)
    assert plain.club.id == tight.club.id == wide.club.id
    assert engine.advise(ShotInput(distance_m=165), _bag(30)).hazard_pct is None


def test_custom_club_name_number_is_not_a_distance():
    bag = [Club(id="a", label="Vokey 52°", kind="wedge", carry_m=100)]
    shot = ShotInput(distance_m=100)
    a = engine.advise(shot, bag)
    assert explain.is_consistent("Pelimatka on 100 m. Vokey 52° kantaa 100 m.", shot, a)
    assert not explain.is_consistent("Pelimatka on 52 m. Vokey 52° kantaa 100 m.", shot, a)


# --- Oma bägi selaimelle ----------------------------------------------------------------------

def test_each_browser_has_own_bag(client):
    other = second_browser(client)
    client.put("/api/bag/7i", json={"carry_m": 150})
    assert club(client, "7i")["carry_m"] == 150 and club(other, "7i")["carry_m"] == 135
    other.put("/api/bag/7i", json={"carry_m": 120})
    assert club(client, "7i")["carry_m"] == 150 and club(other, "7i")["carry_m"] == 120
    mine = client.post("/api/bag", json={"label": "Oma", "kind": "iron", "carry_m": 99}).json()["id"]
    assert other.put(f"/api/bag/{mine}", json={"carry_m": 50}).status_code == 404


def test_reading_or_failing_creates_no_bag(client):
    client.get("/api/bag")
    client.post("/api/advice", json={"distance_m": 150})
    client.put("/api/bag/xx", json={"carry_m": 100})
    client.put("/api/bag/7i", json={"carry_m": 1})
    client.post("/api/suggestions/7i/accept")
    assert BAG_COOKIE not in client.cookies
    with sqlite3.connect(client.app.state.store.path) as db:
        assert db.execute("SELECT COUNT(*) FROM bags").fetchone()[0] == 0


def test_cookie_is_protected_and_stored_hashed(client):
    header = client.put("/api/bag/7i", json={"carry_m": 150}).headers["set-cookie"]
    assert "HttpOnly" in header and "SameSite=lax" in header and "Secure" not in header
    with sqlite3.connect(client.app.state.store.path) as db:
        assert db.execute("SELECT token_hash FROM bags").fetchone()[0] != client.cookies[BAG_COOKIE]
    https = TestClient(client.app, base_url="https://testserver", headers={"X-Caddie": "1"})
    assert "Secure" in https.put("/api/bag/7i", json={"carry_m": 150}).headers["set-cookie"]


def test_new_bags_are_rate_limited(client):
    codes = [second_browser(client).put("/api/bag/7i", json={"carry_m": 140}).status_code
             for _ in range(NEW_BAGS_PER_HOUR + 1)]
    assert codes == [200] * NEW_BAGS_PER_HOUR + [429]


# --- Vanhan kannan siirto -----------------------------------------------------------------------

def test_old_database_is_migrated_and_claimed_once(tmp_path):
    path = tmp_path / "caddie.db"
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE clubs (id TEXT PRIMARY KEY, label TEXT NOT NULL, carry_m INTEGER NOT NULL,
                            sort INTEGER NOT NULL, calibrated_after INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE shots (id INTEGER PRIMARY KEY AUTOINCREMENT, club_id TEXT NOT NULL REFERENCES clubs(id),
                            result TEXT NOT NULL, plays_like_m INTEGER,
                            created_at TEXT NOT NULL DEFAULT (datetime('now')));
        INSERT INTO clubs VALUES ('D', 'Driver', 240, 0, 0), ('7i', '7-rauta', 155, 1, 1);
        INSERT INTO shots (club_id, result) VALUES ('7i','long'), ('7i','short'), ('7i','good');
    """)
    db.close()
    app = create_app(db_path=str(path), llm=None)
    first, second = (TestClient(app, headers={"X-Caddie": "1"}) for _ in range(2))
    c = club(first, "7i")
    assert (c["carry_m"], c["shots"], c["short"], c["good"], c["long"]) == (155, 2, 1, 1, 0)
    first.put("/api/bag/D", json={"label": "GTS2"})
    assert club(first, "D")["carry_m"] == 240 and club(second, "D")["carry_m"] == 210
    assert (tmp_path / "caddie.v1.db").exists()
    Store(str(path))  # toinen käynnistys ei siirrä uudelleen
    assert club(first, "D")["label"] == "GTS2"
