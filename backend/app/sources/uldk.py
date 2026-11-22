"""ULDK GUGiK – Usługa Lokalizacji Działek Katastralnych (https://uldk.gugik.gov.pl/opis.html).

Free public service of the Head Office of Geodesy and Cartography; parcel identifiers and geometries
come from the national cadastre (EGiB) via the national integration of land registry data.
"""
from __future__ import annotations

import re

from pyproj import Transformer
from shapely import wkt
from shapely.geometry import mapping
from shapely.ops import transform

from ..cache import cache
from ..http import client

ULDK = "https://uldk.gugik.gov.pl/"
FIELDS = "id,voivodeship,county,commune,region,parcel,geom_wkt"
_to2180 = Transformer.from_crs(4326, 2180, always_xy=True).transform

# full parcel id: TERYT (6 digits) _ type . obręb(4) . number (e.g. 141201_1.0001.6509 or 040301_2.0010.273/12)
PARCEL_ID_RE = re.compile(r"^\d{6}_\d\.\d{4}(\.AR_\d+)?\.[0-9A-Za-z/\-]+$")


class ParcelNotFound(Exception):
    pass


class ServiceBlocked(Exception):
    """GUGiK redirected the request to its abuse page – a temporary block of this client's IP address."""


def _parse_rows(text: str) -> list[dict]:
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    if not lines or lines[0].startswith("-1"):
        raise ParcelNotFound(lines[0][3:].strip() if lines else "brak odpowiedzi")
    out = []
    for ln in lines[1:]:
        parts = ln.split("|")
        if len(parts) < 7:
            continue
        pid, woj, pow_, gmina, obreb, nr, geom = parts[:7]
        out.append({"id": pid, "voivodeship": woj, "county": pow_, "commune": gmina, "region": obreb,
                    "parcel": nr, "wkt": geom.split(";", 1)[-1]})
    if not out:
        raise ParcelNotFound("brak wyników")
    return out


def _enrich(p: dict) -> dict:
    geom = wkt.loads(p.pop("wkt"))
    g2180 = transform(_to2180, geom)
    c = geom.representative_point()
    p.update(
        geometry=mapping(geom),
        area_ha=round(g2180.area / 10_000, 4),
        centroid=[round(c.x, 6), round(c.y, 6)],
        bbox=[round(v, 6) for v in geom.bounds],
    )
    return p


async def _query(params: dict) -> list[dict]:
    key = cache.key("uldk", params)
    hit = cache.get(key)
    if hit is not None:
        return hit
    r = await client().get(ULDK, params=params, timeout=15)
    r.raise_for_status()
    # GUGiK anti-abuse: a blocked client is redirected to /resp/… with a dummy answer (not "parcel not found")
    if "/resp/" in str(r.url):
        raise ServiceBlocked("usługa GUGiK czasowo blokuje zapytania z tego adresu IP")
    rows = [_enrich(p) for p in _parse_rows(r.text)]
    cache.set(key, rows, ttl=30 * 86400)
    return rows


async def by_id(parcel_id: str) -> dict:
    return (await _query({"request": "GetParcelById", "id": parcel_id, "result": FIELDS, "srid": "4326"}))[0]


async def by_point(lon: float, lat: float) -> dict:
    return (await _query({"request": "GetParcelByXY", "xy": f"{lon},{lat},4326", "result": FIELDS,
                          "srid": "4326"}))[0]


async def search(text: str) -> list[dict]:
    """Full identifier or 'obręb numer' / 'gmina obręb numer' (as accepted by GetParcelByIdOrNr)."""
    text = text.strip()
    if PARCEL_ID_RE.match(text):
        return [await by_id(text)]
    rows = await _query({"request": "GetParcelByIdOrNr", "id": text, "result": FIELDS, "srid": "4326"})
    return rows[:20]
