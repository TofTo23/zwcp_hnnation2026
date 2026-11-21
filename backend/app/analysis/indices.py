"""Drought indices.

* KBW – klimatyczny bilans wodny (climatic water balance) P - ET0 over the official six-dekad periods
  (21 III – 30 IX) with drought thresholds per crop group and soil category from the Regulation of the
  Minister of Agriculture of 11 April 2019 (published by IUNG-PIB SMSR). SMSR computes potential ET with
  a Penman formula; here FAO-56 Penman-Monteith ET0 is used (close but not identical – see limitations).
* SPI – Standardized Precipitation Index (McKee et al. 1993; WMO-No. 1090, 2012), gamma distribution
  fitted to accumulations ending within ±7 days of the same day of year over all available years.
"""
from __future__ import annotations

import datetime as dt
import json
from functools import lru_cache

import numpy as np
from scipy import stats

from ..config import settings

ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11,
         "XII": 12}


@lru_cache(maxsize=1)
def kbw_table() -> dict:
    t = json.loads((settings.data_dir / "kbw_thresholds.json").read_text(encoding="utf-8"))
    periods = []
    for p in t["periods"]:
        a, b = [x.strip() for x in p.split("-")]
        da, ma = a.split(".")
        db, mb = b.split(".")
        periods.append(((ROMAN[ma], int(da)), (ROMAN[mb], int(db)), p))
    t["parsed"] = periods
    return t


def _sum(series: np.ndarray, dates_ord: np.ndarray, a: dt.date, b: dt.date) -> tuple[float, float]:
    m = (dates_ord >= a.toordinal()) & (dates_ord <= b.toordinal())
    v = series[m]
    return float(np.nansum(v)), float(np.isfinite(v).mean()) if v.size else 0.0


def kbw_periods(dates: list[dt.date], precip: np.ndarray, et0: np.ndarray, year: int, crop_group: str,
                soil_cat: int | None, upto: dt.date) -> list[dict]:
    t = kbw_table()
    th = t["thresholds_mm"].get(crop_group, {})
    cat = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "IV"}.get(soil_cat or 0)
    thr_list = th.get(cat) if cat else None
    dord = np.array([d.toordinal() for d in dates])
    out = []
    for k, ((ma, da), (mb, db), label) in enumerate(t["parsed"]):
        a, b = dt.date(year, ma, da), dt.date(year, mb, db)
        if b > upto:
            continue
        p, cov_p = _sum(precip, dord, a, b)
        e, cov_e = _sum(et0, dord, a, b)
        if min(cov_p, cov_e) < 0.9:
            continue
        thr = thr_list[k] if thr_list else None
        out.append({"period": label, "start": a.isoformat(), "end": b.isoformat(), "precip_mm": round(p, 0),
                    "et0_mm": round(e, 0), "kbw_mm": round(p - e, 0), "threshold_mm": thr,
                    "drought": bool(thr is not None and (p - e) < thr),
                    "margin_mm": round(p - e - thr, 0) if thr is not None else None})
    return out


def last_dekad_end(d: dt.date) -> dt.date:
    if d.day >= 20:
        nxt = (d.replace(day=28) + dt.timedelta(days=4))
        last = nxt - dt.timedelta(days=nxt.day)
        return last if d == last else d.replace(day=20)
    if d.day >= 10:
        return d.replace(day=10)
    return d.replace(day=1) - dt.timedelta(days=1)


def rolling_kbw(dates, precip, et0, end: dt.date, days: int = 60) -> dict:
    dord = np.array([d.toordinal() for d in dates])
    a = end - dt.timedelta(days=days - 1)
    p, cp = _sum(precip, dord, a, end)
    e, ce = _sum(et0, dord, a, end)
    return {"start": a.isoformat(), "end": end.isoformat(), "precip_mm": round(p, 0), "et0_mm": round(e, 0),
            "kbw_mm": round(p - e, 0), "coverage": round(min(cp, ce), 2)}


def window_climatology(dates, series, end: dt.date, days: int, years_back: int = 30, half_window: int = 7,
                       exclude_year: bool = True) -> np.ndarray:
    """Accumulations of `series` over `days` ending within ±half_window days of the same DOY in previous years."""
    dord = np.array([d.toordinal() for d in dates])
    cs = np.concatenate([[0.0], np.cumsum(np.nan_to_num(series))])
    valid = np.concatenate([[0], np.cumsum(np.isfinite(series).astype(int))])
    vals = []
    for k in range(1 if exclude_year else 0, years_back + 1):
        try:
            c = end.replace(year=end.year - k)
        except ValueError:
            c = end.replace(year=end.year - k, day=28)
        for off in range(-half_window, half_window + 1):
            e = c + dt.timedelta(days=off)
            i1 = e.toordinal() - dord[0] + 1
            i0 = i1 - days
            if i0 < 0 or i1 > len(series):
                continue
            if valid[i1] - valid[i0] < days * 0.9:
                continue
            vals.append(cs[i1] - cs[i0])
    return np.array(vals)


def spi(dates, precip, end: dt.date, days: int) -> dict | None:
    dord0 = dates[0].toordinal()
    i1 = end.toordinal() - dord0 + 1
    i0 = i1 - days
    if i0 < 0 or i1 > len(precip):
        return None
    cur = precip[i0:i1]
    if np.isfinite(cur).mean() < 0.9:
        return None
    x = float(np.nansum(cur))
    clim = window_climatology(dates, precip, end, days)
    n_years = len(clim) // 15
    if len(clim) < 8 * 15:
        return None
    q0 = float((clim <= 0.1).mean())
    pos = clim[clim > 0.1]
    a, loc, scale = stats.gamma.fit(pos, floc=0)
    prob = q0 + (1 - q0) * (stats.gamma.cdf(x, a, loc=0, scale=scale) if x > 0.1 else 0.0)
    prob = float(np.clip(prob, 0.001, 0.999))
    val = float(stats.norm.ppf(prob))
    return {"days": days, "value": round(val, 2), "precip_mm": round(x, 0),
            "normal_mm": round(float(np.median(clim)), 0), "years": n_years, "class": spi_class(val)}


def spi_class(v: float) -> str:
    if v <= -2:
        return "ekstremalnie sucho"
    if v <= -1.5:
        return "bardzo sucho"
    if v <= -1:
        return "umiarkowanie sucho"
    if v < 1:
        return "w normie"
    if v < 1.5:
        return "umiarkowanie wilgotno"
    return "bardzo wilgotno"


def percentile_of(value: float, sample: np.ndarray) -> float | None:
    sample = sample[np.isfinite(sample)]
    if sample.size < 5 or value is None or not np.isfinite(value):
        return None
    return round(float((sample < value).mean() * 100 + (sample == value).mean() * 50), 0)
