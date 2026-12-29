"""SQLite-tallennus: bägit, lyöntipalaute, mitatut kannot ja oppivan bägin ehdotukset.

OMA BÄGI SELAIMELLE:
  - Ei kirjautumista. Selain saa satunnaisen tunnisteen evästeessä, ja kantaan tallennetaan
    vain sen tiiviste.
  - Bägi luodaan vasta ensimmäisestä muutoksesta. Siihen asti näytetään oletusbägi (bag_id None),
    joten pelkkä sivulla käynti ei täytä kantaa.
  - Vanhan version yhteinen bägi säilyy: sen saa ensimmäinen selain, joka muuttaa bägiä.

OPPIVA BÄGI (nyrkkisäännöt):
  1. Mitatut kannot (esim. TrackMan) menevät edelle. Kun uusia mittauksia on vähintään 5,
     ehdotus on viimeisimpien 20 mittauksen mediaani: yksi huti ei vedä sitä alas.
  2. Muuten käytetään palautetta lyhyt / hyvä / pitkä, kun lyöntejä on vähintään 5 (enintään 20):
        uusi = nykyinen + 5 × (pitkät − lyhyet) / n
  3. Ehdotus näytetään vain, jos muutos on vähintään 3 m. Bägiä ei muuteta automaattisesti.

HAJONTA: viimeisimpien 20 mitatun kannon keskihajonta, kun mittauksia on vähintään 5.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import statistics
from contextlib import contextmanager
from pathlib import Path

from .engine import DEFAULT_BAG, default_bag, round_m
from .models import LIMITS, Club, ClubStats, Suggestion

MIN_SHOTS = 5
WINDOW = 20
MISS_M = 5
MIN_CHANGE_M = 3
MAX_CLUBS = 20

TABLES = (
    """CREATE TABLE IF NOT EXISTS bags (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        token_hash TEXT UNIQUE,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    )""",
    """CREATE TABLE IF NOT EXISTS clubs (
        bag_id INTEGER NOT NULL REFERENCES bags(id),
        id TEXT NOT NULL,
        label TEXT NOT NULL,
        kind TEXT NOT NULL,
        carry_m INTEGER NOT NULL,
        shots_after INTEGER NOT NULL DEFAULT 0,
        carries_after INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (bag_id, id)
    )""",
    """CREATE TABLE IF NOT EXISTS shots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bag_id INTEGER NOT NULL REFERENCES bags(id),
        club_id TEXT NOT NULL,
        result TEXT NOT NULL CHECK (result IN ('short', 'good', 'long')),
        plays_like_m INTEGER,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    )""",
    """CREATE TABLE IF NOT EXISTS carries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bag_id INTEGER NOT NULL REFERENCES bags(id),
        club_id TEXT NOT NULL,
        carry_m INTEGER NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    )""",
    "CREATE INDEX IF NOT EXISTS shots_club ON shots (bag_id, club_id, id)",
    "CREATE INDEX IF NOT EXISTS carries_club ON carries (bag_id, club_id, id)",
)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Store:
    def __init__(self, path: str):
        self.path = path
        with self._conn() as db:
            columns = {r["name"] for r in db.execute("PRAGMA table_info(clubs)")}
            old_version = bool(columns) and "bag_id" not in columns
            if old_version:
                self._backup(db)
            db.execute("BEGIN IMMEDIATE")
            if old_version:
                db.execute("ALTER TABLE clubs RENAME TO clubs_v1")
                db.execute("ALTER TABLE shots RENAME TO shots_v1")
            for sql in TABLES:
                db.execute(sql)
            if old_version:
                self._migrate_v1(db)

    @contextmanager
    def _conn(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    # --- Vanhan kannan siirto -----------------------------------------------------------

    def _backup(self, db) -> None:
        """Kopio ennen siirtoa: caddie.db → caddie.v1.db (ei ylikirjoiteta)."""
        target = Path(self.path).with_suffix(".v1.db")
        if not target.exists():
            copy = sqlite3.connect(target)
            try:
                db.backup(copy)
            finally:
                copy.close()

    @staticmethod
    def _migrate_v1(db) -> None:
        bag_id = db.execute("INSERT INTO bags (token_hash) VALUES (NULL)").lastrowid
        kinds = {cid: kind for cid, _, kind, _ in DEFAULT_BAG}
        for c in db.execute("SELECT * FROM clubs_v1").fetchall():
            db.execute(
                "INSERT INTO clubs (bag_id, id, label, kind, carry_m, shots_after) VALUES (?, ?, ?, ?, ?, ?)",
                (bag_id, c["id"], c["label"], kinds.get(c["id"], "iron"), c["carry_m"], c["calibrated_after"]),
            )
        db.execute(
            "INSERT INTO shots (id, bag_id, club_id, result, plays_like_m, created_at) "
            "SELECT id, ?, club_id, result, plays_like_m, created_at FROM shots_v1", (bag_id,))
        db.execute("DROP TABLE shots_v1")
        db.execute("DROP TABLE clubs_v1")

    # --- Kenen bägi ---------------------------------------------------------------------

    def find_bag(self, token: str | None) -> int | None:
        """Tunnisteen bägi, muuten vanhan version lunastamaton bägi, muuten None = oletusbägi."""
        with self._conn() as db:
            if token:
                row = db.execute("SELECT id FROM bags WHERE token_hash = ?", (_hash(token),)).fetchone()
                if row:
                    return row["id"]
            row = db.execute("SELECT id FROM bags WHERE token_hash IS NULL").fetchone()
            return row["id"] if row else None

    def owns_bag(self, token: str | None) -> bool:
        if not token:
            return False
        with self._conn() as db:
            return db.execute("SELECT 1 FROM bags WHERE token_hash = ?", (_hash(token),)).fetchone() is not None

    def create_bag(self) -> tuple[int, str]:
        """Uusi bägi oletusmailoilla (tai vanhan version bägi). Palauttaa (bag_id, tunniste)."""
        token = secrets.token_urlsafe(32)
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT id FROM bags WHERE token_hash IS NULL").fetchone()
            if row:
                db.execute("UPDATE bags SET token_hash = ? WHERE id = ?", (_hash(token), row["id"]))
                return row["id"], token
            bag_id = db.execute("INSERT INTO bags (token_hash) VALUES (?)", (_hash(token),)).lastrowid
            db.executemany(
                "INSERT INTO clubs (bag_id, id, label, kind, carry_m) VALUES (?, ?, ?, ?, ?)",
                [(bag_id, cid, label, kind, carry) for cid, label, kind, carry in DEFAULT_BAG],
            )
        return bag_id, token

    # --- Bägi ---------------------------------------------------------------------------

    def stats(self, bag_id: int | None) -> list[ClubStats]:
        """Mailat pisimmästä lyhimpään, mukana palaute ja mittaukset."""
        if bag_id is None:
            return [ClubStats(**c.model_dump()) for c in default_bag()]
        out = []
        with self._conn() as db:
            rows = db.execute("SELECT * FROM clubs WHERE bag_id = ? ORDER BY carry_m DESC, rowid", (bag_id,)).fetchall()
            for c in rows:
                res = [r["result"] for r in db.execute(
                    "SELECT result FROM shots WHERE bag_id = ? AND club_id = ? AND id > ? ORDER BY id DESC LIMIT ?",
                    (bag_id, c["id"], c["shots_after"], WINDOW))]
                measured = [(r["id"], r["carry_m"]) for r in db.execute(
                    "SELECT id, carry_m FROM carries WHERE bag_id = ? AND club_id = ? ORDER BY id DESC LIMIT ?",
                    (bag_id, c["id"], WINDOW))]
                values = [m for _, m in measured]
                enough = len(values) >= MIN_SHOTS
                out.append(ClubStats(
                    id=c["id"], label=c["label"], kind=c["kind"], carry_m=c["carry_m"],
                    spread_m=max(1, round_m(statistics.stdev(values))) if enough else None,
                    shots=len(res), short=res.count("short"), good=res.count("good"), long=res.count("long"),
                    measured=len(values),
                    measured_new=sum(1 for i, _ in measured if i > c["carries_after"]),
                    measured_m=round_m(statistics.median(values)) if values else None,
                ))
        return out

    def bag(self, bag_id: int | None) -> list[Club]:
        return [Club(**c.model_dump(include=set(Club.model_fields))) for c in self.stats(bag_id)]

    def club(self, bag_id: int | None, club_id: str) -> Club | None:
        return next((c for c in self.bag(bag_id) if c.id == club_id), None)

    def add_club(self, bag_id: int, label: str, kind: str, carry_m: int) -> str:
        club_id = "c" + secrets.token_hex(5)
        with self._conn() as db:
            db.execute("INSERT INTO clubs (bag_id, id, label, kind, carry_m) VALUES (?, ?, ?, ?, ?)",
                       (bag_id, club_id, label, kind, carry_m))
        return club_id

    def update_club(self, bag_id: int, club_id: str, *, label=None, kind=None, carry_m=None) -> None:
        with self._conn() as db:
            old = db.execute("SELECT carry_m FROM clubs WHERE bag_id = ? AND id = ?", (bag_id, club_id)).fetchone()
            db.execute(
                "UPDATE clubs SET label = COALESCE(?, label), kind = COALESCE(?, kind), "
                "carry_m = COALESCE(?, carry_m) WHERE bag_id = ? AND id = ?",
                (label, kind, carry_m, bag_id, club_id))
            if carry_m is not None and carry_m != old["carry_m"]:
                # Vanha palaute koski vanhaa matkaa, joten ehdotuksen laskuri alkaa alusta.
                self._reset_counters(db, bag_id, club_id)

    def delete_club(self, bag_id: int, club_id: str) -> None:
        with self._conn() as db:
            for table, column in (("shots", "club_id"), ("carries", "club_id"), ("clubs", "id")):
                db.execute(f"DELETE FROM {table} WHERE bag_id = ? AND {column} = ?", (bag_id, club_id))

    # --- Lyönnit ja oppiminen -------------------------------------------------------------

    def add_shot(self, bag_id: int, club_id: str, result: str, plays_like_m: int | None) -> None:
        with self._conn() as db:
            db.execute("INSERT INTO shots (bag_id, club_id, result, plays_like_m) VALUES (?, ?, ?, ?)",
                       (bag_id, club_id, result, plays_like_m))

    def add_carries(self, bag_id: int, club_id: str, carries: list[int]) -> None:
        with self._conn() as db:
            db.executemany("INSERT INTO carries (bag_id, club_id, carry_m) VALUES (?, ?, ?)",
                           [(bag_id, club_id, c) for c in carries])

    def suggestions(self, bag_id: int | None) -> list[Suggestion]:
        return [s for s in map(suggest, self.stats(bag_id)) if s]

    @staticmethod
    def _reset_counters(db, bag_id: int, club_id: str) -> None:
        db.execute(
            "UPDATE clubs SET shots_after = (SELECT COALESCE(MAX(id), 0) FROM shots), "
            "carries_after = (SELECT COALESCE(MAX(id), 0) FROM carries) WHERE bag_id = ? AND id = ?",
            (bag_id, club_id))

    def accept(self, bag_id: int, club_id: str) -> Suggestion | None:
        sugg = next((s for s in self.suggestions(bag_id) if s.club_id == club_id), None)
        if sugg:
            self.update_club(bag_id, club_id, carry_m=sugg.suggested_m)
        return sugg

    def dismiss(self, bag_id: int, club_id: str) -> None:
        with self._conn() as db:
            self._reset_counters(db, bag_id, club_id)


def suggest(s: ClubStats) -> Suggestion | None:
    """Puhdas funktio: ehdotus tai None. Ei koskaan ehdotusta alle 5 lyönnillä."""
    if s.measured_new >= MIN_SHOTS and s.measured_m is not None:
        new = s.measured_m
        reason = f"{s.measured} mitatun lyönnin mediaani."
    elif s.shots >= MIN_SHOTS:
        delta = round_m(MISS_M * (s.long - s.short) / s.shots)
        new = s.carry_m + delta
        misses, direction = (s.short, "jäi lyhyeksi") if delta < 0 else (s.long, "meni pitkäksi")
        reason = f"{misses}/{s.shots} lyönnistä {direction}."
    else:
        return None
    lo, hi = LIMITS["carry_m"]
    new = min(max(new, lo), hi)
    if abs(new - s.carry_m) < MIN_CHANGE_M:
        return None
    return Suggestion(club_id=s.id, label=s.label, current_m=s.carry_m, suggested_m=new,
                      shots=s.shots, short=s.short, good=s.good, long=s.long, reason=reason)
