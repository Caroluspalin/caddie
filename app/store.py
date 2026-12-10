"""SQLite-tallennus: bägi, lyöntipalaute ja oppivan bägin ehdotukset.

OPPIVA BÄGI (nyrkkisääntö):
  - Ehdotus vasta, kun mailalla on vähintään 5 lyöntiä viimeisimmän kalibroinnin jälkeen.
  - Laskentaan käytetään mailan viimeisimpiä 20 lyöntiä.
  - "lyhyt" tai "pitkä" tulkitaan noin 5 m virheeksi:
        uusi = nykyinen + 5 × (pitkät − lyhyet) / n
  - Ehdotus näytetään vain, jos muutos on vähintään 3 m. Bägiä ei muuteta automaattisesti.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager

from .engine import DEFAULT_BAG, round_m
from .models import Club, ClubStats, Suggestion

MIN_SHOTS = 5
WINDOW = 20
MISS_M = 5
MIN_CHANGE_M = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS clubs (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    carry_m INTEGER NOT NULL,
    sort INTEGER NOT NULL,
    calibrated_after INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS shots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    club_id TEXT NOT NULL REFERENCES clubs(id),
    result TEXT NOT NULL CHECK (result IN ('short', 'good', 'long')),
    plays_like_m INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


class Store:
    def __init__(self, path: str):
        self.path = path
        with self._conn() as db:
            db.executescript(SCHEMA)
            if db.execute("SELECT COUNT(*) FROM clubs").fetchone()[0] == 0:
                db.executemany(
                    "INSERT INTO clubs (id, label, carry_m, sort) VALUES (?, ?, ?, ?)",
                    [(cid, label, carry, i) for i, (cid, label, carry) in enumerate(DEFAULT_BAG)],
                )

    @contextmanager
    def _conn(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    # --- Bägi -------------------------------------------------------------------------

    def bag(self) -> list[Club]:
        with self._conn() as db:
            rows = db.execute("SELECT id, label, carry_m FROM clubs ORDER BY sort").fetchall()
        return [Club(**dict(r)) for r in rows]

    def has_club(self, club_id: str) -> bool:
        with self._conn() as db:
            return db.execute("SELECT 1 FROM clubs WHERE id = ?", (club_id,)).fetchone() is not None

    def set_carry(self, club_id: str, carry_m: int) -> None:
        with self._conn() as db:
            db.execute("UPDATE clubs SET carry_m = ? WHERE id = ?", (carry_m, club_id))

    # --- Lyönnit ja oppiminen ----------------------------------------------------------

    def add_shot(self, club_id: str, result: str, plays_like_m: int | None) -> None:
        with self._conn() as db:
            db.execute(
                "INSERT INTO shots (club_id, result, plays_like_m) VALUES (?, ?, ?)",
                (club_id, result, plays_like_m),
            )

    def _recent(self, db, club_id: str, after: int) -> list[str]:
        rows = db.execute(
            "SELECT result FROM shots WHERE club_id = ? AND id > ? ORDER BY id DESC LIMIT ?",
            (club_id, after, WINDOW),
        ).fetchall()
        return [r["result"] for r in rows]

    def stats(self) -> list[ClubStats]:
        out = []
        with self._conn() as db:
            for c in db.execute("SELECT * FROM clubs ORDER BY sort").fetchall():
                res = self._recent(db, c["id"], c["calibrated_after"])
                out.append(ClubStats(
                    id=c["id"], label=c["label"], carry_m=c["carry_m"], shots=len(res),
                    short=res.count("short"), good=res.count("good"), long=res.count("long"),
                ))
        return out

    def suggestions(self) -> list[Suggestion]:
        out = []
        for s in self.stats():
            sugg = suggest(s)
            if sugg:
                out.append(sugg)
        return out

    def _reset_counter(self, db, club_id: str) -> None:
        last = db.execute("SELECT COALESCE(MAX(id), 0) FROM shots").fetchone()[0]
        db.execute("UPDATE clubs SET calibrated_after = ? WHERE id = ?", (last, club_id))

    def accept(self, club_id: str) -> Suggestion | None:
        sugg = next((s for s in self.suggestions() if s.club_id == club_id), None)
        if sugg is None:
            return None
        with self._conn() as db:
            db.execute("UPDATE clubs SET carry_m = ? WHERE id = ?", (sugg.suggested_m, club_id))
            self._reset_counter(db, club_id)
        return sugg

    def dismiss(self, club_id: str) -> None:
        with self._conn() as db:
            self._reset_counter(db, club_id)


def suggest(s: ClubStats) -> Suggestion | None:
    """Puhdas funktio: ehdotus tai None. Ei koskaan ehdotusta alle 5 lyönnillä."""
    if s.shots < MIN_SHOTS:
        return None
    delta = round_m(MISS_M * (s.long - s.short) / s.shots)
    if abs(delta) < MIN_CHANGE_M:
        return None
    direction = "jäi lyhyeksi" if delta < 0 else "meni pitkäksi"
    misses = s.short if delta < 0 else s.long
    return Suggestion(
        club_id=s.id, label=s.label, current_m=s.carry_m, suggested_m=s.carry_m + delta,
        shots=s.shots, short=s.short, good=s.good, long=s.long,
        reason=f"{misses}/{s.shots} lyönnistä {direction}.",
    )
