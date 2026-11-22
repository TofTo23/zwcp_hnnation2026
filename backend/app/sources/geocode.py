"""Address / place search for the map ("Wpisz adres") – OpenStreetMap Nominatim, limited to Poland.

Only the text typed by the farmer is sent (no parcel or personal data). Nominatim usage policy: max. 1 request
per second with an identifying User-Agent – requests are serialised and results cached for 30 days; Photon
(komoot, also OSM data) is the fallback when Nominatim does not answer.
"""
from __future__ import annotations

import asyncio
import time

from ..cache import cache
from ..http import client

NOMINATIM = "https://nominatim.openstreetmap.org/search"
PHOTON = "https://photon.komoot.io/api/"
PL_VIEWBOX = "13.9,55.0,24.3,48.9"  # lon_min, lat_max, lon_max, lat_min
_lock = asyncio.Lock()
_last = 0.0


def _bbox(b):
    """[south, west, north, east] floats or None."""
    try:
        return [float(b[0]), float(b[2]), float(b[1]), float(b[3])]
    except (TypeError, ValueError, IndexError):
        return None


async def _nominatim(q: str) -> list[dict]:
    global _last
    async with _lock:
        wait = 1.05 - (time.monotonic() - _last)
        if wait > 0:
            await asyncio.sleep(wait)
        _last = time.monotonic()
        r = await client().get(NOMINATIM, params={
            "q": q, "format": "jsonv2", "countrycodes": "pl", "limit": 5, "accept-language": "pl",
            "viewbox": PL_VIEWBOX, "bounded": 1}, timeout=12)
    r.raise_for_status()
    out = []
    for x in r.json():
        out.append({"label": x.get("display_name", ""), "lat": float(x["lat"]), "lon": float(x["lon"]),
                    "bbox": _bbox(x.get("boundingbox")), "kind": x.get("addresstype") or x.get("type")})
    return out


async def _photon(q: str) -> list[dict]:
    r = await client().get(PHOTON, params={"q": q, "limit": 5, "bbox": "13.9,48.9,24.3,55.0"}, timeout=12)
    r.raise_for_status()
    out = []
    for f in r.json().get("features", []):
        p = f.get("properties", {})
        if p.get("countrycode") not in (None, "PL"):
            continue
        lon, lat = f["geometry"]["coordinates"]
        ext = p.get("extent")  # [west, north, east, south]
        parts = [p.get("name"), p.get("street"), p.get("housenumber"), p.get("city") or p.get("district"),
                 p.get("county"), p.get("state")]
        out.append({"label": ", ".join(dict.fromkeys(x for x in parts if x)), "lat": lat, "lon": lon,
                    "bbox": [ext[3], ext[0], ext[1], ext[2]] if ext and len(ext) == 4 else None,
                    "kind": p.get("type")})
    return out


async def search(q: str) -> list[dict]:
    q = " ".join(q.split())
    key = f"geocode-v1:{q.lower()}"
    hit = cache.get(key)
    if hit is not None:
        return hit
    try:
        res = await _nominatim(q)
    except Exception:  # noqa: BLE001 – fall back to Photon
        res = await _photon(q)
    cache.set(key, res, 30 * 86400)
    return res
