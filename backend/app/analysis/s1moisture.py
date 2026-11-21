"""Soil moisture from Sentinel-1 backscatter (change detection) and its assimilation into the FAO-56 balance.

1. Surface soil moisture SSM (0–1) – TU Wien change detection (Wagner et al. 1999, RSE 70:191; Bauer-Marschallinger
   et al. 2019, IEEE TGRS 57:520 – basis of the Copernicus Sentinel-1 SSM 1 km product): the parcel's own dry and
   wet references are the 5th / 95th percentile of VV γ0 over 3 years, after removing the mean offset of each
   relative orbit (different viewing geometry); SSM = (σ0 − σdry) / (σwet − σdry).
   Excluded: frozen soil and snow (Tmin ≤ −1 °C or Tmax ≤ 1 °C on the acquisition day, snow in the balance).
2. Vegetation – a canopy adds its own backscatter and masks the soil; the cross-polarisation ratio VH − VV [dB]
   grows with vegetation (Vreugdenhil et al. 2018, Remote Sens. 10:1396). Field check on 8 Polish parcels
   (3 years, 236–339 acquisitions each, vs NASA POWER GWETROOT): median r = 0.21 over all acquisitions and
   −0.17 in May–September (canopy dominates), but 0.41 on the 30 % of acquisitions with the lowest VH − VV of
   the parcel. Hence references, SWI and assimilation use only these "soil-visible" acquisitions (threshold
   relative to the parcel – absolute VH − VV levels differ between fields); the rest is shown for information.
3. Root-zone index SWI – exponential filter (Wagner et al. 1999; Albergel et al. 2008, HESS 12:1323), T = 10 d.
4. Assimilation – SWI is rescaled to the model's root-zone relative water by CDF (quantile) matching on common
   dates (Reichle & Koster 2004, GRL 31:L19501). Quality gate: correlation radar–balance over 3 years ≥ 0.3,
   otherwise the parcel's radar signal is judged dominated by vegetation/tillage and not assimilated.
   On each low-vegetation acquisition of the last 60 days the root-zone storage is nudged towards the
   observation: wr += K·(target − rel)·TAW_r, K = 0.35 (0.175 with a weak dry/wet contrast) – a constant-gain
   Kalman-type update, as in Sentinel-1 assimilation into FAO-56 by Laluet et al. 2024 (Agric. Water Manag.
   293:108704).
"""
from __future__ import annotations

import datetime as dt

import numpy as np

T_SWI = 10.0
WINDOW_DAYS = 60
MIN_VALID = 15
SOIL_VISIBLE_Q = 30  # percentile of the parcel's VH − VV below which the soil dominates the signal
R_MIN = 0.3
K_SOIL = 0.35


def vegetation_label(low_veg: bool | None) -> str:
    if low_veg is None:
        return "nieznana"
    return ("niska roślinność / goła gleba – radar dobrze widzi glebę" if low_veg else
            "zwarta roślinność – sygnał gleby częściowo zakryty przez łan (tylko informacyjnie)")


def retrieve(obs: list[dict], dates: list[dt.date], tmin: np.ndarray, tmax: np.ndarray,
             snow: np.ndarray | None = None) -> dict:
    start = dates[0]
    n = len(dates)
    recs = []
    for o in obs:
        i = (dt.date.fromisoformat(o["date"]) - start).days
        if not 0 <= i < n or o.get("vv_db") is None:
            continue
        frozen = bool(tmin[i] <= -1.0 or tmax[i] <= 1.0 or (snow is not None and snow[i] > 1.0))
        cr = o["vh_db"] - o["vv_db"] if o.get("vh_db") is not None else None
        recs.append({**o, "i": i, "valid": not frozen, "reason": "mróz/śnieg" if frozen else None,
                     "cross_ratio_db": round(cr, 2) if cr is not None else None})
    valid = [r for r in recs if r["valid"]]
    crs = [r["cross_ratio_db"] for r in valid if r["cross_ratio_db"] is not None]
    cr_thr = float(np.percentile(crs, SOIL_VISIBLE_Q)) if len(crs) >= MIN_VALID else None
    for r in recs:
        r["low_veg"] = bool(cr_thr is not None and r["cross_ratio_db"] is not None and r["cross_ratio_db"] < cr_thr)
    if len(valid) < MIN_VALID:
        return {"available": False, "n_total": len(recs), "n_valid": len(valid),
                "reason": f"za mało obserwacji radarowych bez mrozu i śniegu ({len(valid)} < {MIN_VALID})"}
    med = float(np.median([r["vv_db"] for r in valid]))
    off = {}
    for orb in {r["orbit"] for r in valid}:
        v = [r["vv_db"] for r in valid if r["orbit"] == orb]
        off[orb] = float(np.median(v)) - med if len(v) >= 5 else 0.0
    for r in recs:
        r["vv_corr"] = r["vv_db"] - off.get(r["orbit"], 0.0)
    soil_obs = [r for r in valid if r["low_veg"]]
    ref = soil_obs if len(soil_obs) >= MIN_VALID else valid
    vc = np.array([r["vv_corr"] for r in ref])
    dry, wet = float(np.percentile(vc, 5)), float(np.percentile(vc, 95))
    rng = max(wet - dry, 1e-6)
    for r in recs:
        r["ssm"] = float(np.clip((r["vv_corr"] - dry) / rng, 0, 1)) if r["valid"] else None
    # SWI from soil-dominated acquisitions only (same-day acquisitions averaged)
    by_day: dict[int, list] = {}
    for r in soil_obs:
        by_day.setdefault(r["i"], []).append(r)
    swi, kn, last_i, count = None, 1.0, None, 0
    for i in sorted(by_day):
        ssm = float(np.mean([r["ssm"] for r in by_day[i]]))
        if swi is None:
            swi, kn = ssm, 1.0
        else:
            kn = kn / (kn + np.exp(-(i - last_i) / T_SWI))
            swi = swi + kn * (ssm - swi)
        last_i = i
        count += 1
        for r in by_day[i]:
            r["swi"] = float(swi)
            r["swi_warm"] = count >= 3
    for r in recs:
        r.setdefault("swi", None)
        r.setdefault("swi_warm", False)
    return {"available": True, "records": recs, "dry_db": round(dry, 2), "wet_db": round(wet, 2),
            "range_db": round(wet - dry, 2), "orbit_offsets_db": {str(k): round(v, 2) for k, v in off.items()},
            "references": "niska roślinność" if ref is soil_obs else "wszystkie obserwacje",
            "cr_threshold_db": round(cr_thr, 2) if cr_thr is not None else None,
            "n_total": len(recs), "n_valid": len(valid), "n_soil": len(soil_obs)}


def targets(ret: dict, rel_model: np.ndarray, D_index: int, window: int = WINDOW_DAYS):
    """Observation targets {day index: (relative water 0-1, gain K)} for the last `window` days + diagnostics."""
    if not ret.get("available"):
        return {}, {"used": False, "reason": ret.get("reason")}
    pairs = [(r["swi"], float(rel_model[r["i"]])) for r in ret["records"]
             if r["valid"] and r["low_veg"] and r["swi_warm"] and np.isfinite(rel_model[r["i"]])]
    if len(pairs) < MIN_VALID:
        return {}, {"used": False, "n_pairs": len(pairs),
                    "reason": f"za mało obserwacji gleby bez zwartej roślinności ({len(pairs)} < {MIN_VALID}) – "
                              "radar pokazany informacyjnie"}
    o, m = np.array(pairs).T
    sd_o, sd_m = float(o.std()), float(m.std())
    if sd_o < 0.02:
        return {}, {"used": False, "reason": "zbyt mała zmienność sygnału radarowego"}
    if sd_m < 0.01:
        return {}, {"used": False, "reason": "bilans bez zmienności w okresie obserwacji (gleba stale pełna)"}
    r_corr = float(np.corrcoef(o, m)[0, 1])
    base = {"n_pairs": len(pairs), "r_swi_model": round(r_corr, 2)}
    if not np.isfinite(r_corr) or r_corr < R_MIN:
        return {}, {**base, "used": False,
                    "reason": f"radar słabo zgodny z bilansem na tej działce (r = {r_corr:.2f} < {R_MIN})".replace(".", ",")
                              + " – sygnał "
                              "zdominowany przez roślinność lub uprawę gleby; pokazano informacyjnie"}
    o_sorted = np.sort(o)

    def to_model(swi: float) -> float:
        # CDF (quantile) matching: same non-exceedance probability in the model climatology – handles the
        # model saturating at field capacity, which a linear mean/std rescaling cannot
        q = (np.searchsorted(o_sorted, swi, side="left") + np.searchsorted(o_sorted, swi, side="right")) / 2
        return float(np.quantile(m, np.clip(q / len(o_sorted), 0, 1)))

    sens = 1.0 if ret["range_db"] >= 2.0 else 0.5  # weak dry/wet contrast → less trust
    out: dict[int, tuple[float, float]] = {}
    for r in ret["records"]:
        if not (r["valid"] and r["low_veg"] and r["swi_warm"] and D_index - window < r["i"] <= D_index):
            continue
        tgt = float(np.clip(to_model(r["swi"]), 0.02, 1.0))
        k = K_SOIL * sens
        if r["i"] in out:  # two acquisitions on one day
            t0, k0 = out[r["i"]]
            out[r["i"]] = ((t0 + tgt) / 2, max(k0, k))
        else:
            out[r["i"]] = (tgt, k)
        r["target_rel"] = round(tgt, 3)
        r["gain"] = round(k, 2)
    diag = {**base, "used": bool(out),
            "rescale": {"method": "CDF matching", "mean_obs": round(float(o.mean()), 3), "sd_obs": round(sd_o, 3),
                        "mean_model": round(float(m.mean()), 3), "sd_model": round(sd_m, 3)},
            "n_updates": len(out),
            "reason": None if out else "w ostatnich 60 dniach brak obserwacji gleby bez zwartej roślinności"}
    return out, diag
