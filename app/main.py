"""FastAPI-sovellus: API + staattinen frontend.

Käynnistys (vain omalta koneelta): uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
Lähiverkkoon (puhelin samassa wifissä) vain tarvittaessa: --host 0.0.0.0, ks. README.
Ympäristömuuttujat: CADDIE_RATE_LIMIT (LLM-reittien pyyntöä/min/IP, oletus 30),
CADDIE_DOCS=1 (avaa /api/docs).
"""

from __future__ import annotations

import html
import ipaddress
import json
import logging
import os
import re
import threading
import time
from collections import OrderedDict, deque
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import engine, explain, parsing
from .errors import translate
from .llm import get_llm
from .models import (
    AdviceResponse,
    CarryUpdate,
    Club,
    ClubStats,
    Explanation,
    ParseRequest,
    ParseResponse,
    ShotFeedback,
    ShotInput,
    Suggestion,
)
from .store import Store

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("caddie")
_UNSET = object()

# Kuva (vain aloitussivulla): Unsplash API -ohjeen mukaan hotlinkattuina (assets/photos.json, ks. scripts/fetch_photos.py).
# Jos tiedostoa ei ole, käytetään paikallisia kuvia ja käsin kirjattuja tekijätietoja.
_UTM = "?utm_source=caddie&utm_medium=referral"
FALLBACK_PHOTOS = {
    "hero": {"src": "/assets/img/hero-fairway-800.jpg", "src_large": "/assets/img/hero-fairway-1600.jpg",
             "fallback": "/assets/img/hero-fairway-800.jpg", "alt": "Tyhjä väylä illan valossa, mäntyjä molemmin puolin.",
             "photographer": "Bryce Wendler", "profile": "https://unsplash.com/@bgwendler" + _UTM},
}
for _p in FALLBACK_PHOTOS.values():
    _p["unsplash"] = "https://unsplash.com/" + _UTM


def render_index(photos_path: Path) -> str:
    photos = {k: dict(v) for k, v in FALLBACK_PHOTOS.items()}
    try:
        loaded = json.loads(photos_path.read_text(encoding="utf-8"))
        for slot in photos:
            photos[slot].update({k: str(v) for k, v in loaded.get(slot, {}).items()})
    except (OSError, ValueError):
        log.info("photos.json puuttuu tai on virheellinen, käytetään paikallisia kuvia")
    page = (ROOT / "static" / "index.html").read_text(encoding="utf-8")

    def token(m: re.Match) -> str:
        slot, field = m.group(1), m.group(2)
        return html.escape(photos[slot][field], quote=True)

    return re.sub(r"\{\{(hero)\.(\w+)\}\}", token, page)


class RateLimiter:
    """Liukuva ikkuna: enintään `limit` pyyntöä per `window_s` per asiakas. Muistissa, yksi prosessi.

    Muisti on rajattu: seurattavia asiakkaita on enintään `max_keys`. Kun raja täyttyy,
    vanhentuneet aikaleimat karsitaan kaikista jonoista ja tyhjät poistetaan; jos tilaa ei
    silti ole, vanhimpana nähty asiakas pudotetaan. IPv6-osoitteet ryhmitellään /64-verkoittain,
    koska yhdellä liittymällä on käytössään koko /64 eikä osoitetta vaihtamalla saa lisäkiintiötä.
    """

    def __init__(self, limit: int, window_s: float = 60.0, max_keys: int = 10_000):
        self.limit, self.window, self.max_keys = limit, window_s, max_keys
        self.hits: OrderedDict[str, deque] = OrderedDict()
        self.lock = threading.Lock()

    @staticmethod
    def key(host: str) -> str:
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            return host
        if ip.version == 6:
            if ip.ipv4_mapped:
                return str(ip.ipv4_mapped)
            return str(ipaddress.ip_network(f"{ip}/64", strict=False))
        return str(ip)

    def _prune(self, q: deque, now: float) -> None:
        while q and now - q[0] > self.window:
            q.popleft()

    def allow(self, host: str) -> bool:
        k, now = self.key(host), time.monotonic()
        with self.lock:
            q = self.hits.get(k)
            if q is None:
                if len(self.hits) >= self.max_keys:
                    for key in list(self.hits):
                        self._prune(self.hits[key], now)
                        if not self.hits[key]:
                            del self.hits[key]
                    while len(self.hits) >= self.max_keys:
                        self.hits.popitem(last=False)
                q = self.hits[k] = deque()
            self.hits.move_to_end(k)
            self._prune(q, now)
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True


LLM_ROUTES = {"/api/parse", "/api/explain"}


def create_app(db_path: str | None = None, llm=_UNSET, photos_path: str | None = None,
               rate_limit: int | None = None) -> FastAPI:
    if llm is _UNSET:
        load_dotenv(ROOT / ".env")
        logging.basicConfig(level=logging.INFO)
        llm = get_llm()
    store = Store(db_path or os.environ.get("CADDIE_DB", str(ROOT / "caddie.db")))
    docs = os.environ.get("CADDIE_DOCS") == "1"
    app = FastAPI(title="Caddie", docs_url="/api/docs" if docs else None,
                  openapi_url="/api/openapi.json" if docs else None, redoc_url=None)
    limiter = RateLimiter(rate_limit or int(os.environ.get("CADDIE_RATE_LIMIT", "30")))
    app.state.store = store
    app.state.llm = llm

    @app.middleware("http")
    async def _csrf_guard(request: Request, call_next):
        # Ei kirjautumista (MVP). Tilaa muuttavat API-pyynnöt vaativat oman otsakkeen, jota
        # toinen sivusto ei voi lähettää ilman CORS-esitarkistusta (CORSia ei sallita).
        if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS"):
            if request.headers.get("x-caddie") != "1":
                return JSONResponse(status_code=403, content={"error": "Pyyntö estettiin.", "fields": []})
        # Tekoälyä kutsuvat reitit maksavat: pyyntöraja per IP.
        if request.url.path in LLM_ROUTES and not limiter.allow(request.client.host if request.client else "?"):
            return JSONResponse(status_code=429, headers={"Retry-After": "60"},
                                content={"error": "Liikaa pyyntöjä. Odota hetki ja yritä uudelleen.", "fields": []})
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        fields = translate(list(exc.errors()))
        first = fields[0]["message"] if fields else "Tarkista syöte."
        return JSONResponse(status_code=422, content={"error": first, "fields": fields})

    @app.exception_handler(engine.NoClubError)
    async def _no_club(_: Request, exc: engine.NoClubError):
        return JSONResponse(status_code=422, content={"error": str(exc), "fields": []})

    @app.exception_handler(HTTPException)
    async def _http(_: Request, exc: HTTPException):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.detail, "fields": []})

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, __: Exception):
        log.exception("Odottamaton virhe")
        return JSONResponse(status_code=500, content={"error": "Jokin meni vikaan. Yritä uudelleen.", "fields": []})

    @app.get("/api/health")
    def health():
        return {"ok": True, "llm": llm is not None}

    @app.post("/api/advice", response_model=AdviceResponse)
    def advice(shot: ShotInput):
        # Deterministinen ja nopea: ei koskaan odota LLM:ää. Sääntöteksti tulee heti mukana.
        a = engine.advise(shot, store.bag())
        rules = Explanation(text=explain.rules_text(shot, a), source="rules")
        return AdviceResponse(input=shot, advice=a, explanation=rules)

    @app.post("/api/explain", response_model=Explanation)
    def explain_shot(shot: ShotInput):
        # Hidas polku (LLM, enintään aikakatkaisun verran). Neuvo lasketaan uudelleen samoilla
        # syötteillä, joten selitys koskee täsmälleen samaa tulosta kuin /api/advice.
        a = engine.advise(shot, store.bag())
        return explain.explain(shot, a, llm)

    @app.post("/api/parse", response_model=ParseResponse)
    def parse(req: ParseRequest):
        try:
            return parsing.parse_text(req.text, llm)
        except parsing.ParseError as exc:
            return JSONResponse(status_code=422, content={"error": str(exc), "fields": [{"field": "text", "message": str(exc)}]})

    @app.get("/api/bag", response_model=list[Club])
    def bag():
        return store.bag()

    @app.get("/api/bag/stats", response_model=list[ClubStats])
    def bag_stats():
        return store.stats()

    def _require_club(club_id: str):
        if not store.has_club(club_id):
            raise HTTPException(404, "Mailaa ei löydy bägistä.")

    @app.put("/api/bag/{club_id}", response_model=Club)
    def update_club(club_id: str, body: CarryUpdate):
        _require_club(club_id)
        store.set_carry(club_id, body.carry_m)
        return next(c for c in store.bag() if c.id == club_id)

    @app.post("/api/shots", status_code=201)
    def add_shot(body: ShotFeedback):
        _require_club(body.club_id)
        store.add_shot(body.club_id, body.result, body.plays_like_m)
        sugg = next((s for s in store.suggestions() if s.club_id == body.club_id), None)
        return {"ok": True, "suggestion": sugg.model_dump() if sugg else None}

    @app.get("/api/suggestions", response_model=list[Suggestion])
    def suggestions():
        return store.suggestions()

    @app.post("/api/suggestions/{club_id}/accept", response_model=Suggestion)
    def accept(club_id: str):
        _require_club(club_id)
        sugg = store.accept(club_id)
        if sugg is None:
            raise HTTPException(404, "Tälle mailalle ei ole ehdotusta.")
        return sugg

    @app.post("/api/suggestions/{club_id}/dismiss")
    def dismiss(club_id: str):
        _require_club(club_id)
        store.dismiss(club_id)
        return {"ok": True}

    # --- Frontend ------------------------------------------------------------------------
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
    app.mount("/assets", StaticFiles(directory=ROOT / "assets"), name="assets")

    @app.get("/manifest.webmanifest", include_in_schema=False)
    def manifest():
        return FileResponse(ROOT / "static" / "manifest.webmanifest", media_type="application/manifest+json")

    photos_file = Path(photos_path) if photos_path else ROOT / "assets" / "photos.json"

    @app.get("/", include_in_schema=False)
    def index():
        return HTMLResponse(render_index(photos_file))

    return app

