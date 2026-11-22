"""Analysis pipeline: parcel -> data acquisition (parallel, time-boxed) -> assessment -> recommendations.

Order of the challenge is preserved: (1) moisture assessment (current + 10-year vulnerability),
(2) retention & agrotechnical recommendations, (3) irrigation recommendations – steps 2-3 are computed
only from the results of step 1.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import time
import uuid

import numpy as np

from .analysis import assess, dataquality, indices, recommend, rotation, s1moisture, vegetation
from .analysis import waterbalance as wbm
from .analysis.crops import CROPS, irrigation_policy
from .analysis.meteo_fusion import fuse
from .cache import cache
from .config import settings
from .ml import forecaster
from .sources import imgw, landuse, openmeteo, power, sentinel, sentinel1, soil, terrain, uldk

HORIZON = 14
REPORT_VERSION = "report-v20"  # bump when analysis logic changes (invalidates cached reports)
STAGE_LABEL = {-2: "okres jesienno-zimowy (uprawa ozima)", -1: "poza sezonem wegetacji uprawy"}


class AnalysisError(Exception):
    pass


async def _guard(name: str, coro, timeout: float, errors: dict, times: dict | None = None):
    t = time.monotonic()
    try:
        return await asyncio.wait_for(coro, timeout=timeout)
    except Exception as e:  # noqa: BLE001
        errors[name] = f"{type(e).__name__}: {e}"[:240] if str(e) else type(e).__name__
        return None
    finally:
        if times is not None:
            times[name] = round(time.monotonic() - t, 2)


def _f(x, nd=1):
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


async def resolve_parcel(parcel_id: str | None, lat: float | None, lon: float | None) -> dict:
    try:
        if parcel_id:
            res = await uldk.search(parcel_id)
            return res[0]
        if lat is not None and lon is not None:
            return await uldk.by_point(lon, lat)
    except uldk.ParcelNotFound as e:
        raise AnalysisError(f"Nie znaleziono działki: {e}") from e
    raise AnalysisError("Podaj identyfikator działki albo wskaż punkt na mapie.")


NOT_AGRI_MSG = ("Uwaga: wybrana działka prawdopodobnie nie jest działką rolną – {detail}. Wyniki dotyczą "
                "założonej uprawy i mają charakter orientacyjny.")
# data prefetched in the background right after a parcel (and optionally a date) is selected
_prefetch: dict[tuple[str, dt.date], tuple[float, asyncio.Task]] = {}


def _check_parcel(parcel: dict) -> None:
    if parcel["area_ha"] > settings.max_parcel_area_ha:
        raise AnalysisError(f"Działka ma {parcel['area_ha']:.0f} ha – prototyp obsługuje do "
                            f"{settings.max_parcel_area_ha:.0f} ha.")


def _validate_date(D: dt.date) -> None:
    today = dt.date.today()
    if D > today:
        raise AnalysisError("Data analizy nie może być z przyszłości.")
    if D < dt.date(today.year - 10, 1, 1):
        raise AnalysisError("Data analizy musi mieścić się w ostatnich 10 latach.")


async def prepare(parcel: dict, D: dt.date | None = None) -> dict:
    """Called as soon as a parcel (and optionally a date) is selected: land-use check and background
    download of all crop-independent data for that date (today by default). The analysis started after
    choosing the crop then takes ~2-3 s instead of ~15-20 s."""
    _check_parcel(parcel)
    D = D or dt.date.today()
    _validate_date(D)
    key = (parcel["id"], D)
    ent = _prefetch.get(key)
    fresh = ent and time.time() - ent[0] < 1800 and not (
        ent[1].done() and (ent[1].cancelled() or ent[1].exception()))
    if not fresh:
        _prefetch[key] = (time.time(), asyncio.create_task(acquire(parcel, D)))
    for k in [k for k, (ts, _) in _prefetch.items() if time.time() - ts > 3600]:
        _prefetch.pop(k, None)
    return await landuse.classify(parcel)


async def _data_for(parcel: dict, D: dt.date, t0: float) -> tuple[dict, dict, dict]:
    ent = _prefetch.get((parcel["id"], D))
    if ent and time.time() - ent[0] < 1800:
        try:
            remaining = max(settings.analysis_budget_s - (time.monotonic() - t0), 3)
            res = await asyncio.wait_for(asyncio.shield(ent[1]), timeout=remaining)
            return res[0], res[1], {**res[2], "pobrane_w_tle": True}
        except Exception:  # noqa: BLE001 – fall back to a fresh acquisition
            pass
    return await acquire(parcel, D)


async def acquire(parcel: dict, D: dt.date) -> tuple[dict, dict, dict]:
    """Parallel, time-boxed download of all crop-independent source data for the parcel and date.
    Returns (results, errors, per-source wall-clock seconds)."""
    t0 = time.monotonic()
    errors: dict[str, str] = {}
    times: dict[str, float] = {}
    today = dt.date.today()
    geom = parcel["geometry"]
    lon_c, lat_c = parcel["centroid"]
    teryt_pow = parcel["id"][:4]
    recent = D >= today - dt.timedelta(days=3)
    end = D + dt.timedelta(days=HORIZON)
    arch = imgw.archive()
    power_end = min(end, today - dt.timedelta(days=1))
    tasks = {
        "landuse": _guard("Użytek gruntu (EGiB/IUNG)", landuse.classify(parcel), 10, errors, times),
        "power": _guard("NASA POWER", power.fetch(lat_c, lon_c, power_end), 20, errors, times),
        "iung": _guard("IUNG-PIB kategorie gleb", soil.iung_categories(geom), 15, errors, times),
        "soilgrids": _guard("SoilGrids", soil.soilgrids(lat_c, lon_c), 14, errors, times),
        "terrain": _guard("NMT/DEM", terrain.terrain(geom, deadline_s=6), 21, errors, times),
        "s2": _guard("Sentinel-2", sentinel.collect(geom, D, deadline=t0 + 12), 14, errors, times),
        "s1": _guard("Sentinel-1", sentinel1.collect(geom, D, deadline=t0 + 10), 12, errors, times),
        "neighbors": _guard("Sąsiedztwo działki (EGiB)", landuse.neighborhood(parcel), 14, errors, times),
    }
    if recent:
        gap = (today - arch.end).days + 3 if arch.available else 92
        tasks["om"] = _guard("Open-Meteo", openmeteo.forecast(lat_c, lon_c, past_days=min(max(gap, 7), 92)), 12,
                             errors, times)
        tasks["synop"] = _guard("IMGW synop (API)", imgw.live_synop(lat_c, lon_c), 8, errors, times)
        tasks["hydro"] = _guard("IMGW hydro (API)", imgw.live_hydro(lat_c, lon_c), 8, errors, times)
        tasks["hwarn"] = _guard("IMGW ostrzeżenia hydro", imgw.hydro_warnings(parcel["voivodeship"]), 8, errors,
                                times)
        tasks["mwarn"] = _guard("IMGW ostrzeżenia meteo", imgw.meteo_warnings(teryt_pow), 8, errors, times)
    names = list(tasks)
    res = dict(zip(names, await asyncio.gather(*tasks.values())))
    times["razem (równolegle)"] = round(time.monotonic() - t0, 2)
    return res, errors, times


async def analyze(parcel_id: str | None, lat: float | None, lon: float | None, crop_id: str,
                  date: dt.date | None, planting_date: dt.date | None = None,
                  observations: list[dict] | None = None, compaction: str = "none") -> dict:
    t0 = time.monotonic()
    timings = {}
    today = dt.date.today()
    D = date or today
    _validate_date(D)
    crop = CROPS.get(crop_id)
    if crop is None:
        raise AnalysisError("Nieznana uprawa.")
    compaction = compaction or "none"
    if compaction not in soil.DF_COMPACTION:
        raise AnalysisError("Nieznany stopień zagęszczenia gleby (dozwolone: brak, umiarkowane, silne).")
    rkey = cache.key(REPORT_VERSION, parcel_id, lat, lon, crop_id, D.isoformat(),
                     planting_date.isoformat() if planting_date else None, observations or [], compaction)
    hit = cache.get(rkey)
    if hit is not None:
        return hit

    parcel = await resolve_parcel(parcel_id, lat, lon)
    _check_parcel(parcel)
    timings["parcel"] = round(time.monotonic() - t0, 2)
    lon_c, lat_c = parcel["centroid"]
    recent = D >= today - dt.timedelta(days=3)
    end = D + dt.timedelta(days=HORIZON)
    start = max(dt.date(2005, 1, 1), dt.date(D.year - 21, 1, 1))
    arch = imgw.archive()
    res, errors, src_times = await _data_for(parcel, D, t0)
    errors = dict(errors)
    lu = res.get("landuse") or {"is_agricultural": None, "detail": "nie udało się sprawdzić użytku gruntu"}
    if lu.get("is_agricultural") is False:
        lu = {**lu, "warning": NOT_AGRI_MSG.format(detail=lu.get("detail"))}
    timings["data_fetch"] = round(time.monotonic() - t0, 2)
    timings["sources_s"] = src_times

    # ---------- meteorology ----------
    dates = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
    terr = res.get("terrain")
    pw = res.get("power")
    elev = (terr or {}).get("elevation_mean") or (pw or {}).get("elevation")
    imgw_s = arch.series(lat_c, lon_c, start, end, elev)
    pw_s = {}
    if pw:
        for k, name in (("precip", "PRECTOTCORR"), ("et0", "ET0"), ("tmax", "T2M_MAX"), ("tmin", "T2M_MIN"),
                        ("gwetroot", "GWETROOT"), ("gwettop", "GWETTOP")):
            pw_s[k] = power.slice_series(pw, start, end, name)
    met = fuse(dates, D, imgw_s, pw_s, res.get("om"), observations)
    P, ET0, TX, TN = (met["data"][k] for k in ("precip", "et0", "tmax", "tmin"))
    ia = (D - start).days

    # ---------- soil ----------
    iung = res.get("iung")
    soil_classes = lu.get("soil_classes") or {}
    prof = soil.build_profile(res.get("soilgrids"), iung, soil_classes, compaction)
    layers = prof["layers"]
    taw_fn = prof.pop("taw_to")
    comp = prof.pop("compaction")
    bon = _bonitation_info(prof.pop("bonitation"), lu)
    soil_info = wbm.SoilInfo(taw_to=lambda z: taw_fn(z, layers), hsg=prof["hsg"],
                             slope_pct=(terr or {}).get("slope_mean_pct"), hsg_shift=comp["hsg_shift"],
                             p_reduction=comp["p_reduction"])
    soil_ref = None  # the same parcel without compaction – reference for the effect of compaction
    if compaction != "none":
        prof0 = soil.build_profile(res.get("soilgrids"), iung, soil_classes, "none")
        layers0, taw0 = prof0["layers"], prof0.pop("taw_to")
        soil_ref = wbm.SoilInfo(taw_to=lambda z: taw0(z, layers0), hsg=prof0["hsg"], slope_pct=soil_info.slope_pct)

    # ---------- water balance ----------
    ratio = wbm.thermal_ratio(dates, (TX + TN) / 2, crop.tbase)
    kc, zr, stage, season_day, ky = wbm.crop_daily(crop, dates, ratio, planting_date)
    params = dict(ratio=ratio, kc=kc, zr=zr, stage=stage, season_day=season_day, ky=ky)
    irrig_obs = {}
    for o in observations or []:
        if o.get("type") == "irrigation" and o.get("value"):
            irrig_obs[dt.date.fromisoformat(o["date"])] = float(o["value"])
    s2 = res.get("s2") or {}
    sat = vegetation.interpret(s2, crop, dates, kc, stage, D)
    kc_override = None
    lat_ = sat.get("latest") or {}
    if lat_.get("kc_satellite") and lat_.get("age_days", 99) <= 12 and lat_.get("crop_stage_at_scene", -1) >= 0:
        f = float(np.clip(lat_["kc_satellite"] / max(lat_["kc_table"], 0.1), 0.6, 1.3))
        i_sc = (dt.date.fromisoformat(lat_["date"]) - start).days
        kc_override = {i: kc[i] * (0.5 + 0.5 * f) for i in range(i_sc, len(dates)) if stage[i] >= 0}
        sat["kc_adjustment_factor"] = round(0.5 + 0.5 * f, 2)
    common = dict(dates=dates, precip=P, et0=ET0, tmax=TX, tmin=TN, crop=crop, soil=soil_info,
                  irrigation=irrig_obs, params=params)
    wb = wbm.run(**common, kc_override=kc_override)
    pol = irrigation_policy(crop)
    irr_kw = dict(trigger_fraction=pol["trigger_fraction"], max_dose=pol["max_dose_mm"],
                  irrigable_stages=pol["stages"])
    wb_irr = wbm.run(**common, auto_irrigation=True, **irr_kw)
    wb_plan = wbm.run(**common, kc_override=kc_override, auto_irrigation=True, auto_from=D, **irr_kw)
    # ---------- Sentinel-1 radar soil moisture -> assimilation into the water balance ----------
    s1_raw = res.get("s1") or {}
    s1_ret = s1moisture.retrieve(s1_raw.get("observations") or [], dates, TN, TX, wb["snow"])
    s1_tg, s1_diag = s1moisture.targets(s1_ret, wb["rel_water"], ia)
    wb_open = None
    if s1_tg:
        wb_open = wb
        wb = wbm.run(**common, kc_override=kc_override, assim=s1_tg)
        wb_plan = wbm.run(**common, kc_override=kc_override, auto_irrigation=True, auto_from=D, assim=s1_tg,
                          **irr_kw)
    s1_info = _s1_summary(s1_raw, s1_ret, s1_diag, wb, wb_open, dates, ia, D)
    seasons = wbm.season_summaries(dates, wb, wb_irr, crop, D)
    if soil_ref is not None:
        comp.update(_compaction_effect(common, kc_override, soil_ref, soil_info,
                                       wb_open if wb_open is not None else wb, crop, D, ia))
    timings["water_balance"] = round(time.monotonic() - t0, 2)

    st_D = int(stage[ia])
    in_season = st_D >= 0
    taw_total = wb["taw_total"]
    profile_fill = (wb["wr"][ia] + wb["wl"][ia]) / max(taw_total, 1)
    wb_state = {
        "in_season": in_season, "stage": st_D,
        "stage_name": crop.stage_names[st_D] if in_season else STAGE_LABEL[st_D],
        "season_day": _f(season_day[ia], 0), "kc": _f(kc[ia], 2), "root_depth_m": _f(zr[ia], 2),
        "taw_root_mm": _f(wb["taw"][ia], 0), "raw_mm": _f(wb["raw"][ia], 0), "dr_mm": _f(wb["dr"][ia], 0),
        "depletion_pct": _f(100 * wb["dr"][ia] / max(wb["taw"][ia], 1), 0),
        "rel_water_pct": _f(100 * wb["rel_water"][ia], 0), "ks": _f(wb["ks"][ia], 2),
        "etc_mm_day": _f(wb["etc"][ia], 1), "profile_fill_pct": _f(100 * profile_fill, 0),
        "profile_deficit_mm": _f(taw_total - wb["wr"][ia] - wb["wl"][ia], 0), "taw_profile_mm": _f(taw_total, 0),
        "snow_mm": _f(wb["snow"][ia], 0), "cn2": round(wb["cn2"], 0),
        "raw_mid_mm": _f((crop.p - soil_info.p_reduction) * soil_info.taw_to(crop.zr[1] * 100), 0),
        "season_start": next((dates[i].isoformat() for i in range(ia, -1, -1)
                              if stage[i] >= 0 and (i == 0 or stage[i - 1] < 0)), None) if in_season else None,
    }
    yrs = [s for s in seasons if s["complete"]][-10:]
    runoff_y = float(np.mean([s["runoff_mm"] for s in yrs])) if yrs else None
    dp_y = float(np.mean([s["deep_percolation_mm"] for s in yrs])) if yrs else None

    # ---------- irrigation plan ----------
    plan = None
    if in_season:
        hz = range(ia, min(ia + HORIZON + 1, len(dates)))
        # Plans contain additional irrigation only. Logged applications already enter the water balance.
        extra = {i: max(0., float(wb_plan["irr"][i]) - irrig_obs.get(dates[i], 0.)) for i in hz}
        events = [{"date": dates[i].isoformat(), "net_mm": round(extra[i], 0),
                   "gross_mm": round(extra[i] / crop.irrigation_efficiency, 0)}
                  for i in hz if extra[i] > 0]
        dr, raw_, etc_now = wb["dr"][ia], wb["raw"][ia], max(wb["etc"][ia], 0.1)
        plan = {
            "irrigate_now": bool(extra[ia] > 0),
            "dose_net_mm": extra[ia],
            "dose_gross_mm": extra[ia] / crop.irrigation_efficiency,
            "dr_mm": float(dr), "raw_mm": float(raw_), "taw_mm": float(wb["taw"][ia]),
            "p": float(wb["p_frac"][ia]), "depletion_pct": float(100 * dr / max(wb["taw"][ia], 1)),
            "etc_now": float(etc_now), "days_to_stress": float(max(raw_ - dr, 0) / etc_now),
            "events": events,
            "next_irrigation_date": next((e["date"] for e in events if e["date"] > D.isoformat()), None),
            "next_dose_net_mm": next((e["net_mm"] for e in events if e["date"] > D.isoformat()), None),
            "total_net_mm": float(sum(e["net_mm"] for e in events)),
            "rain_next3": float(P[ia + 1:ia + 4].sum()) if ia + 4 <= len(P) else None,
            "method": crop.irrigation_typical, "efficiency": crop.irrigation_efficiency,
            "late_stage_stop": bool(st_D == 3 and not crop.perennial),
        }
    else:
        plan = {"irrigate_now": False, "events": [], "out_of_season": True}

    # ---------- indices ----------
    cat = (iung or {}).get("dominant_category")
    kbw_years = {y: indices.kbw_periods(dates, P, ET0, y, crop.kbw_group, cat, D)
                 for y in range(D.year - 10, D.year + 1)}
    kbw_now = None
    if kbw_years.get(D.year) and D <= dt.date(D.year, 10, 10):
        kbw_now = kbw_years[D.year][-1]
    roll = indices.rolling_kbw(dates, P, ET0, D, 60)
    kbw_clim = indices.window_climatology(dates, P - ET0, D, 60)
    roll["percentile"] = indices.percentile_of(roll["kbw_mm"], kbw_clim)
    spi30 = indices.spi(dates, P, D, 30)
    spi90 = indices.spi(dates, P, D, 90)
    et0_30 = float(ET0[ia - 29:ia + 1].sum())
    et0_clim = indices.window_climatology(dates, ET0, D, 30)
    et0_pct = indices.percentile_of(et0_30, et0_clim)

    # model-based root-zone soil wetness (NASA POWER GWETROOT) percentile
    gw = pw_s.get("gwetroot") if pw_s else None
    sm_comp = None
    if gw is not None:
        j = ia
        while j > ia - 7 and j >= 0 and not np.isfinite(gw[j]):
            j -= 1
        if j >= 0 and np.isfinite(gw[j]):
            sample = []
            for k in range(1, 11):
                try:
                    c = dates[j].replace(year=dates[j].year - k)
                except ValueError:
                    c = dates[j].replace(year=dates[j].year - k, day=28)
                i_c = (c - start).days
                if i_c - 15 >= 0:
                    sample.extend(gw[i_c - 15:i_c + 16])
            pct = indices.percentile_of(gw[j], np.array(sample))
            sm_comp = {"score": pct, "value": round(float(gw[j]), 3), "date": dates[j].isoformat(),
                       "label": f"wilgotność strefy korzeniowej (model) – {pct:.0f}. percentyl z 10 lat"
                       if pct is not None else "brak klimatologii",
                       "source": "NASA POWER GWETROOT (MERRA-2)"}

    # ---------- ML forecast ----------
    ml = None
    try:
        ml = forecaster.predict(dates=dates, ia=ia, precip=P, et0=ET0, tmax=TX, tmin=TN, gwet_root=gw,
                                gwet_top=pw_s.get("gwettop") if pw_s else None, wb=wb, lat=lat_c, lon=lon_c,
                                soil_cat=cat, observations=observations)
    except Exception as e:  # noqa: BLE001
        errors["Model AI"] = f"{type(e).__name__}: {e}"[:200]
    timings["indices_ml"] = round(time.monotonic() - t0, 2)

    # ---------- assessment ----------
    comps = {
        "water_balance": {
            "score": _f(100 * wb["rel_water"][ia] if in_season else 100 * profile_fill, 0),
            "value": wb_state["rel_water_pct"] if in_season else wb_state["profile_fill_pct"],
            "label": (f"woda dostępna w strefie korzeni: {wb_state['rel_water_pct']:.0f}% (zużyto {wb_state['dr_mm']:.0f} "
                      f"z {wb_state['taw_root_mm']:.0f} mm)") if in_season else
            f"zapas wody w profilu glebowym: {wb_state['profile_fill_pct']:.0f}% pojemności",
            "source": "bilans wodny FAO-56 (opad IMGW, ET0 FAO-56 PM, gleba IUNG+SoilGrids)",
        },
        "kbw": {"score": roll["percentile"], "value": roll["kbw_mm"],
                "label": f"KBW 60 dni = {roll['kbw_mm']:.0f} mm ({roll['percentile']:.0f}. percentyl)"
                if roll["percentile"] is not None else f"KBW 60 dni = {roll['kbw_mm']:.0f} mm",
                "source": "klimatyczny bilans wodny P − ET0"} if roll["coverage"] > 0.8 else None,
        "spi90": {"score": _f(assess.score_from_z(spi90["value"]), 0), "value": spi90["value"],
                  "label": f"SPI-90 = {spi90['value']:+.2f} ({spi90['class']})", "source": "opad IMGW / NASA POWER"}
        if spi90 else None,
        "soil_moisture_model": sm_comp,
        "satellite": None,
    }
    if (lat_ and lat_.get("ndmi_anomaly_z") is not None and lat_.get("age_days", 99) <= 15
            and lat_.get("ndvi", 0) >= 0.5 and lat_.get("crop_stage_at_scene", -1) >= 0):
        comps["satellite"] = {"score": _f(assess.score_from_z(lat_["ndmi_anomaly_z"]), 0),
                              "value": lat_["ndmi"],
                              "label": f"NDMI {lat_['ndmi']:.2f} (anomalia z = {lat_['ndmi_anomaly_z']:+.1f}) – {lat_['ndmi_class']}",
                              "source": "Sentinel-2 L2A"}
    else:
        comps["satellite"] = {"score": None, "label": "nie uwzględniono – " + (
            "brak aktualnego bezchmurnego zobrazowania (≤15 dni)" if not lat_ or lat_.get("age_days", 99) > 15 else
            "poza sezonem wegetacji uprawy – NDMI nie opisuje stresu wodnego uprawy"
            if lat_.get("crop_stage_at_scene", -1) < 0 else
            "brak zwartego łanu (NDVI < 0,5) – NDMI nie opisuje stanu uwodnienia uprawy"
            if lat_.get("ndvi", 0) < 0.5 else "za mało zobrazowań historycznych do oceny anomalii"),
                              "source": "Sentinel-2 L2A"}
    situation = assess.water_situation(comps)
    causes = _causes(spi30, spi90, et0_30, et0_pct, prof, iung, wb_state, crop, runoff_y, res.get("hwarn"),
                     situation, comp, bon)
    disagreement = _disagreement(situation)
    if disagreement:
        situation["disagreement"] = disagreement
    vul = assess.vulnerability(seasons, kbw_years, D, crop)
    ranking = _crop_ranking(dates, P, ET0, cat, D)
    heat = _heat(crop, dates, TX, TN, stage, ia, met["horizon_kind"])

    ctx = dict(crop=crop, iung=iung, profile=prof, terrain=terr, vulnerability=vul, situation=situation,
               wb_state=wb_state, irrigation_plan=plan, satellite=sat,
               hydro={"warnings": res.get("hwarn") or []}, area_ha=parcel["area_ha"], runoff_mm_year=runoff_y,
               deep_percolation_mm_year=dp_y, cn2=wb["cn2"], et0_next14=float(ET0[ia + 1:ia + 15].sum()),
               analysis_date=D.isoformat(), crop_ranking=ranking, heat=heat, horizon_kind=met["horizon_kind"],
               compaction=comp, bonitation=bon, neighborhood=res.get("neighbors") or {})
    recs = recommend.build(ctx)
    rot = rotation.build(crop, iung, ranking, sat.get("latest"), terr, heat)
    season = _irrigation_season(crop, vul, wb_irr, stage, ia, parcel["area_ha"])
    neighborhood = {**(res.get("neighbors") or {"available": False}),
                    "context_1km": (iung or {}).get("context_1km")}
    diagnosis = _diagnosis(situation, causes, vul)
    checklist = _field_checklist(parcel, terr, comp, neighborhood, sat.get("latest") or {}, wb_state)

    # ---------- chart series ----------
    c0 = max(ia - 90, 0)
    c1 = min(ia + HORIZON + 1, len(dates))
    chart = {
        "dates": [d.isoformat() for d in dates[c0:c1]],
        "analysis_index": ia - c0,
        "precip": [round(float(x), 1) for x in P[c0:c1]],
        "et0": [round(float(x), 2) for x in ET0[c0:c1]],
        "etc": [round(float(x), 2) for x in wb["etc"][c0:c1]],
        "rel_water": [round(float(x) * 100, 1) for x in wb["rel_water"][c0:c1]],
        "rel_water_plan": [round(float(x) * 100, 1) for x in wb_plan["rel_water"][c0:c1]],
        "rel_water_open": ([round(float(x) * 100, 1) for x in wb_open["rel_water"][c0:c1]]
                           if wb_open is not None else None),
        "s1_obs": _s1_chart(s1_ret, c0, c1),
        # Available root-zone water expressed in volumetric percentage points above wilting.
        "root_water_vol": [round(float(w / (z * 10)), 3) for w, z in zip(wb["wr"][c0:c1], zr[c0:c1])],
        "threshold": [round((1 - float(p)) * 100, 1) for p in wb["p_frac"][c0:c1]],
        "irrigation_plan": [round(float(x), 0) for x in wb_plan["irr"][c0:c1]],
        "stage": [int(s) for s in stage[c0:c1]],
        "source_precip": [int(s) for s in met["source"]["precip"][c0:c1]],
    }

    hydro_live = res.get("hydro") or []
    report_id = uuid.uuid4().hex[:12]
    report = {
        "id": report_id,
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "analysis_date": D.isoformat(),
        "horizon_days": HORIZON,
        "horizon_kind": met["horizon_kind"],
        "parcel": {k: parcel[k] for k in ("id", "voivodeship", "county", "commune", "region", "parcel", "area_ha",
                                          "centroid", "bbox", "geometry")},
        "crop": {"id": crop.id, "name": crop.name, "kbw_group": crop.kbw_group, "critical": crop.critical,
                 "planting_date": planting_date.isoformat() if planting_date else None,
                 "stages_days": crop.stages, "kc": crop.kc, "root_depth_m": crop.zr, "p": crop.p},
        "step1_assessment": {
            "situation": situation,
            "causes": causes,
            "water_balance": wb_state,
            "kbw_current_period": kbw_now,
            "kbw_rolling_60d": roll,
            "spi30": spi30, "spi90": spi90,
            "et0_30d_mm": round(et0_30, 0), "et0_30d_percentile": et0_pct,
            "satellite": sat,
            "soil": {"iung": {k: v for k, v in (iung or {}).items() if k != "raster"} if iung else None,
                     "profile": prof, "compaction": comp, "bonitation": bon},
            "terrain": terr,
            "hydrology": {"gauges": hydro_live, "warnings": res.get("hwarn") or [],
                          "meteo_warnings": res.get("mwarn") or [], "synop": res.get("synop")},
            "vulnerability": vul,
            "kbw_history": {str(y): v for y, v in kbw_years.items()},
            "crop_drought_ranking": ranking,
            "heat": heat,
            "ml_forecast": ml,
            "sentinel1": s1_info,
            "neighborhood": neighborhood,
            "diagnosis": diagnosis,
            "annual_runoff_mm": _f(runoff_y, 0), "annual_deep_percolation_mm": _f(dp_y, 0),
        },
        "step2_recommendations": {"top": recs["top"], "retencja": recs["retencja"],
                                  "agrotechnika": recs["agrotechnika"], "monitoring": recs["monitoring"],
                                  "rotation": rot, "season": recs["season"]},
        "step3_irrigation": {"plan": plan, "season": season, "recommendations": recs["nawadnianie"],
                             "policy": {k: pol[k] for k in ("need", "label", "text", "max_dose_mm")}},
        "field_checklist": checklist,
        "chart": chart,
        "data_sources": _sources(arch, imgw_s, met, res, errors, iung, prof, terr, s2, sat, D, recent, s1_info,
                                 lu, bon),
        "limitations": _limitations(errors, met, terr, prof, sat, recent, iung, ml, s1_info, comp, bon),
        "data_quality": dataquality.assess(
            D=D, today=today, dates=dates, met=met, imgw_s=imgw_s, arch_meta=arch.meta, res=res, sat=sat,
            s1_info=s1_info, terr=terr, iung=iung, prof=prof, bon=bon, lu=lu, situation=situation, errors=errors,
            recent=recent, planting_given=planting_date is not None, compaction_level=comp.get("level"), ml=ml),
        "timings_s": {**timings, "total": round(time.monotonic() - t0, 2)},
        "landuse": lu,
    }
    report["advice"] = _simple_advice(crop, wb_state, plan, P, ET0, ia, parcel["area_ha"], met["horizon_kind"], D)
    if s1_info.get("short"):
        report["advice"]["radar"] = s1_info["short"]
    if in_season and not plan["late_stage_stop"] and not irrig_obs.get(D):
        dose = round(min(35., plan["dose_net_mm"] or 10.), 1)
        comp = wbm.compare_watering(common, wb, ia, dose, parcel["area_ha"])
        comp["rain_48h"] = _rain_48h_forecast(res.get("om"), dates, P, ia, met["horizon_kind"])
        report["advice"]["comparison"] = comp
    cache.set(rkey, report, ttl=1800 if D >= today - dt.timedelta(days=1) else 7 * 86400)
    return report


def _compaction_effect(common, kc_override, soil_ref, soil_c, wb_c, crop, D, ia) -> dict:
    """The same 20-year water balance on the uncompacted soil -> effect of the declared compaction on this
    parcel (open-loop balances, without the Sentinel-1 correction, so that only the soil differs)."""
    dates = common["dates"]
    wb0 = wbm.run(**{**common, "soil": soil_ref}, kc_override=kc_override)
    s0 = [s for s in wbm.season_summaries(dates, wb0, None, crop, D) if s["complete"]][-10:]
    s1 = [s for s in wbm.season_summaries(dates, wb_c, None, crop, D) if s["complete"]][-10:]

    def mean(xs, k):
        return float(np.mean([x[k] for x in xs])) if xs else None
    z = crop.zr[1] * 100
    return {
        "root_depth_m": crop.zr[1],
        "taw_root_zone_uncompacted_mm": _f(soil_ref.taw_to(z), 0), "taw_root_zone_mm": _f(soil_c.taw_to(z), 0),
        "cn2_uncompacted": round(wb0["cn2"], 0), "cn2": round(wb_c["cn2"], 0),
        "runoff_mm_year_uncompacted": _f(mean(s0, "runoff_mm"), 0), "runoff_mm_year": _f(mean(s1, "runoff_mm"), 0),
        "stress_days_uncompacted": _f(mean(s0, "stress_days"), 0), "stress_days": _f(mean(s1, "stress_days"), 0),
        "rel_water_pct_uncompacted": _f(100 * wb0["rel_water"][ia], 0), "rel_water_pct": _f(100 * wb_c["rel_water"][ia], 0),
        "p_mid": round(crop.p - soil_c.p_reduction, 2), "p_mid_uncompacted": crop.p,
        "seasons_compared": len(s1),
    }


def _bonitation_info(bon: dict | None, lu: dict) -> dict:
    if bon:
        return {**bon, "dominant": lu.get("dominant_soil_class"), "dominant_label": lu.get("dominant_soil_class_label"),
                "text": lu.get("soil_class_text"), "equal_shares": bool(lu.get("soil_class_equal_shares"))}
    reason = ("powiat nie publikuje w KIEG oznaczeń konturów klasyfikacyjnych tej działki"
              if (lu.get("source") or "").startswith("EGiB") else "brak danych ewidencji gruntów (EGiB) dla działki")
    return {"applied": False, "classes": {}, "reason": reason}


def _rain_48h_forecast(om: dict | None, dates: list, P: np.ndarray, ia: int, horizon_kind: str) -> dict:
    """Summarize 48h rain probability (%) and expected sum (mm) from Open-Meteo API."""
    om_prob = {}
    if om and "dates" in om and "precip_prob" in om:
        for d, pr in zip(om["dates"], om["precip_prob"]):
            if np.isfinite(pr):
                om_prob[d] = float(pr)
    days_out = []
    no_rain_prob = 1.0
    has_prob = False
    total_mm = 0.0
    for offset in (1, 2):
        idx = ia + offset
        if idx >= len(dates):
            continue
        day_d = dates[idx]
        mm = round(float(P[idx]), 1)
        total_mm += mm
        pr = om_prob.get(day_d)
        if pr is not None:
            has_prob = True
            no_rain_prob *= (1.0 - max(0.0, min(100.0, pr)) / 100.0)
        days_out.append({
            "date": day_d.isoformat(),
            "prob_pct": round(pr) if pr is not None else None,
            "precip_mm": mm,
        })
    combined_prob = round((1.0 - no_rain_prob) * 100.0) if has_prob else None
    return {
        "prob_pct": combined_prob,
        "precip_mm": round(total_mm, 1),
        "source": "Open-Meteo (ECMWF/ICON)" if has_prob else horizon_kind,
        "days": days_out,
    }


def _simple_advice(crop, wbs, plan, P, ET0, ia, area, horizon_kind, D) -> dict:
    """One plain-language watering decision for the default (simple) view."""
    rain3 = float(P[ia + 1:ia + 4].sum())
    rain14 = float(P[ia + 1:ia + 15].sum())
    et7 = float(ET0[ia + 1:ia + 8].sum())
    eff = crop.irrigation_efficiency
    is_today = D >= dt.date.today() - dt.timedelta(days=1)
    day = "dziś" if is_today else f"w dniu {D.strftime('%d.%m.%Y')}"
    base = {"water_pct": wbs["rel_water_pct"] if wbs["in_season"] else wbs["profile_fill_pct"],
            "water_label": "woda dostępna dla korzeni" if wbs["in_season"] else "zapas wody w glebie",
            "stage": wbs["stage_name"], "rain_next3_mm": round(rain3), "rain_next14_mm": round(rain14),
            "et0_next7_mm": round(et7), "forecast_source": horizon_kind, "events": plan.get("events", []),
            "method": crop.irrigation_typical, "notes": []}
    pol = irrigation_policy(crop)
    base["need"] = pol["need"]
    base["notes"].append(f"Zapotrzebowanie na nawadnianie: {pol['label']} – {pol['text']} "
                         f"(pojedyncza dawka do {pol['max_dose_mm']:.0f} mm).")
    if not wbs["in_season"]:
        return {**base, "decision": "off", "headline": ("Nie podlewaj – na polu nie ma uprawy" if crop.bare else
                                                       "Nie podlewaj – uprawa nie rośnie teraz na polu"),
                "reason": (f"{crop.name}: {wbs['stage_name']}. " + (
                    "Gleba jest w pełni nawilżona." if (wbs["profile_deficit_mm"] or 0) < 5 else
                    f"W glebie jest {wbs['profile_fill_pct']:.0f}% możliwego zapasu wody (brakuje ok. "
                    f"{wbs['profile_deficit_mm']:.0f} mm do pełnego nawilżenia).")),
                "tip": "Zadbaj o zatrzymanie wody z deszczu i śniegu na polu – zobacz „Jak zatrzymać wodę”."}
    if plan.get("late_stage_stop"):
        return {**base, "decision": "off", "headline": "Nie podlewaj – rośliny dojrzewają",
                "reason": (f"Faza: {wbs['stage_name']}. Podlewanie na tym etapie prawie nie zwiększa plonu, a może "
                           "opóźnić zbiór."), "tip": None}
    dose = plan.get("dose_net_mm") or 0.0
    if plan.get("irrigate_now"):
        gross = dose / eff
        tip = None
        if rain3 >= max(5.0, dose * 0.5) and horizon_kind == "prognoza":
            tip = (f"W prognozie na 3 dni jest {rain3:.0f} mm deszczu – jeśli to pewna prognoza, możesz podlać "
                   f"mniej (o tyle mm) albo poczekać 1 dzień.")
        return {**base, "decision": "now", "headline": f"Podlej {day}: około {dose:.0f} mm",
                "dose_net_mm": round(dose), "dose_gross_mm": round(gross), "m3_per_ha": round(gross * 10),
                "m3_parcel": round(gross * 10 * area),
                "reason": (f"Rośliny zużyły już {plan['depletion_pct']:.0f}% wody dostępnej w strefie korzeni "
                           f"({wbs['stage_name']}). W ciągu 3 dni " + ("prognoza daje" if is_today else "spadło") + f" tylko {rain3:.0f} mm deszczu."),
                "tip": tip or "Podlewaj rano lub wieczorem, przy słabym wietrze."}
    nxt = plan.get("next_irrigation_date")
    if nxt:
        nd = plan.get("next_dose_net_mm") or 0
        days = (dt.date.fromisoformat(nxt) - D).days
        return {**base, "decision": "later", "headline": f"{day.capitalize()} nie podlewaj – następne podlewanie za ok. {days} dni",
                "next_date": nxt, "dose_net_mm": round(nd), "dose_gross_mm": round(nd / eff),
                "m3_per_ha": round(nd / eff * 10), "m3_parcel": round(nd / eff * 10 * area),
                "reason": (f"W glebie jest jeszcze {wbs['rel_water_pct']:.0f}% wody dostępnej dla korzeni. "
                           f"Jeśli do {nxt} nie spadnie więcej deszczu niż w prognozie ({rain14:.0f} mm w 14 dni), "
                           f"podlej ok. {nd:.0f} mm."),
                "tip": "Sprawdź aplikację ponownie za 2–3 dni – prognoza pogody się zmienia."}
    return {**base, "decision": "none", "headline": "Nie podlewaj – w ciągu 14 dni nie będzie potrzeby",
            "reason": (f"W glebie jest {wbs['rel_water_pct']:.0f}% wody dostępnej dla korzeni, a prognoza daje "
                       f"{rain14:.0f} mm deszczu w 14 dni przy parowaniu ok. {et7:.0f} mm w tydzień."),
            "tip": None}


def _causes(spi30, spi90, et0_30, et0_pct, prof, iung, wbs, crop, runoff_y, hwarn, situation, comp=None,
            bon=None) -> list[str]:
    c = []
    if spi90 and spi90["value"] <= -1:
        c.append(f"Niedobór opadów: w ostatnich 90 dniach spadło {spi90['precip_mm']:.0f} mm wobec typowych "
                 f"{spi90['normal_mm']:.0f} mm (SPI-90 = {spi90['value']:+.2f}, {spi90['class']}).")
    elif spi30 and spi30["value"] <= -1:
        c.append(f"Krótkotrwały niedobór opadów: w ostatnich 30 dniach {spi30['precip_mm']:.0f} mm wobec typowych "
                 f"{spi30['normal_mm']:.0f} mm (SPI-30 = {spi30['value']:+.2f}).")
    if et0_pct is not None and et0_pct >= 80:
        c.append(f"Wysokie parowanie: ewapotranspiracja wskaźnikowa z 30 dni = {et0_30:.0f} mm "
                 f"(wyżej niż w {et0_pct:.0f}% analogicznych okresów).")
    cat = (iung or {}).get("dominant_category")
    if cat in (1, 2):
        c.append(f"Niska retencja gleby: kategoria {iung.get('category_roman')} podatności na suszę, ok. "
                 f"{prof.get('taw_100cm_mm', 0):.0f} mm wody użytecznej w 0–100 cm"
                 + (f" (klasa bonitacyjna EGiB: {', '.join(bon['classes'])})." if bon and bon.get("applied") else "."))
    if comp and comp.get("level") not in (None, "none") and comp.get("taw_root_zone_mm") is not None:
        c.append(f"Zagęszczenie gleby ({comp['label']}, wskazane w opcjach analizy): woda użyteczna w strefie korzeni "
                 f"mniejsza o ok. {comp['taw_root_zone_uncompacted_mm'] - comp['taw_root_zone_mm']:.0f} mm "
                 f"({comp['taw_root_zone_uncompacted_mm']:.0f} → {comp['taw_root_zone_mm']:.0f} mm), wolniejsze "
                 f"wsiąkanie (CN {comp['cn2_uncompacted']:.0f} → {comp['cn2']:.0f}) i wcześniejszy stres korzeni.")
    if wbs["in_season"]:
        if (wbs.get("root_depth_m") or 1) < 0.4:
            c.append(f"Płytki system korzeniowy młodych roślin (ok. {wbs['root_depth_m']:.2f} m) – dostępny zapas "
                     f"wody tylko {wbs['taw_root_mm']:.0f} mm, rośliny szybko odczuwają brak opadów.")
        if (wbs.get("kc") or 0) >= 1.0:
            c.append(f"Duże zapotrzebowanie uprawy na wodę w fazie: {wbs['stage_name']} (Kc = {wbs['kc']:.2f}, "
                     f"ETc ≈ {wbs['etc_mm_day']:.1f} mm/d).")
    if runoff_y and runoff_y >= 15:
        c.append(f"Straty wody przez spływ powierzchniowy: średnio ok. {runoff_y:.0f} mm/rok.")
    for w in hwarn or []:
        c.append(f"IMGW: {w.get('event')} w regionie ({'; '.join(w.get('areas', []))[:120]}).")
    if not c and situation.get("level") == "ok":
        c.append("Opady i zapasy wody w glebie w granicach normy – brak czynników niedoboru.")
    return c


COMP_PL = {"water_balance": "bilans wody w glebie", "kbw": "klimatyczny bilans wodny", "spi90": "opady (SPI-90)",
           "soil_moisture_model": "model wilgotności gleby (NASA POWER)", "satellite": "obraz satelitarny (NDMI)"}


def _disagreement(situation: dict) -> str | None:
    """Explain strongly diverging indicators instead of silently averaging them."""
    comps = {k: v for k, v in situation.get("components", {}).items() if v and v.get("score") is not None}
    if len(comps) < 2 or situation.get("spread", 0) < 25:
        return None
    lo = min(comps, key=lambda k: comps[k]["score"])
    hi = max(comps, key=lambda k: comps[k]["score"])
    if comps[hi]["score"] - comps[lo]["score"] < 40:
        return None
    txt = (f"Wskaźniki są niezgodne: {COMP_PL[lo]} wskazuje niedobór ({comps[lo]['score']:.0f}/100), a "
           f"{COMP_PL[hi]} – dobre warunki ({comps[hi]['score']:.0f}/100). ")
    if hi == "satellite":
        txt += ("Rośliny na zdjęciu satelitarnym nie wykazują stresu – korzenie mogą korzystać z głębszych zasobów "
                "wody (wody gruntowe, głęboki profil), których bilans nie uwzględnia; deficyt z bilansu może być "
                "przeszacowany. Sprawdź wilgotność gleby w terenie przed decyzją o nawadnianiu.")
    elif lo == "satellite":
        txt += ("Łan na zdjęciu satelitarnym jest słabiej uwodniony niż wynika z danych meteorologicznych – możliwe "
                "lokalnie mniejsze opady, słabsze ukorzenienie lub inne przyczyny (choroby, nawożenie).")
    elif hi == "soil_moisture_model" or lo == "soil_moisture_model":
        txt += ("Model wilgotności NASA POWER ma rozdzielczość ok. 50 km i opisuje region, a bilans – konkretną "
                "glebę i uprawę na działce; przy rozbieżności większą wagę ma bilans działki.")
    return txt


def _crop_ranking(dates, P, ET0, cat, D) -> list[dict]:
    if not cat:
        return []
    groups = {}
    for c in CROPS.values():
        groups.setdefault(c.kbw_group, c.name)
    out = []
    season_done = D >= dt.date(D.year, 9, 30)
    yrs = [y for y in range(D.year - 10, D.year + 1) if y < D.year or season_done][-10:]
    for g, name in groups.items():
        n_d = 0
        n_y = 0
        for y in yrs:
            per = indices.kbw_periods(dates, P, ET0, y, g, cat, D)
            if not per or all(p["threshold_mm"] is None for p in per):
                continue
            n_y += 1
            n_d += any(p["drought"] for p in per)
        if n_y:
            out.append({"kbw_group": g, "crop": g, "share": round(n_d / n_y, 2), "years": n_y})
    return sorted(out, key=lambda r: r["share"])


def _heat(crop, dates, TX, TN, stage, ia, horizon_kind) -> dict:
    h = crop.heat
    if not h:
        return {}
    stages = h.get("stage", ())
    hz = range(ia + 1, min(ia + HORIZON + 1, len(dates)))
    if "tmin_night" in h:
        thr = h["tmin_night"]
        days = [dates[i].isoformat() for i in hz if TN[i] > thr and stage[i] in stages]
        why = f"Prognozowane noce z temperaturą > {thr:.0f} °C w fazie tuberyzacji/przyrostu bulw: {len(days)}."
        advice = ("Wysoka temperatura nocą hamuje zawiązywanie bulw (>20 °C ograniczenie, >25 °C zahamowanie). "
                  "Utrzymuj optymalną wilgotność gleby (chłodzi strefę bulw), nie dopuszczaj do przesuszenia redlin; "
                  "nawadniaj rano.")
        ref = "Zinta i in. 2022, Front. Plant Sci. 13:926214"
    else:
        thr = h["tmax_day"]
        days = [dates[i].isoformat() for i in hz if TX[i] > thr and stage[i] in stages]
        why = f"Prognozowane dni z Tmax > {thr:.0f} °C w fazie kwitnienia/nalewania: {len(days)}."
        advice = ("Upał w okresie kwitnienia obniża zawiązywanie ziarna/nasion; niedobór wody nasila stres "
                  "cieplny – priorytet dla zapasu wody w glebie w tym okresie.")
        ref = "Porter & Gawith 1999, Eur. J. Agron. 10:23–36"
    return {"forecast_days": len(days) if horizon_kind != "klimatologia" else 0, "dates": days, "why": why,
            "advice": advice, "ref": ref, "threshold_c": thr}


def _sources(arch, imgw_s, met, res, errors, iung, prof, terr, s2, sat, D, recent, s1_info=None, lu=None,
             bon=None) -> list[dict]:
    st = imgw_s.get("stations", {})
    p_st = st.get("precip") or []
    lu, bon = lu or {}, bon or {}
    def status(name, ok):
        return "ok" if ok else ("błąd: " + errors.get(name, "brak danych"))
    src = [
        {"name": "ULDK GUGiK – działki ewidencyjne", "category": "przestrzenne", "mode": "na żywo",
         "used_for": "geometria i identyfikacja działki", "licence": "dane publiczne PZGiK, bezpłatne", "status": "ok"},
        {"name": "KIEG GUGiK – użytki gruntowe i kontury klasyfikacyjne EGiB (WMS GetFeatureInfo)",
         "category": "przestrzenne / glebowe", "mode": "na żywo (cache 30 dni)",
         "used_for": "czy działka jest rolna; klasa bonitacyjna gleby → doprecyzowanie retencji w granicach "
                     "kategorii IUNG",
         "details": (f"klasy bonitacyjne: {', '.join(bon['classes'])}" if bon.get("classes") else bon.get("reason")),
         "licence": "dane publiczne EGiB (PZGiK), bezpłatne",
         "status": "ok" if (lu.get("source") or "").startswith("EGiB") else
         status("Użytek gruntu (EGiB/IUNG)", False) if "Użytek gruntu (EGiB/IUNG)" in errors else
         "brak danych EGiB dla działki – użyto mapy IUNG"},
        {"name": "IMGW-PIB – archiwum dobowe (synop, klimat, opad)", "category": "meteorologiczne",
         "mode": f"pobrane wcześniej: {arch.meta.get('downloaded_at', '?')[:10]} (zakres {arch.meta.get('period_start')} – "
                 f"{arch.meta.get('last_precip_day')})",
         "used_for": "opad (IDW z najbliższych posterunków), temperatura, ET0 FAO-56 ze stacji synoptycznych",
         "details": (f"opad: {len(p_st)} stacje, najbliższa {p_st[0]['name']} ({p_st[0]['distance_km']} km)"
                     if p_st else "brak stacji w promieniu 60 km"),
         "licence": "Źródło: IMGW-PIB (dane publiczne, wymagane wskazanie źródła i informacji o przetworzeniu)",
         "status": "ok" if arch.available else "brak archiwum"},
        {"name": "NASA POWER (MERRA-2) – API dobowe", "category": "meteorologiczne / wilgotność gleby",
         "mode": "na żywo", "used_for": "uzupełnienie luk (ostatnie tygodnie), wilgotność strefy korzeniowej GWETROOT, "
                                       "dane wejściowe modelu AI",
         "licence": "NASA – dane otwarte, bez ograniczeń (prośba o cytowanie)", "status": status("NASA POWER", res.get("power"))},
        {"name": "Open-Meteo – prognoza 16 dni", "category": "meteorologiczne", "mode": "na żywo" if recent else
         "nie dotyczy (analiza historyczna: użyto obserwacji)", "used_for": "prognoza opadu i ET0, uzupełnienie ostatnich dni",
         "licence": "CC BY 4.0, bezpłatne do użytku niekomercyjnego",
         "status": status("Open-Meteo", res.get("om")) if recent else "nie dotyczy"},
        {"name": "IMGW-PIB API – hydro, ostrzeżenia, synop", "category": "hydrologiczne",
         "mode": "na żywo" if recent else "nie dotyczy dla daty historycznej",
         "used_for": "stan wody na najbliższych wodowskazach, ostrzeżenia o suszy hydrologicznej",
         "licence": "Źródło: IMGW-PIB", "status": status("IMGW hydro (API)", res.get("hydro") is not None) if recent else "nie dotyczy"},
        {"name": "IUNG-PIB – kategorie podatności gleb na suszę (WMS)", "category": "glebowe / użytkowanie terenu",
         "mode": "na żywo (z buforowaniem)", "used_for": "kategoria gleby I–IV (progi KBW, retencja), użytkowanie terenu 1 km",
         "licence": "IUNG-PIB, serwis publiczny SMSR", "status": status("IUNG-PIB kategorie gleb", iung)},
        {"name": "Progi KBW – Rozporządzenie MRiRW z 11.04.2019 (IUNG-PIB SMSR)", "category": "glebowo-rolnicze",
         "mode": "pobrane wcześniej: 2026-11-21", "used_for": "ocena suszy rolniczej zgodnie z metodyką krajową",
         "licence": "akt prawny / informacja publiczna", "status": "ok"},
        {"name": "ISRIC SoilGrids 2.0", "category": "glebowe",
         "mode": (res.get("soilgrids") or {}).get("_resolution", "niedostępne"),
         "used_for": "uziarnienie i C org. w profilu 0–200 cm → retencja (Saxton & Rawls 2006)",
         "licence": "CC BY 4.0", "status": status("SoilGrids", res.get("soilgrids"))},
        {"name": (terr or {}).get("source", "NMT GUGiK / Copernicus DEM"), "category": "ukształtowanie terenu",
         "mode": "na żywo (z buforowaniem)", "used_for": "spadki, zagłębienia, spływ, TWI",
         "licence": "GUGiK – dane bezpłatne / Copernicus DEM – licencja ESA (bezpłatna)",
         "status": status("NMT/DEM", terr)},
        {"name": "Copernicus Sentinel-2 L2A (Earth Search, AWS Open Data)", "category": "satelitarne",
         "mode": "na żywo (odczyt okien COG)", "used_for": "NDVI, NDMI – stan łanu i uwodnienie, anomalia vs lata ubiegłe",
         "details": f"przeanalizowano {sat.get('scenes_checked', 0)} scen, użytecznych: bieżący sezon "
                    f"{sat.get('usable_current', 0)}, historia {sat.get('usable_history', 0)}",
         "licence": "Copernicus – dane otwarte (Legal Notice on the use of Copernicus Data)",
         "status": status("Sentinel-2", s2)},
        {"name": "Copernicus Sentinel-1 RTC γ0 VV/VH (Microsoft Planetary Computer)", "category": "satelitarne",
         "mode": "na żywo (statystyki strefowe działki)",
         "used_for": "wilgotność gleby z radaru (detekcja zmian TU Wien, SWI) – asymilacja do bilansu FAO-56",
         "details": (f"scen: {(s1_info or {}).get('scenes_found', 0)} w 3 latach, odczytano "
                     f"{(s1_info or {}).get('scenes_read', 0)}; korekt bilansu: {(s1_info or {}).get('n_updates') or 0}"),
         "licence": "Copernicus – dane otwarte; korekcja terenu RTC: Microsoft Planetary Computer",
         "status": status("Sentinel-1", res.get("s1"))},
    ]
    return src


def _limitations(errors, met, terr, prof, sat, recent, iung, ml, s1_info=None, comp=None, bon=None) -> list[str]:
    lim = []
    comp, bon = comp or {}, bon or {}
    if comp.get("level") not in (None, "none"):
        df_txt = f"{comp['df']:.1f}".replace(".", ",")
        p_txt = f"{comp['p_reduction']:.2f}".replace(".", ",")
        group = "pół grupy" if comp["hsg_shift"] == 0.5 else "jedną grupę"
        lim.append(
            f"Zagęszczenie gleby ({comp['label']}) wynika z deklaracji użytkownika i jest uwzględnione przybliżeniem: "
            f"współczynnik gęstości Saxton–Rawls DF = {df_txt} ({comp.get('depth_note', '')}) zmniejsza wodę "
            f"użyteczną i przewodnictwo, grupa hydrologiczna gorsza o {group} (NEH-630 rozdz. 7), próg stresu p "
            f"niższy o {p_txt} (koncepcja LLWR – wartość orientacyjna, nie pomiar tej działki). Stan zagęszczenia "
            "potwierdza penetrometr (opór powyżej ok. 2 MPa ogranicza wzrost korzeni) lub odkrywka szpadlem.")
    else:
        lim.append("Nie uwzględniono zagęszczenia gleby (koleiny, uwrocia, podeszwa płużna) – jeśli występuje na "
                   "działce, wskaż je w „Zaawansowanych opcjach analizy”: zmniejsza retencję i wsiąkanie wody.")
    if bon.get("applied"):
        lim.append("Klasa bonitacyjna z ewidencji gruntów doprecyzowuje retencję tylko w granicach przedziału kategorii "
                   "IUNG (heurystyka: klasy I–IIIa – górna, IIIb–IVa – środkowa, IVb–VI – dolna 1/3 przedziału). "
                   "KIEG podaje klasy całej działki bez powierzchni konturów"
                   + (" – przyjęto równe udziały klas" if bon.get("equal_shares") else "")
                   + "; klasyfikacja gleboznawcza bywa sprzed kilkudziesięciu lat.")
    elif bon.get("classes"):
        lim.append("Klasa bonitacyjna z ewidencji gruntów nie została użyta – brak kategorii IUNG dla działki.")
    elif bon.get("reason"):
        lim.append(f"Klasa bonitacyjna nie została użyta: {bon['reason']} – retencja z kategorii IUNG i SoilGrids.")
    for k, v in errors.items():
        lim.append(f"Źródło niedostępne podczas analizy: {k} ({v}). Wynik obliczono bez tych danych.")
    if met["horizon_kind"] == "klimatologia":
        lim.append("Brak prognozy pogody – dla kolejnych 14 dni przyjęto wartości klimatologiczne (mediana z lat "
                   "ubiegłych); plan nawadniania jest orientacyjny.")
    sh = met["shares_last_365d"]["precip"]
    imgw_share = sh.get("IMGW (pomiary stacyjne)", 0)
    if imgw_share < 0.9:
        lim.append(f"Opad z pomiarów IMGW dostępny dla {imgw_share * 100:.0f}% dni ostatniego roku (archiwum IMGW "
                   "publikowane z opóźnieniem); w pozostałe dni wykorzystano inne dostępne źródła.")
    if terr and "Copernicus" in terr.get("source", ""):
        lim.append("Rzeźba terenu z modelu 30 m (Copernicus DSM, zawiera wysokość roślinności/zabudowy) – drobne "
                   "zagłębienia mogą być pominięte; usługa NMT GUGiK nie odpowiedziała w limicie czasu.")
    lim += [
        "Bilans wodny FAO-56 zakłada jednorodną glebę w obrębie działki i nie uwzględnia podsiąku z płytkiego "
        "zwierciadła wód gruntowych ani pracy drenowania – na glebach z wysokim poziomem wód gruntowych "
        "niedobór może być przeszacowany.",
        "Kalendarz uprawy (termin siewu/sadzenia, długości faz) przyjęto typowy dla Polski, skorygowany sumą "
        "temperatur; podanie rzeczywistej daty siewu/sadzenia zwiększa dokładność.",
        "KBW liczony z ET0 FAO-56 Penman-Monteith; system SMSR IUNG stosuje formułę Penmana – wartości mogą "
        "różnić się o kilka–kilkanaście mm. Oficjalne stwierdzenie suszy należy do IUNG-PIB/MRiRW.",
        f"Retencja gleby: kategoria IUNG (mapa glebowo-rolnicza) + SoilGrids {prof.get('taw_soilgrids_100cm_mm') and '(1 km)' or ''} – "
        "niepewność wody użytecznej typowo ±20–30 mm; badanie gleby na działce zawęża ten zakres.",
        "Opad interpolowany z posterunków IMGW (IDW) – lokalne burze mogą nie być odwzorowane.",
        "Wskaźniki satelitarne Sentinel-2 dostępne tylko przy braku chmur; porównanie z latami ubiegłymi "
        "obejmuje różne uprawy w płodozmianie.",
        "Szacunki strat plonu (FAO-33, Ky) i potrzeb nawadniania mają charakter orientacyjny (±20–30%).",
    ]
    if not recent:
        lim.append("Analiza retrospektywna: dla daty historycznej nie są dostępne archiwalne prognozy ani "
                   "ostrzeżenia IMGW – 14 dni po dacie analizy obliczono z danych obserwacyjnych.")
    if ml is None:
        lim.append("Prognoza modelu AI niedostępna – rekomendacje wynikają z modelu fizycznego FAO-56.")
    s1 = s1_info or {}
    if s1.get("used_in_balance"):
        lim.append("Radar Sentinel-1 mierzy wilgotność wierzchniej warstwy gleby (ok. 0–5 cm); stan strefy korzeni "
                   "wyprowadzono filtrem wykładniczym (SWI) i przeskalowano do bilansu. Pod zwartym łanem i po "
                   "zabiegach uprawowych (zmiana szorstkości) sygnał odzwierciedla roślinność, nie glebę – takie "
                   "obserwacje nie korygują bilansu. Punkty odniesienia (sucho/mokro) pochodzą z 3 lat obserwacji "
                   "tej działki. W teście na 8 działkach (3 lata) korelacja z niezależnym modelem wilgotności "
                   "wyniosła w medianie 0,41 dla obserwacji z widoczną glebą (0,21 dla wszystkich) – radar jest "
                   "korektą umiarkowanie pewną, dlatego waga pojedynczej korekty to 35%.")
    elif s1:
        lim.append(f"Radar Sentinel-1 nie skorygował bilansu: {s1.get('reason') or 'brak danych'}.")
    return lim


def _s1_summary(raw, ret, diag, wb, wb_open, dates, ia, D) -> dict:
    if not raw:
        return {"available": False, "used_in_balance": False, "reason": "źródło Sentinel-1 niedostępne"}
    base = {"source": raw.get("source"), "scenes_found": raw.get("found"), "scenes_read": raw.get("read"),
            "period": raw.get("period"), "timing_s": raw.get("timing_s")}
    if not ret.get("available"):
        return {**base, "available": False, "used_in_balance": False, "reason": ret.get("reason")}
    recs = ret["records"]
    base["qc"] = (f"kontrola jakości: tylko {s1moisture.SOIL_VISIBLE_Q}% obserwacji z najniższym VH−VV na tej działce "
                  f"(VH−VV < {ret.get('cr_threshold_db')} dB – gleba widoczna dla radaru), zgodność z bilansem "
                  f"w 3 latach r ≥ {s1moisture.R_MIN}")
    recent = [r for r in recs if r.get("recent") and r["valid"]]
    last = recent[-1] if recent else None
    used = wb_open is not None
    # net effect on the state at the analysis date (sum of daily nudges can be larger: rain refills in between)
    corr = float(wb["wr"][ia] + wb["wl"][ia] - wb_open["wr"][ia] - wb_open["wl"][ia]) if used else 0.0
    nudges = float(np.abs(wb["assim"][max(ia - s1moisture.WINDOW_DAYS + 1, 0):ia + 1]).sum()) if used else 0.0
    out = {**base, "available": True, "used_in_balance": used, "reason": diag.get("reason"),
           "n_valid": ret["n_valid"], "n_total": ret["n_total"], "n_soil": ret.get("n_soil"),
           "references": ret.get("references"), "dry_db": ret["dry_db"], "wet_db": ret["wet_db"],
           "range_db": ret["range_db"], "r_swi_model": diag.get("r_swi_model"), "n_updates": diag.get("n_updates"),
           "correction_mm": round(corr, 1), "nudges_abs_sum_mm": round(nudges, 1),
           "dr_open_mm": round(float(wb_open["dr"][ia])) if used else None,
           "dr_assim_mm": round(float(wb["dr"][ia])),
           "method": "detekcja zmian (TU Wien) → SWI (T = 10 dni) → dopasowanie kwantylowe do bilansu → korekta stanu "
                     "bilansu (waga pojedynczej korekty 35%)"}
    if last:
        days_ago = (D - dt.date.fromisoformat(last["date"])).days
        out["latest"] = {"date": last["date"], "days_ago": days_ago, "orbit": last["orbit"],
                         "ssm_pct": round(100 * last["ssm"]),
                         "swi_pct": next((round(100 * r["swi"]) for r in reversed(recent) if r["swi"] is not None), None),
                         "low_veg": last["low_veg"],
                         "cross_ratio_db": last.get("cross_ratio_db"),
                         "vegetation": s1moisture.vegetation_label(last.get("low_veg")),
                         "gain": last.get("gain")}
        state = ("mokra" if last["ssm"] >= 0.66 else "umiarkowanie wilgotna" if last["ssm"] >= 0.33 else "sucha")
        when = "dziś" if days_ago == 0 else dt.date.fromisoformat(last["date"]).strftime("%d.%m")
        txt = (f"Radar Sentinel-1 ({when}): wierzchnia warstwa gleby {state} "
               f"({out['latest']['ssm_pct']}% skali sucho–mokro tej działki)")
        if not last["low_veg"]:
            txt += " – pod zwartym łanem pomiar orientacyjny"
        if used and abs(corr) >= 1:
            txt += (f"; bilans skorygowano o {corr:+.0f} mm – gleba "
                    f"{'wilgotniejsza' if corr > 0 else 'suchsza'}, niż wynikało z opadów i parowania")
        elif used:
            txt += "; potwierdza stan z bilansu wodnego"
        else:
            txt += "; nie zmienia bilansu (kontrola jakości)"
        out["short"] = txt + "."
        out["label"] = out["short"]
    out["series"] = [{"date": r["date"], "orbit": r["orbit"], "ssm": round(r["ssm"], 3),
                      "swi": round(r["swi"], 3) if r["swi"] is not None else None, "low_veg": r["low_veg"],
                      "target_rel": r.get("target_rel"), "gain": r.get("gain"),
                      "cross_ratio_db": r.get("cross_ratio_db")}
                     for r in recs if r.get("recent") and r["valid"]]
    return out


def _s1_chart(ret, c0, c1):
    if not ret.get("available"):
        return None
    pts = [None] * (c1 - c0)
    for r in ret["records"]:
        if r["valid"] and r.get("target_rel") is not None and c0 <= r["i"] < c1:
            pts[r["i"] - c0] = round(100 * r["target_rel"], 1)
    return pts if any(v is not None for v in pts) else None


def _diagnosis(situation: dict, causes: list[str], vul: dict) -> dict:
    """Card 1 of the simple view: one index on a 3-level colour scale, main causes, one-sentence history."""
    score = situation.get("score")
    level3 = None if score is None else ("ok" if score >= 60 else "watch" if score >= 40 else "alert")
    hist = None
    if vul.get("n_seasons"):
        yrs = vul.get("kbw_years_considered") or []
        nd = len(vul.get("kbw_drought_years") or [])
        n_y = len(yrs) or vul["n_seasons"]
        when = ("nie wystąpiła tu ani razu" if nd == 0 else "wystąpiła tu w 1 sezonie" if nd == 1 else
                f"wystąpiła tu w {nd} sezonach")
        hist = (f"W ostatnich {n_y} latach susza rolnicza (wg KBW) {when}"
                + (f"; najbardziej krytyczne miesiące: {vul['risk_period_text']}." if vul.get("risk_period_text")
                   else "."))
    return {"score": score, "label": situation.get("label"), "level": level3,
            "level_text": {"ok": "Woda wystarcza", "watch": "Obserwuj – zaczyna brakować",
                           "alert": "Brakuje wody"}.get(level3, "Brak danych"),
            "confidence": situation.get("confidence"), "causes": causes[:4], "history": hist}


def _irrigation_season(crop, vul: dict, wb_irr: dict, stage, ia: int, area: float) -> dict | None:
    """Seasonal water demand (median and dry year P80), source capacity and permit for card 3."""
    med, p80 = vul.get("irrigation_need_median_mm"), vul.get("irrigation_need_p80_mm")
    if med is None or p80 is None or vul.get("n_seasons", 0) < 3:
        return None
    eff = crop.irrigation_efficiency
    etc = np.asarray(wb_irr["etc"][:ia + 1], float)
    mask = np.asarray(stage[:ia + 1]) >= 0
    peak = None
    if mask.sum() > 30:
        roll = np.convolve(np.where(mask, etc, 0.0), np.ones(7) / 7, mode="same")
        peak = float(np.percentile(roll[mask], 95))  # design daily crop water use (7-day mean, P95)
    out = {"median_mm": med, "p80_mm": p80, "max_mm": vul.get("irrigation_need_max_mm"),
           "m3_ha_median": round(med * 10 / eff), "m3_ha_p80": round(p80 * 10 / eff),
           "m3_parcel_p80": round(p80 * 10 * area / eff), "efficiency": eff, "seasons": vul.get("n_seasons")}
    if peak:
        m3_day = peak / eff * 10 * area
        out.update(design_etc_mm_day=round(peak, 1), capacity_m3_day=round(m3_day, 1),
                   capacity_m3_h_10h=round(m3_day / 10, 1), permit_required=m3_day > 5,
                   permit_text=("Pobór powyżej 5 m³ na dobę nie jest zwykłym korzystaniem z wód – na nawadnianie "
                                "potrzebne jest pozwolenie wodnoprawne (Wody Polskie)." if m3_day > 5 else
                                "Pobór do 5 m³ na dobę mieści się w zwykłym korzystaniu z wód."),
                   permit_ref="Prawo wodne (Dz.U. 2017 poz. 1566 ze zm.), art. 33 i 389")
    out["profitability"] = (
        "Nawadnianie zbóż, rzepaku i strączkowych w Polsce rzadko się opłaca – najpierw retencja i agrotechnika."
        if crop.id in recommend.CEREAL_LIKE else
        "Dla ziemniaka, warzyw, truskawek i sadów nawadnianie zwykle zwraca się w latach suchych – policz koszt "
        "wody i energii na m³." if crop.id in recommend.POTATO | recommend.DRIP_CROPS else
        "Opłacalność zależy od ceny plonu oraz kosztu wody i energii na m³.")
    return out


def _side(parcel: dict, lon: float, lat: float) -> str:
    """Compass word for a point relative to the parcel centre (for the field checklist)."""
    import math
    lon0, lat0 = parcel["centroid"]
    az = (math.degrees(math.atan2((lon - lon0) * math.cos(math.radians(lat0)), lat - lat0)) + 360) % 360
    words = ["północnej", "północno-wschodniej", "wschodniej", "południowo-wschodniej", "południowej",
             "południowo-zachodniej", "zachodniej", "północno-zachodniej"]
    return words[int(((az + 22.5) % 360) // 45)]


def _field_checklist(parcel, terr, comp, nb, sat_latest, wbs) -> list[dict]:
    """3–4 things to check in the field (Tryb Polowy), from the analysis of this parcel."""
    from shapely.geometry import shape as _shape
    items = []
    feats = ((terr or {}).get("features") or {}).get("features", [])
    outlets = [f for f in feats if f["properties"].get("kind") == "outlet"]
    if outlets:
        lon, lat = outlets[0]["geometry"]["coordinates"][:2]
        items.append({"kind": "outlet", "lat": lat, "lon": lon,
                      "text": f"Sprawdź odpływ wody w {_side(parcel, lon, lat)} części działki (czerwony punkt na "
                              "mapie) – miejsce na pas buforowy lub bruzdę chłonną."})
    deps = [f for f in feats if f["properties"].get("kind") == "depression"]
    if deps:
        d = max(deps, key=lambda f: f["properties"].get("volume_m3", 0))
        c = _shape(d["geometry"]).centroid
        items.append({"kind": "depression", "lat": c.y, "lon": c.x,
                      "text": f"Zobacz zagłębienie w {_side(parcel, c.x, c.y)} części (ok. "
                              f"{d['properties'].get('volume_m3', 0)} m³) – czy po deszczu stoi tam woda?"})
    if (comp or {}).get("level") not in (None, "none"):
        items.append({"kind": "compaction", "text": "Zweryfikuj twardość gleby w koleinach i na uwrociach – "
                                                    "szpadlem lub penetrometrem na 25–35 cm."})
    near = [t["kind"] for t in (nb or {}).get("tuz", [])] + [w["kind"] for w in (nb or {}).get("waters", [])]
    if near:
        items.append({"kind": "neighborhood", "text": f"Zwróć uwagę na sąsiedztwo: {near[0]} – zostaw pas "
                                                      "buforowy i nie odprowadzaj tam wody z pola."})
    nd = rotation._ndmi_zone(sat_latest)
    if nd:
        items.append({"kind": "ndmi", "text": f"Porównaj rośliny w {nd['side_loc']} części działki – zdjęcie "
                                              "satelitarne pokazuje tam najniższe uwodnienie łanu."})
    if wbs.get("in_season"):
        items.append({"kind": "moisture", "text": f"Sprawdź wilgotność gleby na 15 i 30 cm – bilans pokazuje "
                                                  f"{wbs.get('rel_water_pct', 0):.0f}% wody dostępnej dla korzeni."})
    return items[:4]
