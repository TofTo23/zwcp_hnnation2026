"""Is the parcel agricultural land?

1. EGiB land-use classes (oznaczenia użytków / konturów klasyfikacyjnych) from the national integration of
   cadastral data – KIEG WMS GetFeatureInfo, layers `uzytki`, `kontury` (GUGiK). Codes follow the EGiB
   regulation: użytki rolne R, S, Ł, Ps, Br, Wsr, W, Lzr; grunty leśne Ls, Lz; zabudowane B, Ba, Bi, Bp, Bz,
   K, dr, Tk, Ti, Tp; pod wodami Wm, Wp, Ws; nieużytki N; tereny różne Tr.
   Several points inside the parcel are queried in parallel (~0.3 s each).
   The contour designations (klasoużytki, e.g. RIVb, PsIII, ŁIV) also give the soil valuation class
   (klasa bonitacyjna) -> `soil_classes` shares, used in soil.build_profile to refine the retention.
2. Fallback when a county does not publish land-use data: IUNG-PIB land-use/soil map (agricultural soil
   categories vs forest, water, built-up, transport) – already used by the analysis.
"""
from __future__ import annotations

import asyncio
import re

from shapely.geometry import Point, shape

from ..cache import cache
from ..http import client
from . import soil

KIEG = "https://integracja.gugik.gov.pl/cgi-bin/KrajowaIntegracjaEwidencjiGruntow"
CODE_RE = re.compile(r"^(Wsr|Lzr|Ps|Br|Ba|Bi|Bp|Bz|Ls|Lz|Tk|Ti|Tp|Tr|Wm|Wp|Ws|dr|R|S|Ł|B|K|N|W)")
GROUP = {
    "R": "rolne", "S": "rolne", "Ł": "rolne", "Ps": "rolne", "Br": "rolne", "Wsr": "rolne", "W": "rolne",
    "Lzr": "rolne", "Ls": "leśne", "Lz": "leśne", "B": "zabudowane", "Ba": "zabudowane", "Bi": "zabudowane",
    "Bp": "zabudowane", "Bz": "zabudowane", "K": "zabudowane", "dr": "zabudowane", "Tk": "zabudowane",
    "Ti": "zabudowane", "Tp": "zabudowane", "Wm": "wody", "Wp": "wody", "Ws": "wody", "N": "nieużytki",
    "Tr": "tereny różne",
}
NAMES = {
    "R": "grunty orne", "S": "sady", "Ł": "łąki trwałe", "Ps": "pastwiska trwałe", "Br": "grunty rolne zabudowane",
    "Wsr": "grunty pod stawami", "W": "grunty pod rowami", "Lzr": "zadrzewienia na użytkach rolnych",
    "Ls": "lasy", "Lz": "grunty zadrzewione", "B": "tereny mieszkaniowe", "Ba": "tereny przemysłowe",
    "Bi": "inne tereny zabudowane", "Bp": "zurbanizowane niezabudowane", "Bz": "tereny rekreacyjne",
    "K": "użytki kopalne", "dr": "drogi", "Tk": "tereny kolejowe", "Ti": "inne tereny komunikacyjne",
    "Tp": "grunty pod drogami publicznymi", "Wm": "wody morskie", "Wp": "wody płynące", "Ws": "wody stojące",
    "N": "nieużytki", "Tr": "tereny różne",
}
IUNG_GROUP = {1: "rolne", 2: "rolne", 3: "rolne", 4: "rolne", 5: "rolne", 11: "leśne", 12: "wody",
              13: "zabudowane", 14: "zabudowane"}
ATTR_RE = re.compile(r'<Attribute Name="Oznaczenie (?:użytku|konturu)">(.*?)</Attribute>', re.S)
# Klasoużytek = land-use symbol + soil valuation class (Rozporządzenie RM z 12.09.2012 w sprawie gleboznawczej
# klasyfikacji gruntów, Dz.U. 2012 poz. 1246): arable land R I, II, IIIa, IIIb, IVa, IVb, V, VI, VIz; permanent
# meadows Ł and pastures Ps I-VI. Compound symbols carry the class of the soil underneath, e.g. S-RIIIa
# (orchard on arable class IIIa), Br-RIVa, Lzr-PsV, W-ŁIV, Wsr-RV; prefix E- = ecological land. Undivided
# III / IV occur in older classifications. Forest classes (LsIII ...) are not used.
CLASS_RE = re.compile(r"^(?:[A-Za-zŁł]{1,3}-)?(R|Ps|Ł)(VI[zZ]?|V|IV[abAB]?|III[abAB]?|II|I)$")
CLASS_NAMES_ARABLE = {
    "I": "gleby orne najlepsze", "II": "gleby orne bardzo dobre", "IIIa": "gleby orne dobre",
    "IIIb": "gleby orne średnio dobre", "IVa": "gleby orne średniej jakości, lepsze",
    "IVb": "gleby orne średniej jakości, gorsze", "V": "gleby orne słabe", "VI": "gleby orne najsłabsze",
    "VIz": "gleby orne najsłabsze, trwale za suche lub za mokre",
    "III": "gleby orne dobre / średnio dobre (klasa III bez podziału)",
    "IV": "gleby orne średniej jakości (klasa IV bez podziału)",
}
CLASS_NAMES_GRASS = {"I": "gleby najlepsze", "II": "gleby bardzo dobre", "III": "gleby dobre",
                     "IV": "gleby średniej jakości", "V": "gleby słabe", "VI": "gleby najsłabsze"}
GRASS_KIND = {"Ł": "łąka trwała", "Ps": "pastwisko trwałe"}


def _tokens(text: str):
    for raw in ATTR_RE.findall(text):
        for tok in re.split(r"[,;\s]+", raw.strip()):
            tok = tok.strip()
            if tok:
                yield tok[2:] if tok.startswith("E-") else tok  # ecological land prefix


def parse_codes(text: str) -> list[str]:
    codes = []
    for tok in _tokens(text):
        m = CODE_RE.match(tok)
        if m:
            codes.append(m.group(1))
    return codes


def parse_soil_classes(text: str) -> list[str]:
    """Klasoużytki with a soil valuation class, normalised: 'S-RIIIa' -> 'RIIIa', 'E-PsIV' -> 'PsIV'."""
    out = []
    for tok in _tokens(text):
        m = CLASS_RE.match(tok)
        if m:
            cls = m.group(2)
            cls = cls[:-1] + cls[-1].lower() if cls[-1] in "abzABZ" else cls
            out.append(m.group(1) + cls)
    return out


def describe_soil_class(code: str) -> str:
    """'RIVb' -> 'IVb – gleby orne średniej jakości, gorsze'; 'ŁIII' -> 'III – łąka trwała, gleby dobre'."""
    for kind in ("Ps", "Ł", "R"):
        if code.startswith(kind):
            cls = code[len(kind):]
            if kind == "R":
                return f"{cls} – {CLASS_NAMES_ARABLE.get(cls, 'grunty orne')}"
            return f"{cls} – {GRASS_KIND[kind]}, {CLASS_NAMES_GRASS.get(cls, CLASS_NAMES_ARABLE.get(cls, ''))}"
    return code


def summarize_soil_classes(per_point: list[list[str]]) -> dict:
    """Shares of soil valuation classes over the sampling points.

    Each point contributes weight 1 split equally among the distinct classes it returned. KIEG publishes
    the contour list of the whole parcel (e.g. 'N,RIIIa,RIVa') without contour areas, so for most counties
    this means equal shares of the listed classes; where a county returns the contour at the point, the
    shares approximate the area.
    """
    w: dict[str, float] = {}
    n = 0
    for codes in per_point:
        uniq = list(dict.fromkeys(codes))
        if not uniq:
            continue
        n += 1
        for c in uniq:
            w[c] = w.get(c, 0.0) + 1.0 / len(uniq)
    if not w:
        return {"soil_classes": {}, "dominant_soil_class": None}
    shares = {c: round(v / n, 3) for c, v in sorted(w.items(), key=lambda x: -x[1])}
    dom = next(iter(shares))
    level = sum((soil.class_level(c) or 0) * s for c, s in shares.items()) / sum(shares.values())
    return {
        "soil_classes": shares,
        "dominant_soil_class": dom,
        "dominant_soil_class_label": describe_soil_class(dom),
        "soil_class_retention": soil.retention_label(level),
        "soil_class_text": "; ".join(f"{c} ({describe_soil_class(c).split(' – ', 1)[1]}, "
                                     f"{soil.retention_label(soil.class_level(c))})" for c in shares),
        "soil_class_equal_shares": len({round(s, 3) for s in shares.values()}) == 1 and len(shares) > 1,
        "soil_class_source": "EGiB – oznaczenia konturów klasyfikacyjnych (KIEG GUGiK)",
    }


def sample_points(geom: dict, n: int = 3) -> list[tuple[float, float]]:
    g = shape(geom)
    pts = [g.representative_point()]
    minx, miny, maxx, maxy = g.bounds
    # deterministic grid sampling inside the polygon
    for fx, fy in ((0.25, 0.25), (0.75, 0.75), (0.25, 0.75), (0.75, 0.25), (0.5, 0.5), (0.5, 0.2), (0.5, 0.8)):
        if len(pts) >= n:
            break
        p = Point(minx + fx * (maxx - minx), miny + fy * (maxy - miny))
        if g.contains(p):
            pts.append(p)
    return [(p.x, p.y) for p in pts]


async def _egib_point(lon: float, lat: float) -> tuple[list[str], list[str]]:
    """(land-use codes, klasoużytki with soil valuation class) at a point."""
    d = 0.0005
    params = {
        "SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetFeatureInfo", "LAYERS": "uzytki,kontury",
        "QUERY_LAYERS": "uzytki,kontury", "SRS": "EPSG:4326", "BBOX": f"{lon - d},{lat - d},{lon + d},{lat + d}",
        "WIDTH": 101, "HEIGHT": 101, "X": 50, "Y": 50, "INFO_FORMAT": "text/xml", "FEATURE_COUNT": 5,
    }
    r = await client().get(KIEG, params=params, timeout=4)
    r.raise_for_status()
    return parse_codes(r.text), parse_soil_classes(r.text)


async def classify(parcel: dict) -> dict:
    key = cache.key("landuse-v3", parcel["id"])
    hit = cache.get(key)
    if hit is not None:
        return hit
    pts = sample_points(parcel["geometry"])
    egib_task = asyncio.gather(*[_egib_point(x, y) for x, y in pts], return_exceptions=True)
    iung_task = soil.iung_categories(parcel["geometry"])
    egib_res, iung = await asyncio.gather(egib_task, asyncio.wait_for(iung_task, 15), return_exceptions=True)
    codes = []
    classes_pp = []
    if not isinstance(egib_res, Exception):
        for r in egib_res:
            if not isinstance(r, Exception):
                codes.extend(r[0])
                classes_pp.append(r[1])
    out = {"is_agricultural": None, "source": None, "codes": sorted(set(codes)), "label": None, "detail": None,
           **summarize_soil_classes(classes_pp)}
    if codes:
        groups = [GROUP[c] for c in codes]
        agri = groups.count("rolne") / len(groups)
        named = sorted({NAMES[c] for c in codes})
        out.update(source="EGiB – użytki gruntowe (GUGiK, KIEG)", share_agricultural=round(agri, 2),
                   label=", ".join(named))
        if agri >= 0.5:
            out["is_agricultural"] = True
        else:
            dom = max(set(groups) - {"rolne"} or {"zabudowane"}, key=groups.count)
            out["is_agricultural"] = False
            out["detail"] = f"w ewidencji gruntów działka to głównie: {dom} ({', '.join(named)})"
    elif not isinstance(iung, Exception) and iung and iung.get("parcel_shares"):
        shares = {int(k): v for k, v in iung["parcel_shares"].items()}
        g = {}
        for k, v in shares.items():
            grp = IUNG_GROUP.get(k, "inne")
            g[grp] = g.get(grp, 0) + v
        agri = g.get("rolne", 0.0)
        out.update(source="mapa użytkowania i gleb IUNG-PIB (powiat nie publikuje użytków EGiB)",
                   share_agricultural=round(agri, 2),
                   label=", ".join(f"{k} {v * 100:.0f}%" for k, v in sorted(g.items(), key=lambda x: -x[1])))
        if agri >= 0.5:
            out["is_agricultural"] = True
        elif agri < 0.3:
            dom = max((k for k in g if k != "rolne"), key=g.get, default="zabudowane")
            out["is_agricultural"] = False
            out["detail"] = f"na mapie użytkowania działka to głównie: {dom} ({out['label']})"
    if out["is_agricultural"] is None:
        out["detail"] = "nie udało się jednoznacznie ustalić użytku – analiza możliwa, sprawdź czy to grunt rolny"
    if not isinstance(iung, Exception) and iung and iung.get("context_1km"):
        # organic (peat/muck) soils, waters, forest within 1 km – shown on the parcel card (neighbourhood)
        out["context_1km"] = iung["context_1km"]
    cache.set(key, out, ttl=30 * 86400)
    return out


# ---------------------------------------------------------------------------------------------------------------
# Neighbourhood of the parcel: objects valuable for water retention that the farmer should protect
# ---------------------------------------------------------------------------------------------------------------
TUZ = {"Ł": "łąki trwałe", "Ps": "pastwiska trwałe"}
WATERS = {"Ws": "wody stojące (oczka, stawy, jeziora)", "Wp": "wody płynące (cieki)", "W": "rowy melioracyjne",
          "Wsr": "stawy (grunty pod stawami)"}
DIRS = ["północ", "północny wschód", "wschód", "południowy wschód", "południe", "południowy zachód", "zachód",
        "północny zachód"]
_nb_inflight: dict[str, asyncio.Task] = {}


def ring_points(geom: dict, dist_m: float = 50.0, n: int = 8) -> list[tuple[float, float, str]]:
    """n points on a ring `dist_m` outside the parcel boundary (EPSG:2180), with the compass direction from
    the parcel centre."""
    import math

    from pyproj import Transformer
    from shapely.ops import transform as shp_transform

    to2180 = Transformer.from_crs(4326, 2180, always_xy=True).transform
    to4326 = Transformer.from_crs(2180, 4326, always_xy=True).transform
    g = shp_transform(to2180, shape(geom))
    ring = g.buffer(dist_m).exterior
    c = g.centroid
    out = []
    for k in range(n):
        p = ring.interpolate(k / n, normalized=True)
        az = (math.degrees(math.atan2(p.x - c.x, p.y - c.y)) + 360) % 360  # 0 = north, clockwise
        lon, lat = to4326(p.x, p.y)
        out.append((lon, lat, DIRS[int(((az + 22.5) % 360) // 45)]))
    return out


async def _neighborhood(parcel: dict) -> dict:
    pts = ring_points(parcel["geometry"])
    res = await asyncio.gather(*[_egib_point(x, y) for x, y, _ in pts], return_exceptions=True)
    tuz, waters, ok = {}, {}, 0
    for (_, _, d), r in zip(pts, res):
        if isinstance(r, Exception):
            continue
        ok += 1
        for code in r[0]:
            if code in TUZ:
                tuz.setdefault(TUZ[code], set()).add(d)
            if code in WATERS:
                waters.setdefault(WATERS[code], set()).add(d)
    return {
        "sampled_points": ok, "ring_m": 50,
        "tuz": [{"kind": k, "directions": sorted(v, key=DIRS.index)} for k, v in tuz.items()],
        "waters": [{"kind": k, "directions": sorted(v, key=DIRS.index)} for k, v in waters.items()],
        "source": "EGiB – użytki gruntowe wokół działki (KIEG GUGiK), 8 punktów ok. 50 m od granicy",
    }


async def neighborhood(parcel: dict) -> dict:
    """Permanent grassland (TUZ), waters and ditches just outside the parcel (EGiB). Concurrent calls for the
    same parcel share one request set."""
    key = cache.key("neighbors-v1", parcel["id"])
    hit = cache.get(key)
    if hit is not None:
        return hit
    task = _nb_inflight.get(parcel["id"])
    if task is None or task.done():
        task = asyncio.ensure_future(_neighborhood(parcel))
        _nb_inflight[parcel["id"]] = task
    out = await asyncio.shield(task)
    if out["sampled_points"]:
        cache.set(key, out, ttl=30 * 86400)
    return out
