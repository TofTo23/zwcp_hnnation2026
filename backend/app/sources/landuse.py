"""Is the parcel agricultural land?

1. EGiB land-use classes (oznaczenia użytków / konturów klasyfikacyjnych) from the national integration of
   cadastral data – KIEG WMS GetFeatureInfo, layers `uzytki`, `kontury` (GUGiK). Codes follow the EGiB
   regulation: użytki rolne R, S, Ł, Ps, Br, Wsr, W, Lzr; grunty leśne Ls, Lz; zabudowane B, Ba, Bi, Bp, Bz,
   K, dr, Tk, Ti, Tp; pod wodami Wm, Wp, Ws; nieużytki N; tereny różne Tr.
   Several points inside the parcel are queried in parallel (~0.3 s each).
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


def parse_codes(text: str) -> list[str]:
    codes = []
    for raw in ATTR_RE.findall(text):
        for tok in re.split(r"[,;\s]+", raw.strip()):
            tok = tok.strip()
            if not tok:
                continue
            tok = tok[2:] if tok.startswith("E-") else tok  # ecological land prefix
            m = CODE_RE.match(tok)
            if m:
                codes.append(m.group(1))
    return codes


def sample_points(geom: dict, n: int = 5) -> list[tuple[float, float]]:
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


async def _egib_point(lon: float, lat: float) -> list[str]:
    d = 0.0005
    params = {
        "SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetFeatureInfo", "LAYERS": "uzytki,kontury",
        "QUERY_LAYERS": "uzytki,kontury", "SRS": "EPSG:4326", "BBOX": f"{lon - d},{lat - d},{lon + d},{lat + d}",
        "WIDTH": 101, "HEIGHT": 101, "X": 50, "Y": 50, "INFO_FORMAT": "text/xml", "FEATURE_COUNT": 5,
    }
    r = await client().get(KIEG, params=params, timeout=6)
    r.raise_for_status()
    return parse_codes(r.text)


async def classify(parcel: dict) -> dict:
    key = cache.key("landuse-v1", parcel["id"])
    hit = cache.get(key)
    if hit is not None:
        return hit
    pts = sample_points(parcel["geometry"])
    egib_task = asyncio.gather(*[_egib_point(x, y) for x, y in pts], return_exceptions=True)
    iung_task = soil.iung_categories(parcel["geometry"])
    egib_res, iung = await asyncio.gather(egib_task, asyncio.wait_for(iung_task, 15), return_exceptions=True)
    codes = []
    if not isinstance(egib_res, Exception):
        for r in egib_res:
            if not isinstance(r, Exception):
                codes.extend(r)
    out = {"is_agricultural": None, "source": None, "codes": sorted(set(codes)), "label": None, "detail": None}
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
    cache.set(key, out, ttl=30 * 86400)
    return out
