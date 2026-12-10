"""Oppiva bägi: ehdotus vasta ≥ 5 lyönnin jälkeen, ei automaattista muutosta."""


def feedback(client, club, results):
    for r in results:
        assert client.post("/api/shots", json={"club_id": club, "result": r}).status_code == 201


def carry(client, club):
    return next(c for c in client.get("/api/bag").json() if c["id"] == club)["carry_m"]


def test_no_suggestion_under_five_shots(client):
    feedback(client, "7i", ["short"] * 4)
    assert client.get("/api/suggestions").json() == []


def test_suggestion_after_five_short_shots(client):
    feedback(client, "7i", ["short"] * 5)
    sugg = client.get("/api/suggestions").json()
    assert len(sugg) == 1
    s = sugg[0]
    assert s["club_id"] == "7i" and s["current_m"] == 135 and s["suggested_m"] == 130
    assert s["shots"] == 5 and s["short"] == 5
    # Ehdotus ei muuta bägiä automaattisesti.
    assert carry(client, "7i") == 135


def test_long_shots_suggest_longer(client):
    feedback(client, "PW", ["long", "long", "long", "good", "long", "long"])
    s = client.get("/api/suggestions").json()[0]
    assert s["suggested_m"] == 105 + 4  # 5 × (5 − 0) / 6 = 4,17 → 4


def test_mixed_results_no_suggestion(client):
    feedback(client, "7i", ["short", "long", "good", "good", "short", "long"])
    assert client.get("/api/suggestions").json() == []


def test_small_change_not_suggested(client):
    # 5 × (1 − 0) / 5 = 1 m < 3 m kynnys.
    feedback(client, "7i", ["long", "good", "good", "good", "good"])
    assert client.get("/api/suggestions").json() == []


def test_accept_updates_carry_and_resets_counter(client):
    feedback(client, "7i", ["short"] * 5)
    r = client.post("/api/suggestions/7i/accept")
    assert r.status_code == 200
    assert carry(client, "7i") == 130
    assert client.get("/api/suggestions").json() == []
    stats = next(c for c in client.get("/api/bag/stats").json() if c["id"] == "7i")
    assert stats["shots"] == 0


def test_dismiss_hides_until_new_data(client):
    feedback(client, "7i", ["short"] * 5)
    assert client.post("/api/suggestions/7i/dismiss").status_code == 200
    assert client.get("/api/suggestions").json() == []
    assert carry(client, "7i") == 135


def test_accept_without_suggestion_is_404(client):
    feedback(client, "7i", ["short"] * 3)
    assert client.post("/api/suggestions/7i/accept").status_code == 404
