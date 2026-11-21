"""Soil data for the parcel.

1. IUNG-PIB – "Kategorie podatności gleb na suszę" (agricultural drought susceptibility categories I-IV,
   derived from 1:25 000 soil-agricultural maps; the same layer used by the official drought monitoring
   SMSR). Read through the public WMS of sgeo.iung.pl as a raster covering the parcel + 1 km buffer
   (colours decoded with the published legend) -> per-parcel category shares + land use context.
2. ISRIC SoilGrids 2.0 (CC BY 4.0) – sand/clay/silt/SOC/bulk density for 6 depth intervals at 250 m.
3. Pedotransfer functions: Saxton & Rawls (2006, SSSAJ 70:1569) -> field capacity, wilting point, TAW.
Both sources are fused: SoilGrids gives the vertical profile shape, the IUNG category constrains the
total available water (WOD) of the 0-100 cm profile to the officially published range.
"""
from __future__ import annotations

import asyncio
import concurrent.futures as cf
import math
import warnings

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.errors import NotGeoreferencedWarning
from rasterio.features import geometry_mask
from functools import lru_cache

from rasterio.transform import Affine, from_bounds
from rasterio.windows import Window
from shapely.geometry import shape

from ..config import settings

warnings.filterwarnings("ignore", category=NotGeoreferencedWarning)

from ..cache import cache
from ..http import client

IUNG_WMS = "https://sgeo.iung.pl/geoserver/Susza/wms"
SOILGRIDS = "https://rest.isric.org/soilgrids/v2.0/properties/query"

LEGEND = {  # value -> (hex colour, label)
    0: ("#FFFFFF", "brak danych"),
    1: ("#FFFF54", "Kategoria I – bardzo podatna na suszę"),
    2: ("#FF9D00", "Kategoria II – podatna na suszę"),
    3: ("#FD4200", "Kategoria III – średnio podatna na suszę"),
    4: ("#804000", "Kategoria IV – mało podatna na suszę"),
    5: ("#64CD6E", "Gleby organiczne"),
    11: ("#267300", "Lasy, zadrzewienia"),
    12: ("#73B2FF", "Wody"),
    13: ("#828282", "Tereny zabudowane"),
    14: ("#CCCCCC", "Tereny komunikacyjne, nieużytki"),
    19: ("#111111", "Tereny niesklasyfikowane"),
}
# WOD (woda ogólnie dostępna) ranges published by IUNG for categories I-IV [mm]
WOD_RANGE = {1: (70.0, 127.5), 2: (127.5, 170.0), 3: (170.0, 202.5), 4: (202.5, 260.0), 5: (200.0, 300.0)}
ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "org."}
# Hydrologic soil group (USDA) used for SCS-CN runoff, by IUNG category (texture-based mapping)
HSG = {1: "A", 2: "A/B", 3: "B", 4: "C/D", 5: "B/D"}
SG_DEPTHS = [(0, 5), (5, 15), (15, 30), (30, 60), (60, 100), (100, 200)]


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


_RGB2CLS = {_hex_to_rgb(c): v for v, (c, _) in LEGEND.items() if v not in (19,)}


def _decode_png(content: bytes) -> np.ndarray:
    with rasterio.MemoryFile(content) as mf, mf.open() as src:
        if src.count >= 3:
            rgb = src.read([1, 2, 3])
        else:
            idx = src.read(1)
            cmap = src.colormap(1)
            lut = np.zeros((256, 3), dtype=np.uint8)
            for k, v in cmap.items():
                lut[k] = v[:3]
            rgb = np.moveaxis(lut[idx], -1, 0)
    cls = np.full(rgb.shape[1:], 0, dtype=np.uint8)
    for col, v in _RGB2CLS.items():
        m = (rgb[0] == col[0]) & (rgb[1] == col[1]) & (rgb[2] == col[2])
        cls[m] = v
    return cls


async def iung_categories(geom_geojson: dict, buffer_m: float = 1000.0) -> dict:
    geom = shape(geom_geojson)
    minx, miny, maxx, maxy = geom.bounds
    lat0 = (miny + maxy) / 2
    dlat = buffer_m / 111_320
    dlon = buffer_m / (111_320 * math.cos(math.radians(lat0)))
    bb = (minx - dlon, miny - dlat, maxx + dlon, maxy + dlat)
    w_m = (bb[2] - bb[0]) * 111_320 * math.cos(math.radians(lat0))
    h_m = (bb[3] - bb[1]) * 111_320
    scale = max(w_m, h_m) / 800
    W, H = max(int(w_m / scale), 50), max(int(h_m / scale), 50)
    key = cache.key("iung-kat", [round(v, 6) for v in bb], W, H)
    cls = cache.get(key)
    if cls is None:
        params = {
            "SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetMap", "LAYERS": "Susza:katgl_landuse2024",
            "STYLES": "", "SRS": "EPSG:4326", "BBOX": ",".join(f"{v:.7f}" for v in bb), "WIDTH": W, "HEIGHT": H,
            "FORMAT": "image/png", "TRANSPARENT": "FALSE",
        }
        r = await client().get(IUNG_WMS, params=params, timeout=20)
        r.raise_for_status()
        if not r.headers.get("content-type", "").startswith("image/png"):
            raise RuntimeError("IUNG WMS nie zwrócił obrazu")
        cls = await asyncio.to_thread(_decode_png, r.content)
        cache.set(key, cls, ttl=180 * 86400)
    transform = from_bounds(*bb, cls.shape[1], cls.shape[0])
    inside = ~geometry_mask([geom_geojson], out_shape=cls.shape, transform=transform, all_touched=True)
    vals_in = cls[inside]
    vals_ctx = cls[~inside]

    def shares(v):
        v = v[v != 0]
        if v.size == 0:
            return {}
        u, c = np.unique(v, return_counts=True)
        return {int(a): round(float(b) / v.size, 3) for a, b in zip(u, c)}

    sh_in = shares(vals_in)
    agri = {k: s for k, s in sh_in.items() if k in (1, 2, 3, 4, 5)}
    dominant = max(agri, key=agri.get) if agri else None
    # area-weighted WOD estimate from category shares (midpoints)
    if agri:
        tot = sum(agri.values())
        wod_mid = sum(np.mean(WOD_RANGE[k]) * s for k, s in agri.items()) / tot
    else:
        wod_mid = None
    ctx = shares(vals_ctx)
    return {
        "source": "IUNG-PIB, Kategorie podatności gleb na suszę (WMS Susza:katgl_landuse2024)",
        "parcel_shares": {str(k): v for k, v in sh_in.items()},
        "dominant_category": dominant,
        "dominant_label": LEGEND[dominant][1] if dominant else None,
        "category_roman": ROMAN.get(dominant),
        "wod_range_mm": WOD_RANGE.get(dominant),
        "wod_weighted_mm": round(wod_mid, 0) if wod_mid else None,
        "context_1km": {
            "forest": ctx.get(11, 0.0), "water": ctx.get(12, 0.0), "built_up": ctx.get(13, 0.0),
            "agricultural": round(sum(ctx.get(k, 0.0) for k in (1, 2, 3, 4, 5)), 3),
            "organic_soils": ctx.get(5, 0.0),
        },
        "raster": {"classes": cls, "bbox": bb},
        "legend": {str(k): {"color": c, "label": lbl} for k, (c, lbl) in LEGEND.items()},
    }


SG_VRT = "/vsicurl/https://files.isric.org/soilgrids/latest/data/{p}/{p}_{a}-{b}cm_mean.vrt"
_sg_pool = cf.ThreadPoolExecutor(max_workers=6, thread_name_prefix="sg")


def _sg_read(prop: str, a: int, b: int, lat: float, lon: float):
    """Read the 3x3 (750 m) neighbourhood mean from the SoilGrids VRT/COG (Homolosine projection)."""
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="15", GDAL_HTTP_MAX_RETRY="2"):
        with rasterio.open(SG_VRT.format(p=prop, a=a, b=b)) as s:
            x, y = Transformer.from_crs(4326, s.crs, always_xy=True).transform(lon, lat)
            r, c = s.index(x, y)
            arr = s.read(1, window=Window(c - 1, r - 1, 3, 3), boundless=True, fill_value=s.nodata or 0).astype(float)
            nod = s.nodata
    arr = arr[(arr > 0) & (arr != nod)] if nod is not None else arr[arr > 0]
    return float(arr.mean()) / 10.0 if arr.size else None  # d_factor 10 -> % (texture) / g kg-1 (SOC)


@lru_cache(maxsize=1)
def _sg_local():
    path = settings.data_dir / "soilgrids" / "soilgrids_pl_1km.npz"
    if not path.exists():
        return None
    z = np.load(path, allow_pickle=False)
    d = {k: z[k] for k in z.files}
    tr = Affine(*[float(v) for v in d["transform"]])
    return d, tr, Transformer.from_crs(4326, str(d["crs"]), always_xy=True), int(d["nodata"])


def _sg_from_local(lat: float, lon: float) -> dict | None:
    loc = _sg_local()
    if loc is None:
        return None
    d, tr, t, nod = loc
    x, y = t.transform(lon, lat)
    col, row = ~tr * (x, y)
    r, c = int(row), int(col)
    out = {}
    for p in ("sand", "clay", "soc"):
        out[p] = []
        for a, b in SG_DEPTHS:
            arr = d[f"{p}_{a}-{b}cm"]
            if not (0 <= r < arr.shape[0] and 0 <= c < arr.shape[1]):
                return None
            v = arr[r, c]
            if v <= 0 or v == nod:
                win = arr[max(r - 1, 0):r + 2, max(c - 1, 0):c + 2]
                win = win[(win > 0) & (win != nod)]
                v = win.mean() if win.size else None
            out[p].append({"mean": None if v is None else float(v) / 10.0})
    if all(x["mean"] is None for x in out["sand"]):
        return None
    out["_resolution"] = "1 km (SoilGrids aggregated, kopia lokalna)"
    return out


async def soilgrids(lat: float, lon: float) -> dict:
    """SoilGrids 2.0 sand, clay [%] and SOC [g/kg] for six standard depths.

    Primary: local Poland extract of the 1 km aggregated product (instant). Fallback: live 250 m COGs.
    """
    local = _sg_from_local(lat, lon)
    if local is not None:
        return local
    key = cache.key("soilgrids-vrt", round(lat, 3), round(lon, 3))
    hit = cache.get(key)
    if hit is not None:
        return hit
    loop = asyncio.get_running_loop()
    props = ("sand", "clay", "soc")
    jobs = {(p, i): loop.run_in_executor(_sg_pool, _sg_read, p, a, b, lat, lon)
            for p in props for i, (a, b) in enumerate(SG_DEPTHS)}
    res = await asyncio.gather(*jobs.values(), return_exceptions=True)
    out = {p: [{"mean": None} for _ in SG_DEPTHS] for p in props}
    ok = 0
    for (p, i), v in zip(jobs.keys(), res):
        if not isinstance(v, Exception) and v is not None:
            out[p][i]["mean"] = v
            ok += 1
    if ok < len(jobs) * 0.7:
        raise RuntimeError(f"SoilGrids: odczytano tylko {ok}/{len(jobs)} warstw")
    out["_resolution"] = "250 m (SoilGrids, odczyt na żywo)"
    cache.set(key, out, ttl=365 * 86400)
    return out


def saxton_rawls(sand: float, clay: float, om: float) -> tuple[float, float]:
    """Return (theta_FC at -33 kPa, theta_WP at -1500 kPa) [m3/m3]. sand/clay fractions 0-1, om in %."""
    S, C, OM = sand, clay, min(max(om, 0.0), 8.0)
    t1500t = -0.024 * S + 0.487 * C + 0.006 * OM + 0.005 * S * OM - 0.013 * C * OM + 0.068 * S * C + 0.031
    t1500 = t1500t + (0.14 * t1500t - 0.02)
    t33t = -0.251 * S + 0.195 * C + 0.011 * OM + 0.006 * S * OM - 0.027 * C * OM + 0.452 * S * C + 0.299
    t33 = t33t + (1.283 * t33t ** 2 - 0.374 * t33t - 0.015)
    return float(t33), float(max(t1500, 0.01))


def build_profile(sg: dict | None, iung: dict | None) -> dict:
    """Fuse SoilGrids profile with the IUNG category; returns per-layer AWC and helper values."""
    layers = []
    notes = []
    if sg and all(sg.get(k) for k in ("sand", "clay", "soc")):
        for i, (a, b) in enumerate(SG_DEPTHS):
            sand = (sg["sand"][i]["mean"] or 0) / 100
            clay = (sg["clay"][i]["mean"] or 0) / 100
            soc_pct = (sg["soc"][i]["mean"] or 0) / 10  # g/kg -> %
            fc, wp = saxton_rawls(sand, clay, soc_pct * 1.724)
            layers.append({"top_cm": a, "bottom_cm": b, "sand_pct": round(sand * 100, 1),
                           "clay_pct": round(clay * 100, 1), "soc_pct": round(soc_pct, 2),
                           "fc": round(fc, 3), "wp": round(wp, 3), "awc_mm_per_m": round((fc - wp) * 1000, 1)})
    else:
        notes.append("Brak danych SoilGrids – profil retencji przyjęto z kategorii IUNG (rozkład jednorodny).")

    def taw_to(z_cm, lyr):
        tot = 0.0
        for L in lyr:
            top, bot = L["top_cm"], L["bottom_cm"]
            if top >= z_cm:
                break
            tot += L["awc_mm_per_m"] / 100 * (min(bot, z_cm) - top)
        return tot

    taw_sg_100 = taw_to(100, layers) if layers else None
    cat = iung.get("dominant_category") if iung else None
    target = None
    agri = {int(k): v for k, v in (iung or {}).get("parcel_shares", {}).items() if int(k) in WOD_RANGE}
    if cat in WOD_RANGE and agri:
        tot = sum(agri.values())
        # area-weighted WOD range of all IUNG categories present on the parcel (mixed parcels)
        lo = sum(WOD_RANGE[k][0] * s for k, s in agri.items()) / tot
        hi = sum(WOD_RANGE[k][1] * s for k, s in agri.items()) / tot
        mixed = max(agri.values()) / tot < 0.75
        label = (f"mieszanki kategorii IUNG ({', '.join(f'{ROMAN[k]}: {s / tot * 100:.0f}%' for k, s in agri.items())})"
                 if mixed else f"kategorii IUNG {ROMAN[cat]}")
        if taw_sg_100 is None:
            target = (lo + hi) / 2
        elif taw_sg_100 < lo or taw_sg_100 > hi:
            target = lo if taw_sg_100 < lo else hi
            notes.append(
                f"Retencja z SoilGrids ({taw_sg_100:.0f} mm/1 m) poza zakresem {label} "
                f"({lo:.0f}–{hi:.0f} mm) – skorygowano do granicy zakresu (mapa glebowo-rolnicza jest dokładniejsza "
                f"lokalnie niż model SoilGrids)."
            )
        if mixed:
            notes.append(f"Działka niejednorodna glebowo – retencję przyjęto jako średnią ważoną {label}.")
    elif cat is None:
        notes.append("Brak kategorii IUNG dla działki (np. teren nierolniczy) – użyto wyłącznie SoilGrids.")
    if not layers:
        base = target or 150.0
        layers = [{"top_cm": a, "bottom_cm": b, "awc_mm_per_m": base, "fc": None, "wp": None,
                   "sand_pct": None, "clay_pct": None, "soc_pct": None} for a, b in SG_DEPTHS]
        taw_sg_100 = base
    if target and taw_sg_100:
        f = target / taw_sg_100
        for L in layers:
            L["awc_mm_per_m"] = round(L["awc_mm_per_m"] * f, 1)
    taw100 = taw_to(100, layers)
    topsoil = layers[0] if layers else {}
    soc_top = np.mean([L["soc_pct"] for L in layers[:3] if L.get("soc_pct") is not None]) if layers and layers[0].get(
        "soc_pct") is not None else None
    sand_top = np.mean([L["sand_pct"] for L in layers[:3] if L.get("sand_pct") is not None]) if layers and layers[
        0].get("sand_pct") is not None else None
    clay_top = np.mean([L["clay_pct"] for L in layers[:3] if L.get("clay_pct") is not None]) if layers and layers[
        0].get("clay_pct") is not None else None
    return {
        "layers": layers,
        "taw_100cm_mm": round(taw100, 0),
        "taw_soilgrids_100cm_mm": round(taw_sg_100, 0) if taw_sg_100 else None,
        "soc_topsoil_pct": round(float(soc_top), 2) if soc_top is not None else None,
        "sand_topsoil_pct": round(float(sand_top), 0) if sand_top is not None else None,
        "clay_topsoil_pct": round(float(clay_top), 0) if clay_top is not None else None,
        "texture_class": texture_class(sand_top, clay_top) if sand_top is not None else None,
        "hsg": HSG.get(cat, "B"),
        "notes": notes,
        "topsoil": topsoil,
        "taw_to": taw_to,
    }


def texture_class(sand, clay):
    if sand is None or clay is None:
        return None
    silt = 100 - sand - clay
    if sand >= 85 and clay < 10:
        return "piasek"
    if sand >= 70 and clay < 15:
        return "piasek gliniasty"
    if clay >= 40:
        return "ił"
    if silt >= 50 and clay < 27:
        return "pył / glina pylasta"
    if clay >= 27:
        return "glina ciężka"
    if sand >= 52:
        return "glina lekka (piaszczysta)"
    return "glina średnia"
