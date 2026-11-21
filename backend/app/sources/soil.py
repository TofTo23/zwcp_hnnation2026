"""Soil data for the parcel.

1. IUNG-PIB – "Kategorie podatności gleb na suszę" (agricultural drought susceptibility categories I-IV,
   derived from 1:25 000 soil-agricultural maps; the same layer used by the official drought monitoring
   SMSR). Read through the public WMS of sgeo.iung.pl as a raster covering the parcel + 1 km buffer
   (colours decoded with the published legend) -> per-parcel category shares + land use context.
2. ISRIC SoilGrids 2.0 (CC BY 4.0) – sand/clay/silt/SOC/bulk density for 6 depth intervals at 250 m.
3. Pedotransfer functions: Saxton & Rawls (2006, SSSAJ 70:1569) -> field capacity, wilting point, TAW,
   saturated hydraulic conductivity, incl. the density factor DF for compacted soil (farmer's input).
4. EGiB soil valuation class (klasa bonitacyjna, from landuse.py) -> refinement of the retention within the
   IUNG range (heuristic, see build_profile).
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


def saxton_rawls_props(sand: float, clay: float, om: float, df: float = 1.0) -> dict:
    """Saxton & Rawls (2006, SSSAJ 70:1569, Table 1) with the density adjustment (eqs 6-9).

    sand/clay as fractions 0-1, organic matter in % (capped at 8 %), df = density factor 0.9-1.3
    (1.0 = soil as described by the regressions, > 1 = compacted, < 1 = loosened):
      rho_N    = (1 - theta_S) * 2.65            normal (matric) bulk density [g/cm3]
      rho_DF   = rho_N * DF
      theta_S-DF  = 1 - rho_DF / 2.65
      theta_33-DF = theta_33 - 0.2 (theta_S - theta_S-DF)
      theta_1500 is not affected by density;
      lambda = (ln theta_33-DF - ln theta_1500) / (ln 1500 - ln 33)
      Ks = 1930 (theta_S-DF - theta_33-DF)^(3 - lambda)   [mm/h]
    Checked against the reference implementation in the R package rcropmod (ldemaz, pedotransfer.R –
    validated there with the SPAW model) and the WEPP/WEPS Fortran routine saxpar.for (same regressions,
    no density term). Returns fc, wp, saturation (sat), Ks [mm/h] and bulk density [g/cm3].
    """
    S, C, OM = sand, clay, min(max(om, 0.0), 8.0)
    DF = min(max(float(df), 0.9), 1.3)
    t1500t = -0.024 * S + 0.487 * C + 0.006 * OM + 0.005 * S * OM - 0.013 * C * OM + 0.068 * S * C + 0.031
    t1500 = t1500t + (0.14 * t1500t - 0.02)
    t33t = -0.251 * S + 0.195 * C + 0.011 * OM + 0.006 * S * OM - 0.027 * C * OM + 0.452 * S * C + 0.299
    t33 = t33t + (1.283 * t33t ** 2 - 0.374 * t33t - 0.015)
    ts33t = 0.278 * S + 0.034 * C + 0.022 * OM - 0.018 * S * OM - 0.027 * C * OM - 0.584 * S * C + 0.078
    ts33 = ts33t + (0.636 * ts33t - 0.107)
    t_sat = t33 + ts33 - 0.097 * S + 0.043
    wp = max(t1500, 0.01)
    rho_df = (1 - t_sat) * 2.65 * DF
    sat_df = 1 - rho_df / 2.65
    fc_df = max(t33 - 0.2 * (t_sat - sat_df), wp + 0.005)
    lam = (math.log(fc_df) - math.log(wp)) / (math.log(1500) - math.log(33))
    ks = 1930 * max(sat_df - fc_df, 0.0) ** (3 - lam)
    return {"fc": float(fc_df), "wp": float(wp), "sat": float(sat_df), "ks_mm_h": float(ks),
            "bulk_density": float(rho_df)}


def saxton_rawls(sand: float, clay: float, om: float, df: float = 1.0) -> tuple[float, float]:
    """Return (theta_FC at -33 kPa, theta_WP at -1500 kPa) [m3/m3]; df = density factor (see saxton_rawls_props)."""
    p = saxton_rawls_props(sand, clay, om, df)
    return p["fc"], p["wp"]


# ---------- soil compaction ("twardość" gleby) – user input ----------
# Density factor of Saxton & Rawls (2006) for the compaction level declared by the farmer.
DF_COMPACTION = {"none": 1.0, "moderate": 1.1, "strong": 1.2}
COMPACTION_LABEL = {"none": "brak", "moderate": "umiarkowane", "strong": "silne"}
# Runoff: the hydrologic soil group follows the Ksat of the least transmissive layer in 0-50 cm
# (USDA-NRCS NEH-630 ch. 7, 2009: A > 40, B 10-40, C 1-10, D <= 1 um/s; compaction/bulk density is named
# as a factor, and for disturbed soils the group must be re-assessed - 630.0702). With the density factor
# above, Saxton-Rawls gives for the Polish texture range (sand ... heavy loam) a Ks drop of x1.5-3 (DF 1.1)
# and x2.4-20 (DF 1.2); one HSG class spans a factor of 4 (B) to 10 (C) in Ksat -> about half / one group.
HSG_SHIFT = {"none": 0.0, "moderate": 0.5, "strong": 1.0}
# Root stress threshold (approximation): compacted soil narrows the least limiting water range – roots are
# limited by penetration resistance (~2 MPa) before the wilting point (da Silva, Kay & Perfect 1994,
# SSSAJ 58:1775) -> depletion fraction p of FAO-56 lowered by a fixed amount.
P_REDUCTION = {"none": 0.0, "moderate": 0.05, "strong": 0.10}
# Default texture for the compaction effect when SoilGrids is unavailable (approximation, light loam).
_DEFAULT_TEXTURE = (0.55, 0.15, 2.0)


def layer_df(df: float, top_cm: float, bottom_cm: float) -> float:
    """Depth reach of compaction (approximation): plough layer 0-30 cm full effect, the layer below
    (plough pan / upper subsoil, SoilGrids 30-60 cm) half of it, deeper soil unaffected."""
    if bottom_cm <= 30:
        return df
    if top_cm < 60:
        return 1 + (df - 1) / 2
    return 1.0


def hsg_shifted(hsg: str, shift: float) -> str:
    """Hydrologic soil group label after shifting by `shift` groups towards D (e.g. B + 0.5 -> 'B/C')."""
    order = "ABCD"
    out = []
    for g in hsg.split("/"):
        if g not in order:
            continue
        x = min(order.index(g) + shift, 3)
        for k in sorted({int(math.floor(x)), int(math.ceil(x))}):
            if order[k] not in out:
                out.append(order[k])
    return "/".join(sorted(out, key=order.index)) or hsg


# ---------- soil valuation class (klasa bonitacyjna) from EGiB ----------
# Position of the class within the WOD range of the IUNG category: 2 = upper third, 1 = middle third,
# 0 = lower third (heuristic). Arable land (R): I-IIIa upper, IIIb-IVa middle, IVb-VIz lower; legacy undivided
# III / IV in between. Grassland (Ł, Ps; classes I-VI without a/b): I-II upper, III upper-middle, IV middle,
# V-VI lower (grassland classes also reflect excess water, so this is coarser).
CLASS_LEVEL_ARABLE = {"I": 2.0, "II": 2.0, "IIIa": 2.0, "III": 1.5, "IIIb": 1.0, "IVa": 1.0, "IV": 0.5,
                      "IVb": 0.0, "V": 0.0, "VI": 0.0, "VIz": 0.0}
CLASS_LEVEL_GRASS = {"I": 2.0, "II": 2.0, "III": 1.5, "IV": 1.0, "V": 0.0, "VI": 0.0}


def class_level(code: str) -> float | None:
    """'RIVb' -> 0.0, 'PsIII' -> 1.5 ... (None for codes without a soil class)."""
    for kind in ("Ps", "Ł", "R"):
        if code.startswith(kind):
            cls = code[len(kind):]
            table = CLASS_LEVEL_ARABLE if kind == "R" else CLASS_LEVEL_GRASS
            return table.get(cls, CLASS_LEVEL_ARABLE.get(cls))
    return None


def retention_label(level: float) -> str:
    """Plain-language position within the IUNG range for a (mean) class level 0-2."""
    if level >= 1.75:
        return "wyższa retencja"
    if level >= 1.25:
        return "średnia do wyższej retencji"
    if level >= 0.75:
        return "średnia retencja"
    if level >= 0.25:
        return "niższa do średniej retencji"
    return "niższa retencja"


def class_subrange(lo: float, hi: float, level: float) -> tuple[float, float]:
    """Third of the IUNG WOD range [lo, hi] that corresponds to the (mean) class level 0-2."""
    w = (hi - lo) / 3
    return lo + level * w, lo + (level + 1) * w


def _layer(a, b, sand, clay, soc_pct, df):
    p = saxton_rawls_props(sand, clay, soc_pct * 1.724, layer_df(df, a, b))
    return {"top_cm": a, "bottom_cm": b, "sand_pct": round(sand * 100, 1), "clay_pct": round(clay * 100, 1),
            "soc_pct": round(soc_pct, 2), "fc": round(p["fc"], 3), "wp": round(p["wp"], 3),
            "awc_mm_per_m": round((p["fc"] - p["wp"]) * 1000, 1), "ks_mm_h": round(p["ks_mm_h"], 1),
            "bulk_density": round(p["bulk_density"], 2)}


def build_profile(sg: dict | None, iung: dict | None, soil_classes: dict | None = None,
                  compaction: str = "none") -> dict:
    """Fuse SoilGrids profile with the IUNG category; returns per-layer AWC and helper values.

    Hierarchy of constraints on the total available water of 0-100 cm (TAW):
      1. SoilGrids 1 km texture + Saxton-Rawls gives the vertical shape and a first estimate,
      2. the IUNG drought-susceptibility category (1:25 000 soil-agricultural map) constrains it to the
         published WOD range of the category,
      3. the EGiB soil valuation class(es) of the parcel (`soil_classes`: {'RIVb': share, ...}) narrow it to
         the upper / middle / lower third of that range (heuristic: I-IIIa upper, IIIb-IVa middle, IVb-VI
         lower – light soils store several times less water than loams and clays, IUNG-PIB poradnik retencji
         2021; across the IUNG categories the WOD midpoints differ 2.3x, 99 vs 231 mm). The class only refines
         the value within the IUNG range: a SoilGrids value already in the class third is kept unchanged.
    Compaction (`compaction` = none | moderate | strong) is applied afterwards as a relative change of each
    layer's available water from the Saxton-Rawls density factor (DF 1.0 / 1.1 / 1.2; see layer_df), so the
    IUNG/EGiB constraint describes the soil in its normal state and compaction lowers it.
    """
    layers = []
    notes = []
    df = DF_COMPACTION.get(compaction, 1.0)
    if sg and all(sg.get(k) for k in ("sand", "clay", "soc")):
        for i, (a, b) in enumerate(SG_DEPTHS):
            sand = (sg["sand"][i]["mean"] or 0) / 100
            clay = (sg["clay"][i]["mean"] or 0) / 100
            soc_pct = (sg["soc"][i]["mean"] or 0) / 10  # g/kg -> %
            L = _layer(a, b, sand, clay, soc_pct, 1.0)
            if df != 1.0:
                Lc = _layer(a, b, sand, clay, soc_pct, df)
                L["compaction_factor"] = Lc["awc_mm_per_m"] / max(L["awc_mm_per_m"], 1e-6)
                L["ks_mm_h_uncompacted"] = L["ks_mm_h"]
                L.update({k: Lc[k] for k in ("fc", "ks_mm_h", "bulk_density")})
            layers.append(L)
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
    lo = hi = label = None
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

    # ---- EGiB soil valuation class -> refinement within the IUNG range ----
    lv = {c: (class_level(c), s) for c, s in (soil_classes or {}).items()}
    lv = {c: (v, s) for c, (v, s) in lv.items() if v is not None and s > 0}
    bon = None
    if lv:
        tot = sum(s for _, s in lv.values())
        level = sum(v * s for v, s in lv.values()) / tot
        names = ", ".join(sorted(lv, key=lambda c: -lv[c][1]))
        bon = {"classes": {c: round(s / tot, 2) for c, (_, s) in lv.items()}, "level": round(level, 2),
               "retention_label": retention_label(level), "applied": False, "shift_mm": 0.0,
               "source": "EGiB – kontury klasyfikacyjne (KIEG GUGiK)"}
        if lo is not None:
            s_lo, s_hi = class_subrange(lo, hi, level)
            # without SoilGrids there is no independent estimate -> centre of the class third
            base = None if taw_sg_100 is None else (target if target is not None else taw_sg_100)
            new = (s_lo + s_hi) / 2 if base is None else min(max(base, s_lo), s_hi)
            bon.update(subrange_mm=[round(s_lo), round(s_hi)], iung_range_mm=[round(lo), round(hi)],
                       applied=True, shift_mm=round(new - base, 0) if base is not None else None)
            if base is None:
                notes.append(f"Bez danych SoilGrids retencję przyjęto ze środka przedziału klasy bonitacyjnej "
                             f"({names}: {s_lo:.0f}–{s_hi:.0f} mm w granicach {label}).")
            elif abs(new - base) >= 0.5:
                notes.append(
                    f"Klasa bonitacyjna z ewidencji gruntów ({names}, {retention_label(level)}) doprecyzowała "
                    f"retencję w granicach {label} ({lo:.0f}–{hi:.0f} mm): {base:.0f} → {new:.0f} mm/1 m "
                    f"(przedział dla tej klasy {s_lo:.0f}–{s_hi:.0f} mm; heurystyka – klasa nie zastępuje mapy IUNG).")
            elif base is not None:
                notes.append(f"Retencja {base:.0f} mm/1 m jest zgodna z klasą bonitacyjną z ewidencji gruntów "
                             f"({names}: przedział {s_lo:.0f}–{s_hi:.0f} mm w granicach {label}).")
            target = new
        else:
            notes.append(f"Klasa bonitacyjna ({names}) nie została użyta – brak kategorii IUNG, w której granicach "
                         "można by ją zastosować.")
    if not layers:
        base = target or 150.0
        sand0, clay0, om0 = _DEFAULT_TEXTURE
        L0 = _layer(0, 5, sand0, clay0, om0, 1.0)
        layers = []
        for a, b in SG_DEPTHS:
            L = {"top_cm": a, "bottom_cm": b, "awc_mm_per_m": base, "fc": None, "wp": None,
                 "sand_pct": None, "clay_pct": None, "soc_pct": None, "ks_mm_h": L0["ks_mm_h"]}
            if df != 1.0:
                Lc = _layer(a, b, sand0, clay0, om0, df)
                L.update(compaction_factor=Lc["awc_mm_per_m"] / L0["awc_mm_per_m"], ks_mm_h_uncompacted=L0["ks_mm_h"],
                         ks_mm_h=Lc["ks_mm_h"])
            layers.append(L)
        taw_sg_100 = base
        if df != 1.0:
            notes.append("Wpływ zagęszczenia oszacowano dla uziarnienia typowego gliny lekkiej (brak SoilGrids) – "
                         "przybliżenie.")
    if target and taw_sg_100:
        f = target / taw_sg_100
        for L in layers:
            L["awc_mm_per_m"] = round(L["awc_mm_per_m"] * f, 1)
    taw100_normal = taw_to(100, layers)
    comp = {"level": compaction if compaction in DF_COMPACTION else "none",
            "label": COMPACTION_LABEL.get(compaction, "brak"), "df": df,
            "hsg_shift": HSG_SHIFT.get(compaction, 0.0), "p_reduction": P_REDUCTION.get(compaction, 0.0)}
    ks_top = [L["ks_mm_h"] for L in layers if L.get("ks_mm_h") is not None and L["top_cm"] < 50]
    if df != 1.0:
        for L in layers:
            L["awc_mm_per_m"] = round(L["awc_mm_per_m"] * L.get("compaction_factor", 1.0), 1)
            L.pop("compaction_factor", None)
        taw100c = taw_to(100, layers)
        ks0 = [L.get("ks_mm_h_uncompacted", L["ks_mm_h"]) for L in layers
               if L.get("ks_mm_h") is not None and L["top_cm"] < 50]
        comp.update(taw_100cm_uncompacted_mm=round(taw100_normal, 0), taw_100cm_loss_mm=round(taw100_normal - taw100c, 0),
                    taw_100cm_loss_pct=round(100 * (1 - taw100c / max(taw100_normal, 1e-6)), 0),
                    ks_0_50cm_mm_h_uncompacted=round(min(ks0), 1) if ks0 else None,
                    hsg_uncompacted=HSG.get(cat, "B"), hsg=hsg_shifted(HSG.get(cat, "B"), comp["hsg_shift"]),
                    depth_note="warstwa orna 0–30 cm – pełny efekt; 30–60 cm, czyli podeszwa płużna i górna część "
                               "podglebia – połowa efektu; głębiej bez zmian – przybliżenie",
                    method="Saxton & Rawls 2006 – współczynnik gęstości DF (mniejsza polowa pojemność wodna i "
                           "przewodnictwo); grupa hydrologiczna gorsza o "
                           + ("pół grupy" if comp["hsg_shift"] == 0.5 else "jedną grupę")
                           + " (USDA NEH-630 rozdz. 7); próg stresu p obniżony o "
                           + f"{comp['p_reduction']:.2f}".replace(".", ",") + " (koncepcja LLWR – przybliżenie)")
    comp["ks_0_50cm_mm_h"] = round(min(ks_top), 1) if ks_top else None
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
        "hsg_effective": hsg_shifted(HSG.get(cat, "B"), comp["hsg_shift"]),
        "compaction": comp,
        "bonitation": bon,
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
