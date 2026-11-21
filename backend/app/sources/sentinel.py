"""Sentinel-2 L2A (Copernicus, ESA) via the public Earth Search STAC catalogue (Element 84, AWS Open Data),
no account required: https://earth-search.aws.element84.com/v1

For each scene only the window covering the parcel is read from Cloud-Optimised GeoTIFFs (HTTP range
requests). Clouds, shadows, cirrus, snow and water are masked with the Scene Classification Layer (SCL).
Indices:
  NDVI = (B8A - B04) / (B8A + B04)  – vegetation vigour / canopy cover
  NDMI = (B8A - B11) / (B8A + B11)  – vegetation water content (Gao 1996; Wilson & Sader 2002)
"""
from __future__ import annotations

import asyncio
import concurrent.futures as cf
import datetime as dt
import time

import numpy as np
import rasterio
import rasterio.windows
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds as window_from_bounds
from shapely.geometry import mapping, shape
from shapely.ops import transform as shp_transform

from ..cache import cache
from ..http import client

STAC = "https://earth-search.aws.element84.com/v1/search"
COLLECTION = "sentinel-2-l2a"
BANDS = {"red": "B04", "nir08": "B8A", "swir16": "B11", "scl": "SCL"}
VALID_SCL = {4, 5}  # vegetation, not-vegetated (bare soil)
GDAL_ENV = dict(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif", GDAL_HTTP_MULTIRANGE="YES",
    GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES", VSI_CACHE="TRUE", GDAL_HTTP_TIMEOUT="12", GDAL_HTTP_MAX_RETRY="2",
    AWS_NO_SIGN_REQUEST="YES", GDAL_HTTP_VERSION="2", GDAL_INGESTED_BYTES_AT_OPEN="65536",
)
_pool = cf.ThreadPoolExecutor(max_workers=16, thread_name_prefix="s2")
_band_pool = cf.ThreadPoolExecutor(max_workers=24, thread_name_prefix="s2b")


async def search(geom: dict, start: dt.date, end: dt.date, max_cloud: float = 70, limit: int = 60) -> list[dict]:
    key = cache.key("s2-search-v2", geom, start.isoformat(), end.isoformat(), max_cloud, limit)
    hit = cache.get(key)
    if hit is not None:
        return hit
    body = {
        "collections": [COLLECTION], "intersects": geom, "limit": limit,
        "datetime": f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z",
        "query": {"eo:cloud_cover": {"lt": max_cloud}},
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
    }
    r = await client().post(STAC, json=body, timeout=15)
    r.raise_for_status()
    items = []
    seen = set()
    for f in r.json().get("features", []):
        p = f["properties"]
        day = p["datetime"][:10]
        if day in seen:  # same acquisition in overlapping tiles
            continue
        a = f["assets"]
        if not all(k in a for k in BANDS):
            continue
        offsets = {}
        # Earth Search already removes the BOA_ADD_OFFSET (baseline >= 04.00) when this flag is set,
        # although raster:bands still advertises offset -0.1 -> apply it only for non-harmonised data.
        harmonised = bool(p.get("earthsearch:boa_offset_applied"))
        for k in BANDS:
            rb = (a[k].get("raster:bands") or [{}])[0]
            offsets[k] = (rb.get("scale", 1.0), 0.0 if harmonised else rb.get("offset", 0.0))
        seen.add(day)
        items.append({
            "id": f["id"], "date": day, "cloud": p.get("eo:cloud_cover"), "epsg": p.get("proj:epsg"),
            "href": {k: a[k]["href"] for k in BANDS}, "scale_offset": offsets,
        })
    cache.set(key, items, ttl=6 * 3600 if (dt.date.today() - end).days < 7 else 90 * 86400)
    return items


def _read_band(href: str, win_bounds, shp_, sc_off):
    with rasterio.Env(**GDAL_ENV):
        with rasterio.open(href) as src:
            # B04 is 10 m – read it resampled onto the 20 m SCL grid
            w2 = window_from_bounds(*win_bounds, src.transform)
            data = src.read(1, window=w2, out_shape=shp_, boundless=True, fill_value=0,
                            resampling=Resampling.average).astype(float)
    sc, off = sc_off
    if off and np.nanpercentile(np.where(data > 0, data, np.nan), 1) < 1000:
        off = 0.0  # data evidently without the +1000 DN offset
    return np.where(data > 0, data * sc + off, np.nan)


def _read_item(item: dict, geom: dict, want_grid: bool) -> dict | None:
    """Read SCL first; skip the spectral bands entirely when the parcel is cloudy (saves 3 of 4 downloads),
    otherwise read the three bands in parallel."""
    key = cache.key("s2-read-v2", item["id"], geom, want_grid)
    hit = cache.get(key)
    if hit is not None:
        return hit
    try:
        with rasterio.Env(**GDAL_ENV):
            with rasterio.open(item["href"]["scl"]) as scl_src:
                crs = scl_src.crs
                tr = Transformer.from_crs(4326, crs.to_epsg() or crs, always_xy=True).transform
                g = shp_transform(tr, shape(geom))
                if g.area < 2000:  # very small parcel: buffer to get enough 20 m pixels
                    g = g.buffer(15)
                minx, miny, maxx, maxy = g.bounds
                win = window_from_bounds(minx - 20, miny - 20, maxx + 20, maxy + 20, scl_src.transform)
                win = win.round_offsets().round_lengths()
                scl = scl_src.read(1, window=win, boundless=True, fill_value=0)
                wtr = scl_src.window_transform(win)
                win_bounds = rasterio.windows.bounds(win, scl_src.transform)
        shp_ = scl.shape
        inside = ~geometry_mask([mapping(g)], out_shape=shp_, transform=wtr, all_touched=True)
        n_in = int(inside.sum())
        frac_scl = float((inside & np.isin(scl, list(VALID_SCL))).sum()) / max(n_in, 1)
        res = {"id": item["id"], "date": item["date"], "cloud_scene": item["cloud"], "n_pixels": n_in}
        if frac_scl < 0.6:
            res.update(usable=False, valid_fraction=round(frac_scl, 2))
            cache.set(key, res, ttl=365 * 86400)
            return res
        futs = {k: _band_pool.submit(_read_band, item["href"][k], win_bounds, shp_, item["scale_offset"][k])
                for k in ("red", "nir08", "swir16")}
        arrs = {k: f.result() for k, f in futs.items()}
        valid = inside & np.isin(scl, list(VALID_SCL)) & np.isfinite(arrs["red"]) & np.isfinite(arrs["swir16"])
        frac = float(valid.sum()) / max(n_in, 1)
        res["valid_fraction"] = round(frac, 2)
        if frac < 0.6:
            res["usable"] = False
            cache.set(key, res, ttl=365 * 86400)
            return res
        with np.errstate(invalid="ignore", divide="ignore"):
            ndvi = (arrs["nir08"] - arrs["red"]) / (arrs["nir08"] + arrs["red"])
            ndmi = (arrs["nir08"] - arrs["swir16"]) / (arrs["nir08"] + arrs["swir16"])
        res.update(
            usable=True,
            ndvi=round(float(np.nanmedian(ndvi[valid])), 3),
            ndmi=round(float(np.nanmedian(ndmi[valid])), 3),
            ndvi_p10=round(float(np.nanpercentile(ndvi[valid], 10)), 3),
            ndvi_p90=round(float(np.nanpercentile(ndvi[valid], 90)), 3),
            ndmi_p10=round(float(np.nanpercentile(ndmi[valid], 10)), 3),
            ndmi_p90=round(float(np.nanpercentile(ndmi[valid], 90)), 3),
            bare_fraction=round(float((scl[valid] == 5).mean()), 2),
        )
        if want_grid:
            inv = Transformer.from_crs(crs.to_epsg() or crs, 4326, always_xy=True).transform
            x0, y0 = wtr * (0, 0)
            x1, y1 = wtr * (shp_[1], shp_[0])
            lo0, la0 = inv(x0, y1)
            lo1, la1 = inv(x1, y0)
            grid = np.where(inside & valid, ndmi, np.nan)
            res["ndmi_grid"] = {
                "bbox": [lo0, la0, lo1, la1],
                "values": [[None if not np.isfinite(v) else round(float(v), 3) for v in row] for row in grid],
            }
        cache.set(key, res, ttl=365 * 86400)
        return res
    except Exception as e:  # noqa: BLE001
        return {"id": item["id"], "date": item["date"], "usable": False, "error": str(e)[:200]}


async def read_many(items: list[dict], geom: dict, deadline: float, grid_first: bool = False) -> list[dict]:
    if not items:
        return []
    loop = asyncio.get_running_loop()
    futs = [loop.run_in_executor(_pool, _read_item, it, geom, grid_first and i == 0) for i, it in enumerate(items)]
    out = []
    remaining = max(deadline - time.monotonic(), 0.5)
    done, pending = await asyncio.wait(futs, timeout=remaining)
    for f in done:
        r = f.result()
        if r:
            out.append(r)
    for p in pending:
        p.cancel()
    return out


async def collect(geom: dict, analysis_date: dt.date, deadline: float, history_years: int = 8) -> dict:
    """Current-season time series (120 days) + same-period history for anomaly assessment."""
    t_start = time.monotonic()
    cur_items = await search(geom, analysis_date - dt.timedelta(days=120), analysis_date, max_cloud=60, limit=40)
    hist_tasks = []
    for k in range(1, history_years + 1):
        y = analysis_date.year - k
        try:
            c = analysis_date.replace(year=y)
        except ValueError:
            c = analysis_date.replace(year=y, day=28)
        if c < dt.date(2017, 3, 1):
            break
        hist_tasks.append(search(geom, c - dt.timedelta(days=20), c + dt.timedelta(days=20), max_cloud=30, limit=10))
    hist_lists = await asyncio.gather(*hist_tasks, return_exceptions=True)
    hist_items = []
    for lst in hist_lists:
        if isinstance(lst, Exception):
            continue
        hist_items += sorted(lst, key=lambda it: it["cloud"] if it["cloud"] is not None else 100)[:1]
    cur_sel = cur_items[:6]
    t_search = time.monotonic() - t_start
    results = await read_many(cur_sel + hist_items, geom, deadline, grid_first=True)
    cur_ids = {it["id"] for it in cur_sel}
    current = sorted([r for r in results if r["id"] in cur_ids], key=lambda r: r["date"])
    history = sorted([r for r in results if r["id"] not in cur_ids], key=lambda r: r["date"])
    return {
        "source": "Copernicus Sentinel-2 L2A (ESA), katalog Earth Search (Element 84) – AWS Open Data",
        "scenes_found_current": len(cur_items),
        "current": current,
        "history": history,
        "requested": len(cur_sel) + len(hist_items),
        "read": len(results),
        "timing_s": {"stac_search": round(t_search, 2), "cog_reads": round(time.monotonic() - t_start - t_search, 2)},
    }
