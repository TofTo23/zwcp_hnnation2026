"""Feature engineering shared by training (ml/) and inference (backend) – single source of truth to avoid
train/serve skew.

Target: root-zone soil wetness (NASA POWER GWETROOT, MERRA-2 catchment model, 0-1) for the next H days.
Inputs:
  past (L days):   GWETROOT, GWETTOP, P, ET0, Tmax, Tmin, physics bucket relative water, sin/cos(DOY)
  future (H days): P, ET0, Tmax, Tmin, physics bucket projection, sin/cos(DOY)   (weather forecast)
  static:          IUNG soil category one-hot (I-IV, organic), lat, lon (normalised)
"""
from __future__ import annotations

import numpy as np

L = 60
H = 14
PAST_CH = ["gwet_root", "gwet_top", "precip", "et0", "tmax", "tmin", "phys", "doy_sin", "doy_cos"]
FUT_CH = ["precip", "et0", "tmax", "tmin", "phys", "doy_sin", "doy_cos"]
N_STATIC = 7
WOD_MID = {1: 100.0, 2: 150.0, 3: 186.0, 4: 230.0, 5: 250.0}


def bucket_rel_water(precip: np.ndarray, et0: np.ndarray, taw: float, kc: float = 0.9, p: float = 0.5,
                     init: float = 1.0) -> np.ndarray:
    """Very simple FAO-56-style bucket (reference crop) – physics feature for the neural model."""
    n = len(precip)
    out = np.empty(n)
    w = init * taw
    raw = p * taw
    for i in range(n):
        w = min(w + max(precip[i], 0.0), taw)
        dr = taw - w
        ks = 1.0 if dr <= raw else max((taw - dr) / ((1 - p) * taw), 0.0)
        w = max(w - ks * kc * max(et0[i], 0.0), 0.0)
        out[i] = w / taw
    return out


def doy_feats(doy: np.ndarray):
    a = 2 * np.pi * doy / 365.25
    return np.sin(a), np.cos(a)


def static_vec(soil_cat: int | None, lat: float, lon: float) -> np.ndarray:
    v = np.zeros(N_STATIC, dtype=np.float32)
    if soil_cat in (1, 2, 3, 4, 5):
        v[soil_cat - 1] = 1.0
    v[5] = (lat - 52.0) / 2.0
    v[6] = (lon - 19.0) / 3.0
    return v


def build_window(series: dict, t: int, norm: dict) -> tuple[np.ndarray, np.ndarray]:
    """series: dict of full-length arrays (keys of PAST_CH/FUT_CH); t = index of the last observed day.
    Returns normalised past [L, C] and future [H, C] arrays."""
    past = np.stack([series[c][t - L + 1:t + 1] for c in PAST_CH], axis=1).astype(np.float32)
    fut = np.stack([series[c][t + 1:t + 1 + H] for c in FUT_CH], axis=1).astype(np.float32)
    for j, c in enumerate(PAST_CH):
        if c in norm:
            past[:, j] = (past[:, j] - norm[c][0]) / norm[c][1]
    for j, c in enumerate(FUT_CH):
        if c in norm:
            fut[:, j] = (fut[:, j] - norm[c][0]) / norm[c][1]
    return np.nan_to_num(past), np.nan_to_num(fut)


def make_series(precip, et0, tmax, tmin, gwet_root, gwet_top, doy, soil_cat) -> dict:
    taw = WOD_MID.get(soil_cat or 3, 186.0) * 0.6  # ~ effective root zone of a reference crop (0.6 m)
    s, c = doy_feats(doy)
    return {
        "gwet_root": gwet_root, "gwet_top": gwet_top, "precip": precip, "et0": et0, "tmax": tmax, "tmin": tmin,
        "phys": bucket_rel_water(np.nan_to_num(precip), np.nan_to_num(et0), taw), "doy_sin": s, "doy_cos": c,
    }
