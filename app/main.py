"""FastAPI-sovellus: API + staattinen frontend.

Käynnistys (vain omalta koneelta): uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
Lähiverkkoon (puhelin samassa wifissä) vain tarvittaessa: --host 0.0.0.0, ks. README.
Ympäristömuuttujat: CADDIE_RATE_LIMIT (LLM-reittien pyyntöä/min/IP, oletus 30),
CADDIE_DOCS=1 (avaa /api/docs).
"""

from __future__ import annotations

import ipaddress
import logging
import os
import threading
import time
from collections import OrderedDict, deque
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import engine, explain, parsing
from .errors import translate
from .llm import get_llm
from .models import (
    AdviceResponse,
    CarriesAdd,
    Club,
    ClubCreate,
    ClubStats,
    ClubUpdate,
    Explanation,
    ParseRequest,
    ParseResponse,
    ShotFeedback,
    ShotInput,
    Suggestion,
)
from .store import MAX_CLUBS, Store

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("caddie")
_UNSET = object()

BAG_COOKIE = "caddie_bag"
BAG_COOKIE_MAX_AGE = 400 * 24 * 3600  # selainten yläraja
NEW_BAGS_PER_HOUR = 20  # per IP, ettei kantaa voi täyttää tyhjillä bägeillä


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


def create_app(db_path: str | None = None, llm=_UNSET, rate_limit: int | None = None) -> FastAPI:
    if llm is _UNSET:
        load_dotenv(ROOT / ".env")
        logging.basicConfig(level=logging.INFO)
        llm = get_llm()
    store = Store(db_path or os.environ.get("CADDIE_DB", str(ROOT / "caddie.db")))
    docs = os.environ.get("CADDIE_DOCS") == "1"
    app = FastAPI(title="Caddie", docs_url="/api/docs" if docs else None,
                  openapi_url="/api/openapi.json" if docs else None, redoc_url=None)
    limiter = RateLimiter(rate_limit or int(os.environ.get("CADDIE_RATE_LIMIT", "30")))
    new_bags = RateLimiter(NEW_BAGS_PER_HOUR, window_s=3600)
    app.state.store = store
    app.state.llm = llm

    def _host(request: Request) -> str:
        return request.client.host if request.client else "?"

    @app.middleware("http")
    async def _csrf_guard(request: Request, call_next):
        # Ei kirjautumista (MVP). Tilaa muuttavat API-pyynnöt vaativat oman otsakkeen, jota
        # toinen sivusto ei voi lähettää ilman CORS-esitarkistusta (CORSia ei sallita).
        if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS"):
            if request.headers.get("x-caddie") != "1":
                return JSONResponse(status_code=403, content={"error": "Pyyntö estettiin.", "fields": []})
        # Tekoälyä kutsuvat reitit maksavat: pyyntöraja per IP.
        if request.url.path in LLM_ROUTES and not limiter.allow(_host(request)):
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
    def advice(shot: ShotInput, request: Request):
        # Deterministinen ja nopea: ei koskaan odota LLM:ää. Sääntöteksti tulee heti mukana.
        a = engine.advise(shot, store.bag(_bag(request)))
        rules = Explanation(text=explain.rules_text(shot, a), source="rules")
        return AdviceResponse(input=shot, advice=a, explanation=rules)

    @app.post("/api/explain", response_model=Explanation)
    def explain_shot(shot: ShotInput, request: Request):
        # Hidas polku (LLM, enintään aikakatkaisun verran). Neuvo lasketaan uudelleen samoilla
        # syötteillä, joten selitys koskee täsmälleen samaa tulosta kuin /api/advice.
        a = engine.advise(shot, store.bag(_bag(request)))
        return explain.explain(shot, a, llm)

    @app.post("/api/parse", response_model=ParseResponse)
    def parse(req: ParseRequest):
        try:
            return parsing.parse_text(req.text, llm)
        except parsing.ParseError as exc:
            return JSONResponse(status_code=422, content={"error": str(exc), "fields": [{"field": "text", "message": str(exc)}]})

    # --- Bägi: jokaisella selaimella omansa (ks. store.py) --------------------------------

    def _bag(request: Request) -> int | None:
        return store.find_bag(request.cookies.get(BAG_COOKIE))

    def _own_bag(request: Request, response: Response) -> int:
        """Bägi, jota saa muuttaa. Kutsutaan vasta, kun pyyntö on muuten hyväksytty:
        virhevastauksessa eväste ei menisi perille ja bägi jäisi orvoksi."""
        token = request.cookies.get(BAG_COOKIE)
        if store.owns_bag(token):
            return store.find_bag(token)
        if not new_bags.allow(_host(request)):
            raise HTTPException(429, "Liikaa uusia bägejä. Yritä myöhemmin uudelleen.")
        bag_id, token = store.create_bag()
        response.set_cookie(BAG_COOKIE, token, max_age=BAG_COOKIE_MAX_AGE, httponly=True,
                            samesite="lax", secure=request.url.scheme == "https")
        return bag_id

    def _require_club(request: Request, club_id: str) -> None:
        if store.club(_bag(request), club_id) is None:
            raise HTTPException(404, "Mailaa ei löydy bägistä.")

    @app.get("/api/bag", response_model=list[Club])
    def bag(request: Request):
        return store.bag(_bag(request))

    @app.get("/api/bag/stats", response_model=list[ClubStats])
    def bag_stats(request: Request):
        return store.stats(_bag(request))

    @app.post("/api/bag", response_model=Club, status_code=201)
    def add_club(body: ClubCreate, request: Request, response: Response):
        if len(store.bag(_bag(request))) >= MAX_CLUBS:
            raise HTTPException(409, f"Bägiin mahtuu enintään {MAX_CLUBS} mailaa.")
        bag_id = _own_bag(request, response)
        return store.club(bag_id, store.add_club(bag_id, body.label, body.kind, body.carry_m))

    @app.put("/api/bag/{club_id}", response_model=Club)
    def update_club(club_id: str, body: ClubUpdate, request: Request, response: Response):
        _require_club(request, club_id)
        bag_id = _own_bag(request, response)
        store.update_club(bag_id, club_id, label=body.label, kind=body.kind, carry_m=body.carry_m)
        return store.club(bag_id, club_id)

    @app.delete("/api/bag/{club_id}")
    def delete_club(club_id: str, request: Request, response: Response):
        _require_club(request, club_id)
        if len(store.bag(_bag(request))) == 1:
            raise HTTPException(409, "Bägissä täytyy olla vähintään yksi maila.")
        store.delete_club(_own_bag(request, response), club_id)
        return {"ok": True}

    def _suggestion_for(bag_id: int, club_id: str) -> dict:
        sugg = next((s for s in store.suggestions(bag_id) if s.club_id == club_id), None)
        return {"ok": True, "suggestion": sugg.model_dump() if sugg else None}

    @app.post("/api/bag/{club_id}/carries", status_code=201)
    def add_carries(club_id: str, body: CarriesAdd, request: Request, response: Response):
        _require_club(request, club_id)
        bag_id = _own_bag(request, response)
        store.add_carries(bag_id, club_id, body.carries)
        return _suggestion_for(bag_id, club_id)

    @app.post("/api/shots", status_code=201)
    def add_shot(body: ShotFeedback, request: Request, response: Response):
        _require_club(request, body.club_id)
        bag_id = _own_bag(request, response)
        store.add_shot(bag_id, body.club_id, body.result, body.plays_like_m)
        return _suggestion_for(bag_id, body.club_id)

    @app.get("/api/suggestions", response_model=list[Suggestion])
    def suggestions(request: Request):
        return store.suggestions(_bag(request))

    @app.post("/api/suggestions/{club_id}/accept", response_model=Suggestion)
    def accept(club_id: str, request: Request, response: Response):
        _require_club(request, club_id)
        if not any(s.club_id == club_id for s in store.suggestions(_bag(request))):
            raise HTTPException(404, "Tälle mailalle ei ole ehdotusta.")
        return store.accept(_own_bag(request, response), club_id)

    @app.post("/api/suggestions/{club_id}/dismiss")
    def dismiss(club_id: str, request: Request, response: Response):
        _require_club(request, club_id)
        store.dismiss(_own_bag(request, response), club_id)
        return {"ok": True}

    # --- Frontend ------------------------------------------------------------------------
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
    app.mount("/assets", StaticFiles(directory=ROOT / "assets"), name="assets")

    @app.get("/manifest.webmanifest", include_in_schema=False)
    def manifest():
        return FileResponse(ROOT / "static" / "manifest.webmanifest", media_type="application/manifest+json")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(ROOT / "static" / "index.html", media_type="text/html")

    return app

