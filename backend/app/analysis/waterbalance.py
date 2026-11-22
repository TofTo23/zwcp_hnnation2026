"""Daily root-zone soil water balance – FAO-56 (Allen et al. 1998, chapter 8) with extensions.

State: two reservoirs – the current root zone Zr(t) and the soil below it down to the maximum rooting
depth. Roots grow during the initial + development stages and gain access to the water stored below
(important for young crops: small reservoir -> frequent, small irrigation doses).

  Dr,i = Dr,i-1 - (P - RO)i - Ii + ETa,i + DPi            (FAO-56 eq. 85)
  Ks   = (TAW - Dr) / ((1 - p) TAW)   for Dr > RAW          (eq. 84)
  p    = p_table + 0.04 (5 - ETc)                           (Table 22 note)

Extensions: crop stage progress driven by thermal time (stage lengths of FAO-56 scaled with the ratio
of actual to normal growing degree days), surface runoff with SCS Curve Number (USDA-NRCS TR-55,
slope adjustment of Williams 1995, antecedent moisture classes), simple degree-day snow model,
FAO-33 yield response (Doorenbos & Kassam 1979).
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import numpy as np

from .crops import BARE_SOIL_KC, BARE_SOIL_ZR, Crop

CN_TABLE = {  # land cover -> CN2 for hydrologic soil groups A, B, C, D (USDA TR-55)
    "row": (67, 78, 85, 89),
    "grain": (63, 75, 83, 87),
    "orchard": (43, 65, 76, 82),
    "fallow": (77, 86, 91, 94),
}
ROW_CROPS = {"ziemniak", "ziemniak_wczesny", "kukurydza_ziarno", "kukurydza_kiszonka", "burak", "warzywa", "tyton"}
PERENNIAL_COVER = {"drzewa_owocowe", "krzewy_owocowe", "chmiel", "truskawki"}


def _cn_at(row: tuple, g: float) -> float:
    """CN2 for a (fractional) hydrologic group index 0=A ... 3=D, linear between table columns."""
    g = min(max(g, 0.0), 3.0)
    i = min(int(np.floor(g)), 2)
    return row[i] + (g - i) * (row[i + 1] - row[i])


def curve_number(crop: Crop, hsg: str, slope_pct: float | None, hsg_shift: float = 0.0) -> float:
    """CN2 from TR-55 for the cover and hydrologic soil group(s) (mixed 'A/B' = mean of the groups).

    `hsg_shift` moves the group towards D for compacted soil (0.5 = half a group, 1 = one group, capped
    at D): NEH-630 ch. 7 assigns the group from the Ksat of the least transmissive layer in 0-50 cm, which
    compaction lowers (see soil.HSG_SHIFT). Half a group = mean of the two neighbouring columns, the same
    convention as for mixed groups.
    """
    cover = "row" if crop.id in ROW_CROPS else "orchard" if crop.id in PERENNIAL_COVER else "grain"
    idx = {"A": 0, "B": 1, "C": 2, "D": 3}
    groups = [g for g in hsg.split("/") if g in idx] or ["B"]
    cn2 = float(np.mean([_cn_at(CN_TABLE[cover], idx[g] + hsg_shift) for g in groups]))
    if slope_pct and slope_pct > 5:  # Williams (1995) slope adjustment (TR-55 tables assume ~5 %)
        s = slope_pct / 100
        cn3 = cn2 * np.exp(0.00673 * (100 - cn2))
        cn2 = (cn3 - cn2) / 3 * (1 - 2 * np.exp(-13.86 * s)) + cn2
    return float(min(cn2, 98))


def scs_runoff(p: float, cn: float) -> float:
    if p <= 0:
        return 0.0
    s = 25400 / cn - 254
    ia = 0.2 * s
    return (p - ia) ** 2 / (p - ia + s) if p > ia else 0.0


@dataclass
class SoilInfo:
    taw_to: callable  # z_cm -> TAW [mm] from surface to depth z
    hsg: str
    slope_pct: float | None = None
    hsg_shift: float = 0.0  # compaction: hydrologic group worse by 0.5 / 1 (NEH-630 ch. 7)
    p_reduction: float = 0.0  # compaction: earlier root stress, p lowered (LLWR concept – approximation)


def thermal_ratio(dates: list[dt.date], tmean: np.ndarray, tbase: float) -> np.ndarray:
    """Ratio of actual to normal (multi-year mean for the day of year) growing degree days."""
    gdd = np.maximum(tmean - tbase, 0)
    doy = np.array([min(d.timetuple().tm_yday, 365) for d in dates])
    norm = np.zeros(366)
    cnt = np.zeros(366)
    ok = np.isfinite(gdd)
    np.add.at(norm, doy[ok], gdd[ok])
    np.add.at(cnt, doy[ok], 1)
    norm = norm / np.maximum(cnt, 1)
    k = 15
    ext = np.concatenate([norm[-k:], norm[1:], norm[1:k + 1]])
    sm = np.convolve(ext, np.ones(2 * k + 1) / (2 * k + 1), mode="same")[k:k + 365]
    sm = np.concatenate([[sm[0]], sm])
    n = sm[doy]
    ratio = np.where(n > 0.5, gdd / np.maximum(n, 0.5), 1.0)
    return np.clip(np.nan_to_num(ratio, nan=1.0), 0.3, 2.0)


def crop_daily(crop: Crop, dates: list[dt.date], ratio: np.ndarray, start_override: dt.date | None = None):
    """Per-day Kc, Zr, p, stage index (-1 off season, -2 winter/autumn phase), days since start."""
    n = len(dates)
    kc = np.full(n, BARE_SOIL_KC)
    zr = np.full(n, BARE_SOIL_ZR)
    stage = np.full(n, -1, dtype=int)
    season_day = np.full(n, np.nan)
    ky = np.zeros(n)
    L = np.cumsum(crop.stages)
    years = sorted({d.year for d in dates})
    if crop.winter:  # autumn sowing belongs to the following year's season
        years.append(years[-1] + 1)
    index = {d: i for i, d in enumerate(dates)}
    if crop.perennial:
        kc[:] = 0.40
        zr[:] = crop.zr[1]
    if crop.bare:  # no crop: bare-soil evaporation all year, never in season
        return kc, zr, stage, season_day, ky
    for y in years:
        start = dt.date(y, 1, 1) + dt.timedelta(days=crop.start_doy - 1)
        if start_override is not None and start_override.year == y:
            start = start_override
        if crop.winter:
            sow = dt.date(y - 1, 1, 1) + dt.timedelta(days=(crop.sow_doy or 260) - 1)
            d = sow
            while d < start:
                i = index.get(d)
                if i is not None:
                    autumn = d.month >= 8 and d < dt.date(y - 1, 12, 1)
                    kc[i] = 0.55 if autumn else 0.40
                    frac = min((d - sow).days / 60, 1.0)
                    zr[i] = 0.10 + (crop.zr[0] - 0.10) * frac
                    stage[i] = -2
                d += dt.timedelta(days=1)
        i0 = index.get(start)
        if i0 is None:
            continue
        pd = 0.0
        i = i0
        while i < n and pd < L[-1]:
            if i > i0 and dates[i].year > y + 1:
                break
            if pd < L[0]:
                s, k = 0, crop.kc[0]
            elif pd < L[1]:
                s = 1
                k = crop.kc[0] + (crop.kc[1] - crop.kc[0]) * (pd - L[0]) / crop.stages[1]
            elif pd < L[2]:
                s, k = 2, crop.kc[1]
            else:
                s = 3
                k = crop.kc[1] + (crop.kc[2] - crop.kc[1]) * (pd - L[2]) / crop.stages[3]
            kc[i] = k
            stage[i] = s
            ky[i] = crop.ky[s]
            season_day[i] = pd
            if crop.perennial:
                zr[i] = crop.zr[1]
            else:
                zr[i] = crop.zr[0] + (crop.zr[1] - crop.zr[0]) * min(pd / L[1], 1.0)
            pd += ratio[i]
            i += 1
    return kc, zr, stage, season_day, ky


def run(
    dates: list[dt.date],
    precip: np.ndarray,
    et0: np.ndarray,
    tmax: np.ndarray,
    tmin: np.ndarray,
    crop: Crop,
    soil: SoilInfo,
    start_override: dt.date | None = None,
    irrigation: dict[dt.date, float] | None = None,
    auto_irrigation: bool = False,
    auto_from: dt.date | None = None,
    trigger_fraction: float = 1.0,
    max_dose: float = 35.0,
    irrigable_stages: tuple[int, ...] | None = None,
    init_state: tuple[float, float, float] | None = None,
    kc_override: dict[int, float] | None = None,
    params: dict | None = None,
    previous_taw: float | None = None,
    assim: dict[int, tuple[float, float]] | None = None,
) -> dict:
    n = len(dates)
    tmean = (tmax + tmin) / 2
    ratio = thermal_ratio(dates, tmean, crop.tbase) if params is None else params["ratio"]
    if params is None:
        kc, zr, stage, season_day, ky = crop_daily(crop, dates, ratio, start_override)
    else:
        kc, zr, stage, season_day, ky = (params[k].copy() for k in ("kc", "zr", "stage", "season_day", "ky"))
    if kc_override:
        for i, v in kc_override.items():
            if 0 <= i < n:
                kc[i] = v
    zmax = max(crop.zr[1], BARE_SOIL_ZR)
    taw_total = soil.taw_to(zmax * 100)
    cn2 = curve_number(crop, soil.hsg, soil.slope_pct, soil.hsg_shift)
    cn1 = cn2 / (2.281 - 0.01281 * cn2)
    cn3 = cn2 / (0.427 + 0.00573 * cn2)

    out = {k: np.zeros(n) for k in ("dr", "taw", "raw", "ks", "etc", "eta", "runoff", "dp", "irr", "peff", "wr",
                                    "wl", "snow", "p_frac", "assim")}
    # state: water above wilting point in root zone (wr) and below (wl), snow storage
    if init_state is None:
        taw_r0 = soil.taw_to(zr[0] * 100)
        wr, wl, snow = taw_r0, taw_total - taw_r0, 0.0
    else:
        wr, wl, snow = init_state
    prev_taw_r = previous_taw if previous_taw is not None else soil.taw_to(zr[0] * 100)
    for i in range(n):
        taw_r = max(soil.taw_to(zr[i] * 100), 1.0)
        taw_l = max(taw_total - taw_r, 0.0)
        # root zone deepening/shrinking: move water between reservoirs proportionally
        if taw_r > prev_taw_r + 1e-6:
            cap_l = max(taw_total - prev_taw_r, 1e-6)
            take = wl * (taw_r - prev_taw_r) / cap_l
            wr += take
            wl -= take
        elif taw_r < prev_taw_r - 1e-6:
            give = wr * (prev_taw_r - taw_r) / prev_taw_r
            wr -= give
            wl += give
        prev_taw_r = taw_r
        # snow (degree-day model, 2.5 mm/°C/day)
        p = precip[i]
        tm = tmean[i]
        if tm < 0.5:
            snow += p
            p = 0.0
        melt = min(snow, 2.5 * max(tm, 0.0))
        snow -= melt
        water_in = p + melt
        rel = wr / taw_r
        cn = cn3 if rel > 0.9 else cn1 if rel < 0.4 else cn2
        ro = scs_runoff(water_in, cn) if tm > 0 else 0.0
        peff = water_in - ro
        irr = 0.0
        if irrigation and dates[i] in irrigation:
            irr += irrigation[dates[i]]
        etc = kc[i] * et0[i]
        # compacted soil: roots limited by penetration resistance (~2 MPa) before the wilting point – the
        # least limiting water range is narrower (da Silva et al. 1994) -> stress starts earlier. The fixed
        # reduction of p (0.05 / 0.10) is an approximation, not a measured LLWR of this parcel.
        p_t = (float(np.clip(crop.p + 0.04 * (5 - etc) - soil.p_reduction, 0.1, 0.8))
               if stage[i] >= 0 else 0.5)
        dr_before = taw_r - wr - irr
        raw = p_t * taw_r
        # irrigation is normally stopped at the start of maturation of annual crops (FAO-56 ch. 8, practice)
        irrigable = stage[i] >= 0 and (crop.perennial or stage[i] < 3)
        if irrigable_stages is not None and stage[i] not in irrigable_stages:
            irrigable = False
        if auto_irrigation and irrigable and (auto_from is None or dates[i] >= auto_from):
            # trigger relative to RAW (crop policy: earlier for high-value crops, later for cereals),
            # never beyond 85 % of TAW
            if dr_before > min(raw * trigger_fraction, 0.85 * taw_r):
                # refill towards 90 % of TAW, single dose limited to RAW (min 15 mm) and to the crop's
                # maximum dose to avoid percolation below the root zone (light soils)
                irr += min(max(dr_before - 0.1 * taw_r, 0.0), max(raw, 15.0), max_dose)
        wr += peff + irr
        dp = 0.0
        if wr > taw_r:
            wl += wr - taw_r
            wr = taw_r
            if wl > taw_l:
                dp = wl - taw_l
                wl = taw_l
        dr = taw_r - wr
        ks = 1.0 if dr <= raw else max((taw_r - dr) / ((1 - p_t) * taw_r), 0.0)
        eta = min(ks * etc, wr)
        wr -= eta
        # slow capillary redistribution from the lower reservoir when it is relatively wetter
        if taw_l > 0:
            rel_r, rel_l = wr / taw_r, wl / taw_l
            if rel_l > rel_r:
                flux = min(0.03 * (rel_l - rel_r) * taw_r, wl)
                wr += flux
                wl -= flux
        # data assimilation (Sentinel-1 soil moisture): nudge the root-zone storage towards the observation
        if assim and i in assim:
            tgt, k = assim[i]
            new = min(max(wr + k * (tgt * taw_r - wr), 0.0), taw_r)
            out["assim"][i] = new - wr
            wr = new
        out["dr"][i] = taw_r - wr
        out["taw"][i] = taw_r
        out["raw"][i] = raw
        out["ks"][i] = ks
        out["etc"][i] = etc
        out["eta"][i] = eta
        out["runoff"][i] = ro
        out["dp"][i] = dp
        out["irr"][i] = irr
        out["peff"][i] = peff
        out["wr"][i] = wr
        out["wl"][i] = wl
        out["snow"][i] = snow
        out["p_frac"][i] = p_t
    out.update(kc=kc, zr=zr, stage=stage, season_day=season_day, ky=ky, ratio=ratio, cn2=cn2, taw_total=taw_total)
    out["rel_water"] = 1 - out["dr"] / out["taw"]
    return out


def season_summaries(dates: list[dt.date], wb: dict, wb_irr: dict | None, crop: Crop, upto: dt.date) -> list[dict]:
    """Per growing season statistics (seasons completed before `upto`, plus the current one)."""
    stage = wb["stage"]
    res = []
    years = sorted({d.year for d in dates})
    arr_dates = np.array([d.toordinal() for d in dates])
    for y in years:
        in_y = (arr_dates >= dt.date(y, 1, 1).toordinal()) & (arr_dates <= min(dt.date(y, 12, 31), upto).toordinal())
        m = in_y & (stage >= 0)
        if m.sum() < 20:
            continue
        etc = wb["etc"][m].sum()
        eta = wb["eta"][m].sum()
        # stress day = transpiration reduced by more than 10 % (Ks < 0.9)
        stress_days = int((wb["ks"][m] < 0.9).sum())
        crit_stage = int(np.argmax(crop.ky))
        mc = m & (stage == crit_stage)
        stress_crit = int((wb["ks"][mc] < 0.9).sum())
        # FAO-33 seasonal yield response: 1 - Ya/Ym = Ky_season (1 - ETa/ETc)
        yr = max(1 - crop.ky_season * (1 - eta / etc), 0.0) if etc > 0 else 1.0
        last = int(np.where(m)[0][-1])
        complete = last + 1 < len(stage) and stage[last + 1] < 0 and dates[last] < upto
        mon = {}
        for mth in range(3, 11):
            mm = m & np.array([d.month == mth for d in dates])
            if mm.sum():
                mon[mth] = {"stress_days": int((wb["ks"][mm] < 0.9).sum()), "days": int(mm.sum()),
                            "deficit_mm": round(float(wb["etc"][mm].sum() - wb["eta"][mm].sum()), 1)}
        res.append({
            "year": y,
            "complete": bool(complete),
            "precip_mm": round(float(wb["peff"][m].sum() + wb["runoff"][m].sum()), 0),
            "etc_mm": round(float(etc), 0),
            "eta_mm": round(float(eta), 0),
            "deficit_mm": round(float(etc - eta), 0),
            "stress_days": stress_days,
            "stress_days_critical": stress_crit,
            "yield_reduction_pct": round((1 - yr) * 100, 1),
            "runoff_mm": round(float(wb["runoff"][in_y].sum()), 0),
            "deep_percolation_mm": round(float(wb["dp"][in_y].sum()), 0),
            "irrigation_need_mm": round(float(wb_irr["irr"][m].sum()), 0) if wb_irr is not None else None,
            "irrigation_events": int((wb_irr["irr"][m] > 0).sum()) if wb_irr is not None else None,
            "monthly": mon,
        })
    return res


def compare_watering(common, wb, ia, net_mm, area_ha):
    """Three daily steps from the same pre-irrigation state, including a reassessment at +48 h."""
    window = slice(ia, ia + 3)
    days = common["dates"][window]
    crop = common["crop"]
    inputs = {k: common[k][window] for k in ("et0", "tmin", "tmax")}
    params = {k: wb[k][window] for k in ("kc", "zr", "stage", "season_day", "ky", "ratio")}
    inputs.update(dates=days, crop=crop, soil=common["soil"], params=params,
                  init_state=tuple(wb[k][ia - 1] for k in ("wr", "wl", "snow")),
                  previous_taw=wb["taw"][ia - 1])
    result = {"net_mm": net_mm}
    for weather in ("expected", "dry"):
        rain = common["precip"][window].copy()
        if weather == "dry":
            rain[1:] = 0
        options = {}
        for action in ("now", "wait"):
            balance = run(**inputs, precip=rain, irrigation={days[0]: net_mm} if action == "now" else {},
                          auto_irrigation=True, auto_from=days[2])
            options[action] = {
                "water_m3": round(float(balance["irr"].sum()) * 10 * area_ha / crop.irrigation_efficiency, 1),
                "stress_days": int(((balance["ks"] < 0.9) & (balance["stage"] >= 0)).sum()),
            }
        result[weather] = options
    return result
