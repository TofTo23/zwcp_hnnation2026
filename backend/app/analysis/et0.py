"""Reference evapotranspiration (ET0) according to FAO Irrigation and Drainage Paper 56
(Allen, Pereira, Raes, Smith 1998), daily time step.

All functions are vectorised with numpy and accept arrays. Missing-data procedures follow
FAO-56 chapter 3:
  * missing humidity  -> ea estimated from Tmin (Tdew ~ Tmin, humid climate), eq. 48
  * missing wind      -> u2 = 2 m/s (global average), p. 63
  * missing radiation -> Hargreaves radiation formula with kRs = 0.16 (interior), eq. 50
"""
from __future__ import annotations

import numpy as np

GSC = 0.0820  # solar constant MJ m-2 min-1
SIGMA = 4.903e-9  # Stefan-Boltzmann MJ K-4 m-2 day-1


def sat_vp(t):
    """Saturation vapour pressure e°(T) [kPa], FAO-56 eq. 11."""
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def extraterrestrial_radiation(lat_deg, doy):
    """Ra [MJ m-2 day-1], FAO-56 eq. 21; also returns daylight hours N (eq. 34)."""
    phi = np.deg2rad(lat_deg)
    doy = np.asarray(doy, dtype=float)
    dr = 1 + 0.033 * np.cos(2 * np.pi / 365 * doy)
    delta = 0.409 * np.sin(2 * np.pi / 365 * doy - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(delta), -1, 1))
    ra = (24 * 60 / np.pi) * GSC * dr * (
        ws * np.sin(phi) * np.sin(delta) + np.cos(phi) * np.cos(delta) * np.sin(ws)
    )
    n_daylight = 24 / np.pi * ws
    return ra, n_daylight


def wind_to_2m(u, height=10.0):
    """FAO-56 eq. 47 – logarithmic wind profile."""
    return u * 4.87 / np.log(67.8 * height - 5.42)


def et0_penman_monteith(
    tmax,
    tmin,
    lat_deg,
    doy,
    elev_m=100.0,
    rs=None,
    sunshine_h=None,
    ea=None,
    rh_mean=None,
    u2=None,
):
    """Daily FAO-56 Penman-Monteith ET0 [mm/day] (eq. 6).

    Radiation: rs [MJ m-2 d-1] if given, else Angstrom from sunshine hours (eq. 35, a=0.25 b=0.50),
    else Hargreaves radiation (eq. 50). Humidity: ea [kPa] if given, else from rh_mean (eq. 19),
    else ea = e°(Tmin). Wind: u2 [m/s] at 2 m, default 2.0.
    Returns (et0, flags) where flags is a dict of booleans showing which fallbacks were used.
    """
    tmax = np.asarray(tmax, dtype=float)
    tmin = np.asarray(tmin, dtype=float)
    tmean = (tmax + tmin) / 2
    shape = np.broadcast(tmax, tmin).shape

    p = 101.3 * ((293 - 0.0065 * elev_m) / 293) ** 5.26  # eq. 7
    gamma = 0.000665 * p  # eq. 8
    delta = 4098 * sat_vp(tmean) / (tmean + 237.3) ** 2  # eq. 13
    es = (sat_vp(tmax) + sat_vp(tmin)) / 2  # eq. 12

    flags = {}
    # humidity
    ea_v = np.full(shape, np.nan)
    if ea is not None:
        ea_v = np.asarray(ea, dtype=float) * np.ones(shape)
    if rh_mean is not None:
        rh = np.asarray(rh_mean, dtype=float) * np.ones(shape)
        ea_v = np.where(np.isnan(ea_v), rh / 100.0 * es, ea_v)
    miss_h = np.isnan(ea_v)
    ea_v = np.where(miss_h, sat_vp(tmin), ea_v)
    flags["humidity_estimated"] = miss_h

    # radiation
    ra, n_day = extraterrestrial_radiation(lat_deg, doy)
    ra = ra * np.ones(shape)
    rs_v = np.full(shape, np.nan)
    if rs is not None:
        rs_v = np.asarray(rs, dtype=float) * np.ones(shape)
    if sunshine_h is not None:
        n = np.asarray(sunshine_h, dtype=float) * np.ones(shape)
        rs_ang = (0.25 + 0.50 * np.clip(n / n_day, 0, 1)) * ra
        rs_v = np.where(np.isnan(rs_v), rs_ang, rs_v)
    miss_r = np.isnan(rs_v)
    rs_v = np.where(miss_r, 0.16 * np.sqrt(np.clip(tmax - tmin, 0, None)) * ra, rs_v)
    flags["radiation_estimated"] = miss_r

    rso = (0.75 + 2e-5 * elev_m) * ra  # eq. 37
    rns = (1 - 0.23) * rs_v  # eq. 38
    ratio = np.clip(np.where(rso > 0, rs_v / rso, 0.5), 0.25, 1.0)
    rnl = (
        SIGMA
        * ((tmax + 273.16) ** 4 + (tmin + 273.16) ** 4)
        / 2
        * (0.34 - 0.14 * np.sqrt(np.clip(ea_v, 0, None)))
        * (1.35 * ratio - 0.35)
    )  # eq. 39
    rn = rns - rnl

    # wind
    u2_v = np.full(shape, np.nan) if u2 is None else np.asarray(u2, dtype=float) * np.ones(shape)
    miss_w = np.isnan(u2_v)
    u2_v = np.where(miss_w, 2.0, u2_v)
    flags["wind_estimated"] = miss_w

    num = 0.408 * delta * rn + gamma * (900 / (tmean + 273)) * u2_v * (es - ea_v)
    den = delta + gamma * (1 + 0.34 * u2_v)
    et0 = np.clip(num / den, 0, None)
    et0 = np.where(np.isnan(tmax) | np.isnan(tmin), np.nan, et0)
    return et0, flags


def et0_hargreaves(tmax, tmin, lat_deg, doy):
    """Hargreaves-Samani ET0 (FAO-56 eq. 52) – only as a last-resort fallback."""
    tmax = np.asarray(tmax, dtype=float)
    tmin = np.asarray(tmin, dtype=float)
    ra, _ = extraterrestrial_radiation(lat_deg, doy)
    tmean = (tmax + tmin) / 2
    return np.clip(0.0023 * (tmean + 17.8) * np.sqrt(np.clip(tmax - tmin, 0, None)) * 0.408 * ra, 0, None)
