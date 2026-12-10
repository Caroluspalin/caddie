"""FastAPI-sovellus: API + staattinen frontend.

Käynnistys: uv run uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import engine, explain, parsing
from .errors import translate
from .llm import get_llm
from .models import (
    AdviceResponse,
    CarryUpdate,
    Club,
    ClubStats,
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


def create_app(db_path: str | None = None, llm=_UNSET) -> FastAPI:
    if llm is _UNSET:
        load_dotenv(ROOT / ".env")
        logging.basicConfig(level=logging.INFO)
        llm = get_llm()
    store = Store(db_path or os.environ.get("CADDIE_DB", str(ROOT / "caddie.db")))
    app = FastAPI(title="Caddie", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.state.store = store
    app.state.llm = llm

    @app.middleware("http")
    async def _csrf_guard(request: Request, call_next):
        # Ei kirjautumista (MVP). Tilaa muuttavat API-pyynnöt vaativat oman otsakkeen, jota
        # toinen sivusto ei voi lähettää ilman CORS-esitarkistusta (CORSia ei sallita).
        if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS"):
            if request.headers.get("x-caddie") != "1":
                return JSONResponse(status_code=403, content={"error": "Pyyntö estettiin.", "fields": []})
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        fields = translate(list(exc.errors()))
        first = fields[0]["message"] if fields else "Tarkista syöte."
        return JSONResponse(status_code=422, content={"error": first, "fields": fields})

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
        a = engine.advise(shot, store.bag())
        return AdviceResponse(input=shot, advice=a, explanation=explain.explain(shot, a, llm))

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

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(ROOT / "static" / "index.html")

    return app

