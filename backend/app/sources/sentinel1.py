"""Sentinel-1 C-band SAR (Copernicus, ESA) – radiometrically terrain-corrected backscatter γ0 (RTC, 10 m, VV + VH)
from the Microsoft Planetary Computer open-data catalogue (anonymous SAS token, no account):
https://planetarycomputer.microsoft.com/dataset/sentinel-1-rtc

Radar sees the soil through clouds, day and night, every 1–3 days over Poland (several relative orbits), so
it gives an observation of the parcel's *current* soil moisture where Sentinel-2 is cloud-blocked.
Parcel statistics are computed server-side by the Planetary Computer data API (TiTiler, one small request per
scene, ~0.3 s, data read next to the storage); when it fails the window covering the parcel is read directly
from the Cloud-Optimised GeoTIFF (HTTP range requests, slower).

Per acquisition the parcel mean of linear γ0 is converted to dB. Scenes:
  * all acquisitions of the last `recent_days` – used for assimilation,
  * an evenly spread subsample of up to `hist_per_orbit` acquisitions per relative orbit from the previous
    `years` years – used for the change-detection references (driest / wettest state of this parcel)
    and the radar–balance agreement check (VV and VH for all: VH − VV screens out dense vegetation).
The soil-moisture retrieval itself is in analysis/s1moisture.py.
"""
from __future__ import annotations

import asyncio
import concurrent.futures as cf
import datetime as dt
import time

import httpx
import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds as window_from_bounds
from shapely.geometry import mapping, shape
from shapely.ops import transform as shp_transform

from ..cache import cache
from ..http import client

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
STATS = "https://planetarycomputer.microsoft.com/api/data/v1/item/statistics"
SAS = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-1-rtc"
COLLECTION = "sentinel-1-rtc"
FIRST_DATE = dt.date(2014, 10, 3)
GDAL_ENV = dict(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MULTIRANGE="YES", GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES",
    VSI_CACHE="TRUE", GDAL_HTTP_TIMEOUT="12", GDAL_HTTP_MAX_RETRY="2", GDAL_HTTP_VERSION="2",
    GDAL_INGESTED_BYTES_AT_OPEN="65536", CPL_VSIL_CURL_USE_HEAD="NO",
)
_pool = cf.ThreadPoolExecutor(max_workers=16, thread_name_prefix="s1")
_CONCURRENCY = 20
_token: dict = {"value": None, "expires": 0.0}


async def _sas_token() -> str:
    if _token["value"] and time.time() < _token["expires"] - 600:
        return _token["value"]
    r = await client().get(SAS, timeout=10)
    r.raise_for_status()
    js = r.json()
    exp = time.time() + 3600
    try:
        exp = dt.datetime.fromisoformat(js["msft:expiry"].replace("Z", "+00:00")).timestamp()
    except Exception:  # noqa: BLE001
        pass
    _token.update(value=js["token"], expires=exp)
    return js["token"]


async def search(geom: dict, start: dt.date, end: dt.date) -> list[dict]:
    key = cache.key("s1-search-v2", geom, start.isoformat(), end.isoformat())
    hit = cache.get(key)
    if hit is not None:
        return hit
    body = {
        "collections": [COLLECTION], "intersects": geom, "limit": 1000,
        "datetime": f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z",
        "fields": {"include": ["id", "geometry", "properties.datetime", "properties.sat:relative_orbit",
                               "properties.sat:orbit_state", "assets.vv.href", "assets.vh.href"],
                   "exclude": ["links", "bbox"]},
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
    }
    feats = []
    for _ in range(4):  # pagination (1000 items per page ≈ 6 years at one location)
        r = await client().post(STAC, json=body, timeout=20)
        r.raise_for_status()
        js = r.json()
        feats += js.get("features", [])
        nxt = next((ln for ln in js.get("links", []) if ln.get("rel") == "next"), None)
        if not nxt or not nxt.get("body"):
            break
        body = {**body, **nxt["body"]}
    parcel = shape(geom)
    groups: dict[tuple, list] = {}
    for f in feats:
        p, a = f.get("properties", {}), f.get("assets", {})
        if "vv" not in a or "vh" not in a:
            continue
        t = p["datetime"]
        groups.setdefault((t[:13], p.get("sat:relative_orbit")), []).append(
            {"id": f.get("id") or _item_id(a["vv"]["href"]), "date": t[:10], "time": t[11:16], "orbit": p.get("sat:relative_orbit"),
             "pass": p.get("sat:orbit_state"), "vv": a["vv"]["href"], "vh": a["vh"]["href"],
             "covers": bool(f.get("geometry")) and shape(f["geometry"]).contains(parcel)})
    items = []
    for (_, _orb), g in groups.items():
        # one acquisition can be split into consecutive slices – prefer the one that covers the whole parcel
        full = [x for x in g if x["covers"]]
        first = full[0] if full else g[0]
        items.append({**first, "parts": [] if full else [x["vv"] for x in g[1:]],
                      "parts_vh": [] if full else [x["vh"] for x in g[1:]]})
    items.sort(key=lambda x: (x["date"], x["time"]), reverse=True)
    cache.set(key, items, ttl=6 * 3600 if (dt.date.today() - end).days < 7 else 90 * 86400)
    return items


def _item_id(href: str) -> str:
    # .../S1C_IW_GRDH_1SDV_<start>_<stop>_<orbit>_<datatake>_<uid>/measurement/iw-vv.rtc.tiff -> STAC item id
    return href.split("/")[-3].rsplit("_", 1)[0] + "_rtc"


def _parcel_sum(href: str, token: str, geom: dict) -> tuple[float, int]:
    """Sum of linear γ0 and pixel count inside the parcel for one COG."""
    with rasterio.Env(**GDAL_ENV):
        with rasterio.open(f"{href}?{token}") as src:
            epsg = src.crs.to_epsg() or src.crs
            g = shp_transform(Transformer.from_crs(4326, epsg, always_xy=True).transform, shape(geom))
            if g.area < 3000:  # small parcel: buffer to keep enough 10 m pixels
                g = g.buffer(10)
            minx, miny, maxx, maxy = g.bounds
            win = window_from_bounds(minx - 10, miny - 10, maxx + 10, maxy + 10, src.transform)
            win = win.round_offsets().round_lengths()
            data = src.read(1, window=win, boundless=True, fill_value=src.nodata or 0).astype(float)
            wtr = src.window_transform(win)
    inside = ~geometry_mask([mapping(g)], out_shape=data.shape, transform=wtr, all_touched=False)
    ok = inside & np.isfinite(data) & (data > 0) & (data < 10)
    return float(data[ok].sum()), int(ok.sum())


def _read_direct(item: dict, token: str, geom: dict, want_vh: bool) -> dict:
    sums = {}
    for pol in ("vv", "vh") if want_vh else ("vv",):
        hrefs = [item[pol]] + item.get("parts" if pol == "vv" else "parts_vh", [])
        s_, n_ = 0.0, 0
        for h in hrefs:
            a, b = _parcel_sum(h, token, geom)
            s_, n_ = s_ + a, n_ + b
        sums[pol] = (s_, n_)
    return sums


async def _read_item(item: dict, token: str, geom: dict, want_vh: bool, sem: asyncio.Semaphore) -> dict | None:
    key = cache.key("s1-read-v2", item["vv"], geom, want_vh)
    hit = cache.get(key)
    if hit is not None:
        return hit
    out = {"date": item["date"], "time": item["time"], "orbit": item["orbit"], "pass": item["pass"]}
    pols = ["vv", "vh"] if want_vh else ["vv"]
    sums = None
    try:
        ids = [item["id"]] + [_item_id(h) for h in item.get("parts", [])]
        acc = {p: [0.0, 0] for p in pols}
        feat = {"type": "Feature", "properties": {}, "geometry": geom}
        for iid in ids:
            for attempt in range(2):
                async with sem:
                    r = await client().post(STATS, params={"collection": COLLECTION, "item": iid, "assets": pols},
                                            json=feat, timeout=15)
                if r.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                    await asyncio.sleep(1.0)  # throttled / transient – one polite retry
                    continue
                break
            r.raise_for_status()
            st = r.json()["properties"]["statistics"]
            for p in pols:
                b = st.get(f"{p}_b1") or {}
                if b.get("count"):
                    acc[p][0] += float(b["sum"])
                    acc[p][1] += int(b["count"])
        sums = {p: tuple(v) for p, v in acc.items()}
        out["method"] = "server"
    except Exception as e0:  # noqa: BLE001 – fall back to direct COG window reads
        out["fallback_reason"] = (f"HTTP {e0.response.status_code}" if isinstance(e0, httpx.HTTPStatusError)
                                  else type(e0).__name__)
        try:
            loop = asyncio.get_running_loop()
            sums = await loop.run_in_executor(_pool, _read_direct, item, token, geom, want_vh)
            out["method"] = "direct"
        except Exception as e:  # noqa: BLE001
            return {**out, "error": str(e)[:160]}
    for p in pols:
        s_, n_ = sums[p]
        if n_ < 5 or s_ <= 0:
            return None
        out[f"{p}_db"] = round(10 * float(np.log10(s_ / n_)), 3)
        out["n_pixels"] = n_
    cache.set(key, out, ttl=365 * 86400)
    return out


def _spread(items: list[dict], k: int) -> list[dict]:
    if len(items) <= k:
        return items
    idx = np.linspace(0, len(items) - 1, k).round().astype(int)
    return [items[i] for i in sorted(set(idx))]


async def collect(geom: dict, analysis_date: dt.date, deadline: float, years: int = 3, recent_days: int = 60,
                  hist_per_orbit: int = 16) -> dict:
    t0 = time.monotonic()
    start = max(FIRST_DATE, analysis_date - dt.timedelta(days=int(365.25 * years)))
    items, token = await asyncio.gather(search(geom, start, analysis_date), _sas_token())
    t_search = time.monotonic() - t0
    cut = (analysis_date - dt.timedelta(days=recent_days)).isoformat()
    recent = [it for it in items if it["date"] > cut]
    by_orbit: dict = {}
    for it in items:
        if it["date"] <= cut:
            by_orbit.setdefault(it["orbit"], []).append(it)
    hist = [x for lst in by_orbit.values() for x in _spread(sorted(lst, key=lambda x: x["date"]), hist_per_orbit)]
    sem = asyncio.Semaphore(_CONCURRENCY)
    # recent scenes first: they matter most for the current state
    futs = [asyncio.ensure_future(_read_item(it, token, geom, True, sem)) for it in recent]
    # VH comes in the same server request – needed for the vegetation screen of the history as well
    futs += [asyncio.ensure_future(_read_item(it, token, geom, True, sem)) for it in hist]
    obs, errors, fallbacks = [], 0, {}
    if futs:
        done, pending = await asyncio.wait(futs, timeout=max(deadline - time.monotonic(), 0.5))
        for f in pending:
            f.cancel()
        for f in done:
            r = f.result()
            if r and r.get("fallback_reason"):
                fallbacks[r["fallback_reason"]] = fallbacks.get(r["fallback_reason"], 0) + 1
            if r and "error" not in r and "vv_db" in r:
                r["recent"] = r["date"] > cut
                obs.append(r)
            elif r and "error" in r:
                errors += 1
    obs.sort(key=lambda r: (r["date"], r["time"]))
    return {
        "source": "Copernicus Sentinel-1 RTC γ0 (ESA; korekcja terenu: Microsoft Planetary Computer)",
        "found": len(items), "requested": len(futs), "read": len(obs), "errors": errors,
        "server_fallbacks": fallbacks,
        "period": [start.isoformat(), analysis_date.isoformat()], "recent_days": recent_days,
        "observations": obs,
        "timing_s": {"stac_search": round(t_search, 2), "cog_reads": round(time.monotonic() - t0 - t_search, 2)},
    }
