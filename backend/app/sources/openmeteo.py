"""Open-Meteo weather forecast API (https://open-meteo.com, data CC BY 4.0, free tier for non-commercial use).

Provides the 16-day forecast (ECMWF/ICON/GFS 'best match' blend) incl. FAO-56 ET0, plus up to 92 past
days which fill the gap between the latest published IMGW archive month and today.
"""
from __future__ import annotations

import datetime as dt

import numpy as np

from ..cache import cache
from ..config import settings
from ..http import client

URL = "https://api.open-meteo.com/v1/forecast"
URL_KEY = "https://customer-api.open-meteo.com/v1/forecast"
DAILY = "precipitation_sum,et0_fao_evapotranspiration,temperature_2m_max,temperature_2m_min,precipitation_probability_max"


async def forecast(lat: float, lon: float, past_days: int = 60, days: int = 16) -> dict:
    key = cache.key("om-fc", round(lat, 2), round(lon, 2), past_days, days, dt.date.today().isoformat(),
                    dt.datetime.now().hour // 3)
    hit = cache.get(key)
    if hit is not None:
        return hit
    params = {
        "latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}", "daily": DAILY, "timezone": "Europe/Warsaw",
        "past_days": past_days, "forecast_days": days,
    }
    url = URL
    if settings.openmeteo_key:
        params["apikey"] = settings.openmeteo_key
        url = URL_KEY
    r = await client().get(url, params=params, timeout=15)
    if r.status_code == 429 or (r.headers.get("content-type", "").startswith("application/json")
                                and r.json().get("error")):
        raise RuntimeError("Open-Meteo: przekroczony limit zapytań")
    r.raise_for_status()
    d = r.json()["daily"]
    out = {
        "dates": [dt.date.fromisoformat(x) for x in d["time"]],
        "precip": np.array(d["precipitation_sum"], dtype=float),
        "et0": np.array(d["et0_fao_evapotranspiration"], dtype=float),
        "tmax": np.array(d["temperature_2m_max"], dtype=float),
        "tmin": np.array(d["temperature_2m_min"], dtype=float),
        "precip_prob": np.array([x if x is not None else np.nan for x in d.get("precipitation_probability_max", [])],
                                dtype=float),
    }
    cache.set(key, out, ttl=3 * 3600)
    return out
