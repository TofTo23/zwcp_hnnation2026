"""IMGW-PIB public data (https://danepubliczne.imgw.pl).

* Archive (pre-downloaded with scripts/fetch_imgw_archive.py): daily precipitation (synop + klimat + opad
  networks), temperature and station ET0 (FAO-56 PM) – interpolated to the parcel with inverse distance
  weighting (IDW, power 2).
* Live API (fetched on request, cached 15-30 min): synoptic observations, hydrological gauges,
  hydrological warnings (incl. "susza hydrologiczna") and meteorological warnings.
"""
from __future__ import annotations

import datetime as dt
import json
from functools import lru_cache

import numpy as np

from ..cache import cache
from ..config import settings
from ..http import client

API = "https://danepubliczne.imgw.pl/api/data/"


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


class Archive:
    def __init__(self):
        path = settings.data_dir / "imgw" / "imgw_daily.npz"
        self.available = path.exists()
        if not self.available:
            return
        z = np.load(path, allow_pickle=False)
        self.d = {k: z[k] for k in z.files}
        self.start = dt.date.fromordinal(int(self.d["dates"][0]))
        self.ndays = len(self.d["dates"])
        meta_path = settings.data_dir / "imgw" / "meta.json"
        self.meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

    @property
    def end(self) -> dt.date:
        return self.start + dt.timedelta(days=self.ndays - 1)

    def _idw(self, prefix: str, var: str, lat: float, lon: float, i0: int, i1: int, radius_km: float,
             kmax: int, elev: float | None = None, lapse: float = 0.0):
        lats, lons = self.d[f"{prefix}_lat"], self.d[f"{prefix}_lon"]
        dist = haversine_km(lat, lon, lats, lons)
        order = np.argsort(dist)[:kmax]
        order = order[dist[order] <= radius_km]
        n = i1 - i0
        if len(order) == 0 or n <= 0:
            return np.full(n, np.nan), []
        m = self.d[var][i0:i1, order].astype(float)
        if lapse and elev is not None:
            m = m + lapse * (elev - self.d[f"{prefix}_elev"][order][None, :])
        w = 1.0 / np.maximum(dist[order], 1.0) ** 2
        valid = np.isfinite(m)
        ws = (valid * w[None, :]).sum(axis=1)
        val = np.where(ws > 0, np.nansum(np.where(valid, m, 0) * w[None, :], axis=1) / np.where(ws > 0, ws, 1),
                       np.nan)
        used = [
            {"name": str(self.d[f"{prefix}_name"][j]), "code": str(self.d[f"{prefix}_code"][j]),
             "distance_km": round(float(dist[j]), 1), "lat": float(lats[j]), "lon": float(lons[j]),
             "share_days": round(float(valid[:, k].mean()), 2)}
            for k, j in enumerate(order)
        ]
        return val, used

    def series(self, lat: float, lon: float, start: dt.date, end: dt.date, elev: float | None = None) -> dict:
        """Daily series [start, end] (inclusive). Days outside the archive are NaN."""
        n = (end - start).days + 1
        out = {k: np.full(n, np.nan) for k in ("precip", "tmax", "tmin", "et0")}
        stations = {}
        if not self.available:
            return {"data": out, "stations": stations}
        i0 = (start - self.start).days
        i1 = i0 + n
        a0, a1 = max(i0, 0), min(i1, self.ndays)
        if a1 > a0:
            sl = slice(a0 - i0, a1 - i0)
            p, st = self._idw("p", "precip", lat, lon, a0, a1, 30.0, 6)
            if np.isnan(p).mean() > 0.5:  # sparse network – widen search
                p2, st2 = self._idw("p", "precip", lat, lon, a0, a1, 60.0, 4)
                p = np.where(np.isnan(p), p2, p)
                st = st or st2
            out["precip"][sl] = p
            stations["precip"] = st
            tx, st = self._idw("t", "tmax", lat, lon, a0, a1, 80.0, 4, elev, -0.0065)
            tn, _ = self._idw("t", "tmin", lat, lon, a0, a1, 80.0, 4, elev, -0.0065)
            out["tmax"][sl], out["tmin"][sl] = tx, tn
            stations["temperature"] = st
            e, st = self._idw("s", "et0", lat, lon, a0, a1, 150.0, 3)
            out["et0"][sl] = e
            stations["et0"] = st
        return {"data": out, "stations": stations}

    def synop_wmo_coords(self) -> dict[str, tuple[float, float, str]]:
        """Map WMO id (e.g. '12375') -> (lat, lon, name) using 9-digit IMGW codes ('352200375')."""
        res = {}
        if not self.available:
            return res
        for c, la, lo, nm in zip(self.d["s_code"], self.d["s_lat"], self.d["s_lon"], self.d["s_name"]):
            res["12" + str(c)[-3:]] = (float(la), float(lo), str(nm))
        return res


@lru_cache(maxsize=1)
def archive() -> Archive:
    return Archive()


async def _get_json(endpoint: str, ttl: int):
    key = cache.key("imgw-api", endpoint)
    hit = cache.get(key)
    if hit is not None:
        return hit
    r = await client().get(API + endpoint, timeout=15)
    r.raise_for_status()
    data = r.json()
    cache.set(key, data, ttl=ttl)
    return data


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


async def live_synop(lat: float, lon: float) -> dict | None:
    data = await _get_json("synop", 900)
    coords = archive().synop_wmo_coords()
    best = None
    for s in data:
        c = coords.get(s.get("id_stacji"))
        if not c:
            continue
        d = float(haversine_km(lat, lon, c[0], c[1]))
        if best is None or d < best[0]:
            best = (d, s)
    if not best:
        return None
    d, s = best
    return {
        "station": s["stacja"], "distance_km": round(d, 1), "date": s["data_pomiaru"], "hour": s["godzina_pomiaru"],
        "temperature_c": _f(s.get("temperatura")), "humidity_pct": _f(s.get("wilgotnosc_wzgledna")),
        "wind_ms": _f(s.get("predkosc_wiatru")), "precip_mm": _f(s.get("suma_opadu")),
        "pressure_hpa": _f(s.get("cisnienie")),
    }


async def live_hydro(lat: float, lon: float, radius_km: float = 30, k: int = 3) -> list[dict]:
    data = await _get_json("hydro", 1800)
    rows = []
    for s in data:
        la, lo = _f(s.get("lat")), _f(s.get("lon"))
        if la is None or lo is None:
            continue
        d = float(haversine_km(lat, lon, la, lo))
        if d > radius_km:
            continue
        level = _f(s.get("stan_wody"))
        warn = _f(s.get("stan_ostrzegawczy"))
        alarm = _f(s.get("stan_alarmowy"))
        rows.append({
            "station": s.get("stacja"), "river": s.get("rzeka"), "distance_km": round(d, 1), "lat": la, "lon": lo,
            "level_cm": level, "warning_cm": warn, "alarm_cm": alarm,
            "flow_m3s": _f(s.get("przeplyw")), "flow_date": s.get("przeplyw_data"),
            "measured_at": s.get("stan_wody_data_pomiaru"),
            "pct_of_warning": round(100 * level / warn, 0) if level is not None and warn else None,
        })
    rows.sort(key=lambda r: r["distance_km"])
    return rows[:k]


async def hydro_warnings(voivodeship: str) -> list[dict]:
    data = await _get_json("warningshydro", 1800)
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    out = []
    for w in data:
        if (w.get("data_do") or "9999") < now:
            continue
        areas = [a for a in w.get("obszary", []) if (a.get("wojewodztwo") or "").lower() == voivodeship.lower()]
        if not areas:
            continue
        out.append({
            "event": w.get("zdarzenie"), "level": w.get("stopień") or w.get("stopien"), "from": w.get("data_od"),
            "to": w.get("data_do"), "probability": w.get("prawdopodobienstwo"), "office": w.get("biuro"),
            "description": w.get("przebieg"), "areas": [a.get("opis") for a in areas],
        })
    return out


async def meteo_warnings(teryt_powiat: str) -> list[dict]:
    try:
        data = await _get_json("warningsmeteo", 1800)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for w in data:
        if teryt_powiat in (w.get("teryt") or []):
            out.append({"event": w.get("nazwa_zdarzenia"), "level": w.get("stopien"), "from": w.get("obowiazuje_od"),
                        "to": w.get("obowiazuje_do"), "probability": w.get("prawdopodobienstwo"),
                        "content": w.get("tresc")})
    return out


def distance_weighted_note(stations: list[dict]) -> str:
    if not stations:
        return "brak stacji w promieniu wyszukiwania"
    s = stations[0]
    return f"{len(stations)} stacji, najbliższa: {s['name']} ({s['distance_km']} km)"


__all__ = ["archive", "live_synop", "live_hydro", "hydro_warnings", "meteo_warnings", "haversine_km"]
