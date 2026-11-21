"""Fusion of meteorological sources into one gap-free daily series with per-day provenance.

Priority (per variable and day):
  precipitation: IMGW stations (IDW)  > NASA POWER (MERRA-2 corrected) > Open-Meteo (past days / forecast)
  ET0:           IMGW synop FAO-56 PM > NASA POWER FAO-56 PM          > Open-Meteo FAO-56 ET0
  Tmax/Tmin:     IMGW stations        > NASA POWER                     > Open-Meteo
Days after the analysis date: Open-Meteo forecast (if the analysis date is today), observed data
(retrospective analysis of a historical date) or – if neither is available – day-of-year climatology.
"""
from __future__ import annotations

import datetime as dt

import numpy as np

SRC_CODES = {0: "brak", 1: "IMGW (pomiary stacyjne)", 2: "NASA POWER", 3: "Open-Meteo", 4: "klimatologia (mediana)",
             5: "Deszczomierz na działce"}


def doy_climatology(dates: list[dt.date], x: np.ndarray, stat=np.nanmedian) -> np.ndarray:
    doy = np.array([min(d.timetuple().tm_yday, 365) for d in dates])
    clim = np.full(366, np.nan)
    for k in range(1, 366):
        win = np.abs(((doy - k + 182) % 365) - 182) <= 3
        v = x[win]
        if np.isfinite(v).any():
            clim[k] = stat(v)
    return clim[doy]


def fuse(dates: list[dt.date], analysis_date: dt.date, imgw: dict, power: dict, om: dict | None,
         observations: list[dict] | None = None) -> dict:
    n = len(dates)
    out = {}
    src = {}
    om_map = {}
    if om:
        om_map = {d: i for i, d in enumerate(om["dates"])}
    today = dt.date.today()
    for var, pkey, okey in (("precip", "PRECTOTCORR", "precip"), ("et0", "ET0", "et0"), ("tmax", "T2M_MAX", "tmax"),
                            ("tmin", "T2M_MIN", "tmin")):
        v = np.full(n, np.nan)
        s = np.zeros(n, dtype=np.int8)
        a = imgw["data"][var]
        m = np.isfinite(a)
        v[m], s[m] = a[m], 1
        b = power.get(var) if power else None
        if b is not None:
            m = ~np.isfinite(v) & np.isfinite(b)
            v[m], s[m] = b[m], 2
        if om_map:
            arr = om[okey]
            for i, d in enumerate(dates):
                j = om_map.get(d)
                # for today's analysis prefer the forecast for future days; past gaps are filled too
                if j is not None and np.isfinite(arr[j]) and (not np.isfinite(v[i]) or d >= today):
                    v[i], s[i] = arr[j], 3
        clim = doy_climatology(dates, v)
        m = ~np.isfinite(v)
        v[m], s[m] = clim[m], 4
        v = np.nan_to_num(v, nan=0.0 if var in ("precip", "et0") else 10.0)
        if var == "precip":
            v = np.clip(v, 0, None)
            for obs in observations or ():
                if obs["type"] == "rainfall_mm":
                    day = dt.date.fromisoformat(obs["date"])
                    if dates[0] <= day <= analysis_date:
                        i = (day - dates[0]).days
                        v[i], s[i] = obs["value"], 5
        out[var], src[var] = v, s
    ia = analysis_date.toordinal() - dates[0].toordinal()
    shares = {}
    for var in ("precip", "et0"):
        s = src[var][:ia + 1]
        recent = s[-365:]
        shares[var] = {SRC_CODES[k]: round(float((recent == k).mean()), 3) for k in np.unique(recent)}
    after = src["precip"][ia + 1:]
    if after.size == 0:
        horizon_kind = "brak"
    elif analysis_date >= today - dt.timedelta(days=2):
        horizon_kind = "prognoza" if (after == 3).mean() > 0.5 else "klimatologia"
    else:
        horizon_kind = "obserwacje (analiza retrospektywna)" if (after <= 2).mean() > 0.5 else "mieszane"
    return {"data": out, "source": src, "shares_last_365d": shares, "horizon_kind": horizon_kind}
