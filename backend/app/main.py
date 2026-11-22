"""HydroPlon – FastAPI application (REST API + static web client)."""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import math
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Literal

import numpy as np
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import http, pipeline, reports
from .analysis.crops import crop_list
from .config import settings
from .sources import geocode, imgw, landuse, uldk


def jsonable(o):
    if isinstance(o, dict):
        return {str(k): jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [jsonable(v) for v in o]
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return jsonable(o.tolist())
    if isinstance(o, (dt.date, dt.datetime)):
        return o.isoformat()
    return o


def jresp(o, status=200):
    return Response(json.dumps(jsonable(o), ensure_ascii=False), status_code=status, media_type="application/json")


@asynccontextmanager
async def lifespan(app: FastAPI):
    imgw.archive()  # load station archive into memory at start-up
    yield
    await http.close()


app = FastAPI(title="HydroPlon API", version="1.0.0", lifespan=lifespan,
              description="Asystent gospodarowania wodą na działce rolnej (Hackathon KOWR 2026)")
if settings.allowed_origins:
    app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_methods=["GET", "POST", "DELETE"],
                       allow_headers=["Content-Type", "X-Client-Key"])

CSP = ("default-src 'self'; img-src 'self' data: blob: https://*.tile.openstreetmap.org https://server.arcgisonline.com https://mapy.geoportal.gov.pl "
       "https://*.gugik.gov.pl https://sgeo.iung.pl; "
       "script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "connect-src 'self'; font-src 'self' https://fonts.gstatic.com; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
DOCS_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
            "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.redoc.ly; font-src 'self' https://fonts.gstatic.com; "
            "worker-src blob:; frame-ancestors 'none'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=()"
    # Swagger UI / ReDoc (FastAPI) load their assets from jsDelivr – allowed only on these two pages
    resp.headers["Content-Security-Policy"] = DOCS_CSP if request.url.path in ("/docs", "/redoc") else CSP
    if not request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache"  # always revalidate (ETag) -> fresh UI after deployments
    return resp


_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(request: Request, cost: int = 1):
    ip = request.client.host if request.client else "?"
    now = time.time()
    q = _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= settings.rate_limit_per_min:
        raise HTTPException(429, "Zbyt wiele zapytań – spróbuj ponownie za minutę.")
    for _ in range(cost):
        q.append(now)


class AnalyzeRequest(BaseModel):
    parcel_id: str | None = Field(None, max_length=120)
    lat: float | None = Field(None, ge=48.9, le=55.0)
    lon: float | None = Field(None, ge=13.9, le=24.3)
    crop: str = Field(..., max_length=40)
    date: dt.date | None = None
    planting_date: dt.date | None = None
    # soil compaction declared by the farmer (wheel ruts, headlands, plough pan) -> Saxton-Rawls DF 1.0/1.1/1.2
    compaction: Literal["none", "moderate", "strong"] = "none"
    save: bool = True

    @field_validator("parcel_id")
    @classmethod
    def clean_id(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not v:
            return None
        if any(ch in v for ch in "<>\"'`;{}\\"):
            raise ValueError("niedozwolone znaki w identyfikatorze")
        return v


KEY_RE = re.compile(r"^[a-f0-9]{32}$")


def client_key(request: Request, required: bool = True) -> str | None:
    """Anonymous device key (random 128-bit token kept in the browser's localStorage)."""
    k = request.headers.get("X-Client-Key", "")
    if KEY_RE.match(k):
        return k
    if required:
        raise HTTPException(400, "Brak klucza urządzenia – odśwież stronę.")
    return None


class Observation(BaseModel):
    date: dt.date
    type: str = Field(..., pattern="^(soil_moisture_pct|irrigation|rainfall_mm|soil_feel)$")
    value: float = Field(..., ge=0, le=500)
    @field_validator("value")
    @classmethod
    def check_moisture(cls, value, info):
        if info.data.get("type") == "soil_moisture_pct" and value > 100:
            raise ValueError("Wilgotność objętościowa musi mieścić się w zakresie 0–100%.")
        return value

    unit: str | None = Field(None, max_length=10)


class ObservationBatch(BaseModel):
    observations: list[Observation] = Field(..., max_length=2000)


@app.get("/api/health")
async def health():
    a = imgw.archive()
    return {"status": "ok", "imgw_archive": a.available, "imgw_last_day": a.meta.get("last_precip_day"),
            "time": dt.datetime.now().isoformat(timespec="seconds")}


@app.get("/api/crops")
async def crops():
    return crop_list()


@app.get("/api/parcel/search")
async def parcel_search(request: Request, q: str = Query(..., min_length=3, max_length=120)):
    rate_limit(request)
    try:
        return jresp(await uldk.search(q))
    except uldk.ParcelNotFound as e:
        raise HTTPException(404, f"Nie znaleziono działki: {e}") from e
    except Exception as e:  # noqa: BLE001
        if isinstance(e, uldk.ServiceBlocked):
            raise HTTPException(503, "Serwer działek GUGiK (ULDK) czasowo blokuje zapytania z tego komputera. Spróbuj za kilka "
                                     "minut albo wybierz działkę zapamiętaną wcześniej na mapie.") from e
        raise HTTPException(502, f"Usługa ULDK GUGiK niedostępna: {type(e).__name__}") from e


@app.get("/api/parcel/point")
async def parcel_point(request: Request, lat: float = Query(..., ge=48.9, le=55.0),
                       lon: float = Query(..., ge=13.9, le=24.3)):
    rate_limit(request)
    try:
        return jresp(await uldk.by_point(lon, lat))
    except uldk.ParcelNotFound as e:
        raise HTTPException(404, "W tym miejscu nie znaleziono działki ewidencyjnej.") from e
    except Exception as e:  # noqa: BLE001
        if isinstance(e, uldk.ServiceBlocked):
            raise HTTPException(503, "Serwer działek GUGiK (ULDK) czasowo blokuje zapytania z tego komputera. Spróbuj za kilka "
                                     "minut albo wybierz działkę zapamiętaną wcześniej na mapie.") from e
        raise HTTPException(502, f"Usługa ULDK GUGiK niedostępna: {type(e).__name__}") from e


@app.get("/api/geocode")
async def geocode_search(request: Request, q: str = Query(..., min_length=3, max_length=120)):
    """Place or address in Poland (OpenStreetMap) – used to move the map to the area of the parcel."""
    rate_limit(request)
    try:
        res = await geocode.search(q)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Wyszukiwarka adresów niedostępna: {type(e).__name__}") from e
    if not res:
        raise HTTPException(404, "Nie znaleziono takiego adresu w Polsce – wpisz miejscowość, np. „Brzeziny”.")
    return jresp(res)


@app.get("/api/parcel/neighborhood")
async def parcel_neighborhood(request: Request, id: str = Query(..., min_length=3, max_length=120)):
    """Permanent grassland, waters and ditches just outside the parcel (EGiB, KIEG) – fetched by the parcel card
    in the background (the cadastral service can be slow); the same result is reused by the analysis."""
    rate_limit(request)
    if not uldk.PARCEL_ID_RE.match(id):
        raise HTTPException(422, "Nieprawidłowy identyfikator działki.")
    try:
        parcel = await uldk.by_id(id)
        return jresp(await asyncio.wait_for(landuse.neighborhood(parcel), 20))
    except uldk.ParcelNotFound as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Usługa KIEG GUGiK nie odpowiedziała: {type(e).__name__}") from e


class PrepareRequest(BaseModel):
    parcel_id: str = Field(..., min_length=3, max_length=120)
    date: dt.date | None = None


@app.post("/api/prepare")
async def prepare(request: Request, body: PrepareRequest):
    """Parcel (and date) selected: land-use check and background download of the data for that date."""
    rate_limit(request)
    try:
        parcel = await pipeline.resolve_parcel(body.parcel_id.strip(), None, None)
        lu = await pipeline.prepare(parcel, body.date)
    except pipeline.AnalysisError as e:
        raise HTTPException(422, str(e)) from e
    return jresp({"parcel_id": parcel["id"], "landuse": lu,
                  "message": None if lu.get("is_agricultural") is not False
                  else pipeline.NOT_AGRI_MSG.format(detail=lu.get("detail"))})


@app.post("/api/analyze")
async def analyze(request: Request, body: AnalyzeRequest):
    rate_limit(request, cost=3)
    obs = None
    try:
        if body.parcel_id or (body.lat is not None and body.lon is not None):
            pid = body.parcel_id
            key = client_key(request, required=False)
            if pid and key:
                obs = reports.get_observations(key, pid) or None
        rep = await pipeline.analyze(body.parcel_id, body.lat, body.lon, body.crop, body.date, body.planting_date,
                                     observations=obs, compaction=body.compaction)
    except pipeline.AnalysisError as e:
        raise HTTPException(422, str(e)) from e
    rep = jsonable(rep)
    if body.save:
        reports.save(rep)
    return jresp(rep)


@app.get("/api/reports")
async def list_reports(parcel_id: str | None = Query(None, max_length=120)):
    return reports.list_for(parcel_id)


@app.get("/api/reports/{report_id}")
async def get_report(report_id: str):
    if not report_id.isalnum() or len(report_id) > 32:
        raise HTTPException(400, "Nieprawidłowy identyfikator raportu.")
    rep = reports.get(report_id)
    if not rep:
        raise HTTPException(404, "Nie znaleziono raportu.")
    return jresp(rep)


@app.get("/api/observations/{parcel_id:path}")
async def get_obs(request: Request, parcel_id: str):
    return reports.get_observations(client_key(request), parcel_id[:120])


@app.post("/api/observations/{parcel_id:path}")
async def post_obs(request: Request, parcel_id: str, batch: ObservationBatch):
    rate_limit(request)
    if not uldk.PARCEL_ID_RE.match(parcel_id):
        raise HTTPException(400, "Nieprawidłowy identyfikator działki.")
    n = reports.add_observations(client_key(request), parcel_id,
                                 [o.model_dump(mode="json") for o in batch.observations])
    return {"saved": n}


@app.delete("/api/observations/{parcel_id:path}")
async def del_obs(request: Request, parcel_id: str):
    reports.delete_observations(client_key(request), parcel_id[:120])
    return {"deleted": True}


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    return JSONResponse({"detail": "Błąd wewnętrzny serwera – spróbuj ponownie."}, status_code=500)


if settings.frontend_dir.exists():
    @app.get("/")
    async def index():
        return FileResponse(settings.frontend_dir / "index.html")

    app.mount("/", StaticFiles(directory=settings.frontend_dir), name="static")
