"""NASA POWER (Prediction Of Worldwide Energy Resources) – daily agroclimatology API, no key required.
https://power.larc.nasa.gov  – MERRA-2 / GEOS based, ~0.5° grid, latency ~2-3 days.

Used for: (1) gap filling of meteorological series where IMGW station data are not yet published,
(2) root-zone soil wetness (GWETROOT) – an independent, model-based soil moisture estimate used for
anomaly assessment and as the target of the neural forecasting model.
"""
from __future__ import annotations

import datetime as dt

import numpy as np

from ..analysis.et0 import et0_penman_monteith
from ..cache import cache
from ..http import client

URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
PARAMS = "PRECTOTCORR,T2M_MAX,T2M_MIN,RH2M,WS2M,ALLSKY_SFC_SW_DWN,GWETROOT,GWETTOP"
FIRST_DAY = dt.date(2004, 1, 1)


async def fetch(lat: float, lon: float, end: dt.date) -> dict:
    """Return dict of numpy arrays for FIRST_DAY..end (NaN = missing) plus 'dates'."""
    glat, glon = round(lat * 4) / 4, round(lon * 4) / 4  # cache on 0.25° cells (native grid is coarser)
    recent = (dt.date.today() - end).days < 10
    key = cache.key("power", glat, glon, end.isoformat())
    hit = cache.get(key)
    if hit is not None:
        return hit
    params = {
        "parameters": PARAMS, "community": "AG", "longitude": f"{lon:.4f}", "latitude": f"{lat:.4f}",
        "start": FIRST_DAY.strftime("%Y%m%d"), "end": end.strftime("%Y%m%d"), "format": "JSON",
    }
    r = await client().get(URL, params=params, timeout=25)
    r.raise_for_status()
    js = r.json()
    par = js["properties"]["parameter"]
    n = (end - FIRST_DAY).days + 1
    dates = [FIRST_DAY + dt.timedelta(days=i) for i in range(n)]
    keys = [d.strftime("%Y%m%d") for d in dates]
    out = {}
    for p, vals in par.items():
        a = np.array([vals.get(k, -999.0) for k in keys], dtype=float)
        a[a <= -998] = np.nan
        out[p] = a
    doy = np.array([d.timetuple().tm_yday for d in dates])
    elev = float(js["geometry"]["coordinates"][2]) if len(js["geometry"]["coordinates"]) > 2 else 100.0
    et0, _ = et0_penman_monteith(
        out["T2M_MAX"], out["T2M_MIN"], lat, doy, elev, rs=out["ALLSKY_SFC_SW_DWN"], rh_mean=out["RH2M"],
        u2=out["WS2M"],
    )
    out["ET0"] = et0
    out["dates"] = np.array([d.toordinal() for d in dates])
    out["elevation"] = elev
    cache.set(key, out, ttl=6 * 3600 if recent else 30 * 86400)
    return out


def slice_series(power: dict, start: dt.date, end: dt.date, name: str) -> np.ndarray:
    n = (end - start).days + 1
    res = np.full(n, np.nan)
    if not power or name not in power:
        return res
    d0 = int(power["dates"][0])
    i0 = start.toordinal() - d0
    src = power[name]
    for i in range(n):
        j = i0 + i
        if 0 <= j < len(src):
            res[i] = src[j]
    return res
