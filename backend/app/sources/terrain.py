"""Terrain analysis for water retention planning.

DEM sources (first available within the time budget):
  1. GUGiK NMT (numeryczny model terenu, LiDAR, 1 m grid) – WCS of geoportal.gov.pl, requested resampled
     to ~5 m (free public data, PZGiK).
  2. Copernicus DEM GLO-30 (ESA, 30 m DSM) – public COGs on AWS Open Data (fallback).

Hydrological processing (pure numpy):
  * depression filling – Priority-Flood (Barnes et al. 2014, Computers & Geosciences 62:117)
  * D8 flow directions (O'Callaghan & Mark 1984) on the filled surface, flow accumulation
  * Topographic Wetness Index TWI = ln(a / tan β) (Beven & Kirkby 1979)
Results: slope statistics, depressions (natural places for water retention), wet zones,
runoff outlets from the parcel – returned as GeoJSON for the map.
"""
from __future__ import annotations

import asyncio
import concurrent.futures as cf
import heapq
import math
import warnings

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.features import geometry_mask, shapes
from rasterio.merge import merge
from rasterio.transform import Affine
from shapely.geometry import mapping, shape
from shapely.ops import transform as shp_transform

from ..cache import cache
from ..http import client

NMT_WCS = "https://mapy.geoportal.gov.pl/wss/service/PZGIK/NMT/GRID1/WCS/DigitalTerrainModelFormatTIFF"
COP_URL = "https://copernicus-dem-30m.s3.amazonaws.com/{n}/{n}.tif"
_to2180 = Transformer.from_crs(4326, 2180, always_xy=True).transform
_from2180 = Transformer.from_crs(2180, 4326, always_xy=True).transform
_pool = cf.ThreadPoolExecutor(max_workers=4, thread_name_prefix="dem")
GDAL_ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", AWS_NO_SIGN_REQUEST="YES", GDAL_HTTP_TIMEOUT="15")


def _bbox2180(geom: dict, buffer_m: float):
    g = shp_transform(_to2180, shape(geom))
    minx, miny, maxx, maxy = g.bounds
    return g, (minx - buffer_m, miny - buffer_m, maxx + buffer_m, maxy + buffer_m)


async def _gugik_dem(bb, res: float):
    w = max(int((bb[2] - bb[0]) / res), 20)
    h = max(int((bb[3] - bb[1]) / res), 20)
    params = {
        "SERVICE": "WCS", "VERSION": "2.0.1", "REQUEST": "GetCoverage", "COVERAGEID": "DTM_PL-KRON86-NH_TIFF",
        "FORMAT": "image/tiff",
    }
    q = "&".join(f"{k}={v}" for k, v in params.items())
    url = (f"{NMT_WCS}?{q}&SUBSET=x({bb[0]:.0f},{bb[2]:.0f})&SUBSET=y({bb[1]:.0f},{bb[3]:.0f})"
           f"&SCALESIZE=x({w}),y({h})")
    r = await client().get(url, timeout=25)
    r.raise_for_status()
    if "tiff" not in r.headers.get("content-type", ""):
        raise RuntimeError("NMT WCS: brak GeoTIFF w odpowiedzi")

    def _read(content):
        with rasterio.MemoryFile(content) as mf, mf.open() as src:
            a = src.read(1).astype(float)
            nod = src.nodata
            if nod is not None:
                a[a == nod] = np.nan
            a[a < -100] = np.nan
            # the service returns the requested extent – build a north-up transform in EPSG:2180
            tr = Affine((bb[2] - bb[0]) / a.shape[1], 0, bb[0], 0, -(bb[3] - bb[1]) / a.shape[0], bb[3])
            return a, tr

    return await asyncio.to_thread(_read, r.content)


def _cop_dem(geom: dict, buffer_m: float):
    g = shape(geom)
    minx, miny, maxx, maxy = g.bounds
    lat0 = (miny + maxy) / 2
    dlat = buffer_m / 111_320
    dlon = buffer_m / (111_320 * math.cos(math.radians(lat0)))
    bb = (minx - dlon, miny - dlat, maxx + dlon, maxy + dlat)
    names = set()
    for la in range(math.floor(bb[1]), math.floor(bb[3]) + 1):
        for lo in range(math.floor(bb[0]), math.floor(bb[2]) + 1):
            names.add(f"Copernicus_DSM_COG_10_N{la:02d}_00_E{lo:03d}_00_DEM")
    with rasterio.Env(**GDAL_ENV):
        srcs = [rasterio.open(COP_URL.format(n=n)) for n in sorted(names)]
        try:
            arr, tr = merge(srcs, bounds=bb)
        finally:
            for s in srcs:
                s.close()
    a = arr[0].astype(float)
    a[a < -100] = np.nan
    return a, tr, bb


def priority_flood(dem: np.ndarray) -> np.ndarray:
    """Priority-Flood depression filling with epsilon (Barnes et al. 2014) – creates drainable surface."""
    h, w = dem.shape
    filled = np.where(np.isnan(dem), np.nanmin(dem) if np.isfinite(dem).any() else 0, dem).copy()
    closed = np.zeros((h, w), dtype=bool)
    pq = []
    for r in range(h):
        for c in (0, w - 1):
            heapq.heappush(pq, (filled[r, c], r, c))
            closed[r, c] = True
    for c in range(1, w - 1):
        for r in (0, h - 1):
            heapq.heappush(pq, (filled[r, c], r, c))
            closed[r, c] = True
    eps = 1e-4
    nbr = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    while pq:
        z, r, c = heapq.heappop(pq)
        for dr, dc in nbr:
            rr, cc = r + dr, c + dc
            if 0 <= rr < h and 0 <= cc < w and not closed[rr, cc]:
                closed[rr, cc] = True
                if filled[rr, cc] <= z:
                    filled[rr, cc] = z + eps
                heapq.heappush(pq, (filled[rr, cc], rr, cc))
    return filled


def d8_accumulation(filled: np.ndarray, dx: float, dy: float):
    h, w = filled.shape
    nbr = np.array([(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)])
    dist = np.sqrt((nbr[:, 0] * dy) ** 2 + (nbr[:, 1] * dx) ** 2)
    pad = np.pad(filled, 1, mode="edge")
    drops = np.stack([(filled - pad[1 + dr:1 + dr + h, 1 + dc:1 + dc + w]) / dist[k]
                      for k, (dr, dc) in enumerate(nbr)])
    direction = np.argmax(drops, axis=0)
    has_out = drops.max(axis=0) > 0
    acc = np.ones((h, w))
    order = np.argsort(filled, axis=None)[::-1]
    for idx in order:
        r, c = divmod(int(idx), w)
        if not has_out[r, c]:
            continue
        k = direction[r, c]
        rr, cc = r + nbr[k, 0], c + nbr[k, 1]
        if 0 <= rr < h and 0 <= cc < w:
            acc[rr, cc] += acc[r, c]
    return acc, direction, has_out


def _vectorize(mask: np.ndarray, transform, min_cells: int) -> list:
    """Raster mask -> list of shapely polygons in the raster CRS (small patches dropped)."""
    feats = []
    for geom, _ in shapes(mask.astype(np.uint8), mask=mask, transform=transform):
        g = shape(geom)
        if g.area <= 0 or g.area / abs(transform.a * transform.e) < min_cells:
            continue
        feats.append(g)
    return feats


def analyse(dem: np.ndarray, transform, crs_metric: bool, parcel_geom: dict, src_name: str,
            res_m: float) -> dict:
    to4326 = _from2180 if crs_metric else None
    if crs_metric:
        dx = dy = abs(transform.a)
        pg = mapping(shp_transform(_to2180, shape(parcel_geom)))
    else:
        lat0 = transform.f + transform.e * dem.shape[0] / 2
        dx = abs(transform.a) * 111_320 * math.cos(math.radians(lat0))
        dy = abs(transform.e) * 111_320
        pg = parcel_geom
    inside = ~geometry_mask([pg], out_shape=dem.shape, transform=transform, all_touched=True)
    gy, gx = np.gradient(np.where(np.isnan(dem), np.nanmean(dem), dem), dy, dx)
    slope = np.sqrt(gx ** 2 + gy ** 2)
    slope_pct = slope * 100
    aspect = (np.degrees(np.arctan2(-gx, gy)) + 360) % 360  # 0 = north, clockwise (downslope direction)
    filled = priority_flood(dem)
    depth = filled - np.where(np.isnan(dem), filled, dem)
    acc, direction, has_out = d8_accumulation(filled, dx, dy)
    cell_area = dx * dy
    a_spec = acc * cell_area / max(dx, dy)
    twi = np.log(a_spec / np.maximum(np.tan(np.arctan(slope)), 0.001))

    s_in = slope_pct[inside]
    asp_in = aspect[inside]
    dem_in = dem[inside]
    dep_thr = 0.15 if res_m <= 6 else 0.5
    dep_mask = (depth > dep_thr) & inside
    twi_thr = np.nanpercentile(twi[inside], 90) if inside.sum() > 10 else np.inf
    wet_mask = (twi >= twi_thr) & inside
    min_cells = max(int(150 / cell_area), 2)

    def out_geom(g):
        return mapping(shp_transform(to4326, g) if to4326 else g)

    depressions = []
    for g in _vectorize(dep_mask, transform, min_cells):
        m = ~geometry_mask([mapping(g)], out_shape=dem.shape, transform=transform, all_touched=False) & dep_mask
        if not m.any():
            continue
        area = float(m.sum() * cell_area)
        d = float(np.nanmax(depth[m]))
        vol = float(np.nansum(depth[m]) * cell_area)
        depressions.append({"type": "Feature", "geometry": out_geom(g),
                            "properties": {"kind": "depression", "area_m2": round(area), "max_depth_m": round(d, 2),
                                           "volume_m3": round(vol)}})
    depressions.sort(key=lambda f: -f["properties"]["volume_m3"])
    wet = [{"type": "Feature", "geometry": out_geom(g), "properties": {"kind": "wet_zone"}}
           for g in _vectorize(wet_mask, transform, min_cells)]

    # main flow lines: cells with large contributing area
    acc_thr = max(np.nanpercentile(acc[inside], 97) if inside.sum() > 10 else 50, 2000 / cell_area)
    flow_mask = acc >= acc_thr
    flow = [{"type": "Feature", "geometry": out_geom(g), "properties": {"kind": "flow_path"}}
            for g in _vectorize(flow_mask, transform, 2)]

    # outlets: parcel boundary cells whose D8 receiver lies outside the parcel, ranked by accumulation
    nbr = np.array([(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)])
    rr, cc = np.where(inside & has_out)
    outlets = []
    if len(rr):
        k = direction[rr, cc]
        r2, c2 = rr + nbr[k, 0], cc + nbr[k, 1]
        valid = (r2 >= 0) & (r2 < dem.shape[0]) & (c2 >= 0) & (c2 < dem.shape[1])
        leaving = np.zeros_like(valid)
        leaving[valid] = ~inside[r2[valid], c2[valid]]
        cand = np.where(leaving)[0]
        cand = cand[np.argsort(-acc[rr[cand], cc[cand]])][:3]
        for i in cand:
            x, y = transform * (cc[i] + 0.5, rr[i] + 0.5)
            lon, lat = to4326(x, y) if to4326 else (x, y)
            outlets.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                            "properties": {"kind": "outlet",
                                           "contributing_area_m2": round(float(acc[rr[i], cc[i]] * cell_area))}})
    # dominant downslope direction
    if asp_in.size:
        ang = np.radians(asp_in[s_in > 0.5]) if (s_in > 0.5).any() else np.radians(asp_in)
        mean_dir = (math.degrees(math.atan2(np.sin(ang).mean(), np.cos(ang).mean())) + 360) % 360
    else:
        mean_dir = None
    dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    grid = _relief_grid(dem, inside, dep_mask, dx, dy)
    return {
        "source": src_name,
        "resolution_m": round(res_m, 1),
        "elevation_min": round(float(np.nanmin(dem_in)), 1) if dem_in.size else None,
        "elevation_max": round(float(np.nanmax(dem_in)), 1) if dem_in.size else None,
        "elevation_mean": round(float(np.nanmean(dem_in)), 1) if dem_in.size else None,
        "relief_m": round(float(np.nanmax(dem_in) - np.nanmin(dem_in)), 1) if dem_in.size else None,
        "slope_mean_pct": round(float(np.nanmean(s_in)), 1) if s_in.size else None,
        "slope_p90_pct": round(float(np.nanpercentile(s_in, 90)), 1) if s_in.size else None,
        "share_slope_gt_5pct": round(float((s_in > 5).mean()), 2) if s_in.size else None,
        "downslope_direction": dirs[int(((mean_dir + 22.5) % 360) // 45)] if mean_dir is not None else None,
        "depression_share": round(float(dep_mask.sum() / max(inside.sum(), 1)), 3),
        "depression_volume_m3": round(sum(f["properties"]["volume_m3"] for f in depressions)),
        "twi_mean": round(float(np.nanmean(twi[inside])), 2) if inside.any() else None,
        "downslope_azimuth_deg": round(mean_dir) if mean_dir is not None else None,
        "relief_grid": grid,
        "features": {"type": "FeatureCollection", "features": depressions[:8] + wet[:10] + flow[:15] + outlets},
    }


def _relief_grid(dem: np.ndarray, inside: np.ndarray, dep_mask: np.ndarray, dx: float, dy: float,
                 max_cells: int = 40) -> dict | None:
    """Real elevation of the parcel for the 3D preview: the DEM cropped to the parcel's bounding box and
    block-averaged to at most `max_cells` × `max_cells` (north up). Cells outside the parcel are null."""
    rows, cols = np.where(inside)
    if rows.size < 4:
        return None
    r0, r1, c0, c1 = rows.min(), rows.max() + 1, cols.min(), cols.max() + 1
    sub, ins, dep = dem[r0:r1, c0:c1], inside[r0:r1, c0:c1], dep_mask[r0:r1, c0:c1]
    f = max(1, int(np.ceil(max(sub.shape) / max_cells)))
    nr, nc = int(np.ceil(sub.shape[0] / f)), int(np.ceil(sub.shape[1] / f))
    pad = ((0, nr * f - sub.shape[0]), (0, nc * f - sub.shape[1]))
    sub = np.pad(sub, pad, constant_values=np.nan).reshape(nr, f, nc, f)
    ins = np.pad(ins, pad, constant_values=False).reshape(nr, f, nc, f).mean(axis=(1, 3))
    dep = np.pad(dep, pad, constant_values=False).reshape(nr, f, nc, f).mean(axis=(1, 3))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN blocks outside the DEM
        elev = np.nanmean(sub, axis=(1, 3))
    ok = (ins >= 0.5) & np.isfinite(elev)
    return {"rows": nr, "cols": nc, "cell_x_m": round(dx * f, 1), "cell_y_m": round(dy * f, 1),
            "elev": [[round(float(elev[i, j]), 2) if ok[i, j] else None for j in range(nc)] for i in range(nr)],
            "depression": [[1 if ok[i, j] and dep[i, j] >= 0.3 else 0 for j in range(nc)] for i in range(nr)]}



_inflight: dict[str, asyncio.Task] = {}


async def _gugik_full(geom: dict, key: str) -> dict:
    _, bb = _bbox2180(geom, 150.0)
    extent = max(bb[2] - bb[0], bb[3] - bb[1])
    res = max(5.0, extent / 400)
    dem, tr = await _gugik_dem(bb, res)
    if np.isfinite(dem).mean() < 0.8:
        raise RuntimeError("NMT: niekompletny wycinek")
    out = await asyncio.to_thread(analyse, dem, tr, True, geom, "GUGiK NMT (LiDAR, siatka 1 m, przeskalowana)", res)
    cache.set(key, out, ttl=365 * 86400)
    return out


async def terrain(geom: dict, deadline_s: float = 14.0) -> dict:
    """High-resolution GUGiK NMT if it arrives within the deadline; otherwise Copernicus DEM. A slow GUGiK
    request is not cancelled – it finishes in the background and is cached for the next analysis."""
    key_g = cache.key("terrain-gugik-v2", geom)
    key_c = cache.key("terrain-cop-v2", geom)
    hit = cache.get(key_g)
    if hit is not None:
        return hit
    task = _inflight.get(key_g)
    if task is None or task.done():
        task = asyncio.create_task(_gugik_full(geom, key_g))
        _inflight[key_g] = task
        task.add_done_callback(lambda t: (_inflight.pop(key_g, None), t.exception() if not t.cancelled() else None))

    async def _cop():
        hit_c = cache.get(key_c)
        if hit_c is not None:
            return hit_c
        loop = asyncio.get_running_loop()
        dem, tr, _ = await loop.run_in_executor(_pool, _cop_dem, geom, 300.0)
        out_c = await asyncio.to_thread(analyse, dem, tr, False, geom, "Copernicus DEM GLO-30 (DSM 30 m)", 30.0)
        cache.set(key_c, out_c, ttl=90 * 86400)
        return out_c

    # the fallback runs in parallel from the start, so a slow GUGiK service costs at most `deadline_s`
    cop_task = asyncio.create_task(_cop())
    done, _ = await asyncio.wait({task}, timeout=deadline_s)
    errors = []
    if task in done:
        if task.exception() is None:
            cop_task.cancel()
            return task.result()
        errors.append(f"GUGiK NMT: {type(task.exception()).__name__} {task.exception()}"[:160])
    else:
        errors.append(f"GUGiK NMT: brak odpowiedzi w {deadline_s:.0f} s (pobieranie kontynuowane w tle)")
    out = dict(await cop_task)
    out["fallback_reason"] = errors
    return out
