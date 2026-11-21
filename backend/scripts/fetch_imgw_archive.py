"""Download and pre-process the IMGW-PIB daily archive (public data, danepubliczne.imgw.pl).

Sources (all official measurements, Instytut Meteorologii i Gospodarki Wodnej - PIB):
  * dobowe/synop  - synoptic stations: Tmax, Tmin, Tmean, precipitation, sunshine, wind, vapour pressure
  * dobowe/klimat - climatological stations: Tmax, Tmin, Tmean, precipitation
  * dobowe/opad   - precipitation posts: daily precipitation
Station coordinates come from the IMGW API (https://danepubliczne.imgw.pl/api/data/meteo).

Output (backend/data/imgw/):
  imgw_daily.npz  - compact daily matrices [day x station]
  meta.json       - download date, coverage, licence note

Re-run any time to refresh (raw zips are cached in backend/data/raw/imgw; recent years are
re-downloaded because IMGW publishes the current year month by month).

Usage:  python backend/scripts/fetch_imgw_archive.py --start-year 2005
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import datetime as dt
import io
import json
import re
import sys
import zipfile
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.analysis.et0 import et0_penman_monteith, wind_to_2m  # noqa: E402

BASE = "https://danepubliczne.imgw.pl/data/dane_pomiarowo_obserwacyjne/dane_meteorologiczne/dobowe/"
METEO_API = "https://danepubliczne.imgw.pl/api/data/meteo"
RAW = ROOT / "data" / "raw" / "imgw"
OUT = ROOT / "data" / "imgw"
UA = {"User-Agent": "hydroplon-prototype/1.0 (hackathon; public data download)"}


def list_dir(client: httpx.Client, url: str) -> list[str]:
    r = client.get(url, timeout=60)
    r.raise_for_status()
    return [h for h in re.findall(r'href="([^"?/][^"]*)"', r.text) if not h.startswith("http")]


def years_of(entry: str) -> list[int]:
    m = re.fullmatch(r"(\d{4})(?:_(\d{4}))?/", entry)
    if not m:
        return []
    a = int(m.group(1))
    b = int(m.group(2) or a)
    return list(range(a, b + 1))


def collect_urls(client: httpx.Client, kind: str, start_year: int) -> list[str]:
    urls = []
    for entry in list_dir(client, BASE + kind + "/"):
        ys = years_of(entry)
        if not ys or max(ys) < start_year:
            continue
        for f in list_dir(client, BASE + kind + "/" + entry):
            if f.lower().endswith(".zip"):
                urls.append(BASE + kind + "/" + entry + f)
    return urls


def download(client: httpx.Client, url: str, current_year: int) -> Path:
    rel = url[len(BASE):]
    dst = RAW / rel
    year_match = re.search(r"/(\d{4})(?:_\d{4})?/", "/" + rel)
    fresh_needed = year_match and int(year_match.group(1)) >= current_year - 1
    if dst.exists() and dst.stat().st_size > 0 and not fresh_needed:
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(4):
        try:
            r = client.get(url, timeout=120)
            r.raise_for_status()
            dst.write_bytes(r.content)
            return dst
        except Exception:  # noqa: BLE001
            if attempt == 3:
                raise
    return dst


def val(v: str, status: str, zero_if_absent: bool = False) -> float:
    status = (status or "").strip()
    if status == "8" or status.upper() == "Z":
        return np.nan
    if status == "9":
        return 0.0 if zero_if_absent else np.nan
    v = (v or "").strip()
    if not v:
        return np.nan
    try:
        return float(v)
    except ValueError:
        return np.nan


def parse_zip(path: Path):
    """Yield (kind, row) where kind in s_d, s_d_t, k_d, o_d."""
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return
    for name in z.namelist():
        base = Path(name).name.lower()
        if base.startswith("s_d_t_"):
            kind = "s_d_t"
        elif base.startswith("s_d_"):
            kind = "s_d"
        elif base.startswith("k_d_t_"):
            continue
        elif base.startswith("k_d_"):
            kind = "k_d"
        elif base.startswith("o_d_"):
            kind = "o_d"
        else:
            continue
        with z.open(name) as fh:
            for row in csv.reader(io.TextIOWrapper(fh, encoding="cp1250", errors="replace")):
                if len(row) >= 8:
                    yield kind, row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start-year", type=int, default=2005)
    args = ap.parse_args()
    today = dt.date.today()
    OUT.mkdir(parents=True, exist_ok=True)

    with httpx.Client(headers=UA, follow_redirects=True) as client:
        stations = client.get(METEO_API, timeout=60).json()
        coords = {}
        for s in stations:
            try:
                coords[s["kod_stacji"]] = (
                    float(s["lat"]),
                    float(s["lon"]),
                    float(s.get("wysokosc_npm") or 100),
                    s["nazwa_stacji"],
                )
            except (TypeError, ValueError, KeyError):
                pass
        urls = []
        for kind in ("synop", "klimat", "opad"):
            u = collect_urls(client, kind, args.start_year)
            print(f"{kind}: {len(u)} files", flush=True)
            urls += u
        paths = []
        with cf.ThreadPoolExecutor(8) as ex:
            futs = {ex.submit(download, client, u, today.year): u for u in urls}
            for i, f in enumerate(cf.as_completed(futs), 1):
                try:
                    paths.append(f.result())
                except Exception as e:  # noqa: BLE001
                    print("FAILED", futs[f], e, flush=True)
                if i % 100 == 0:
                    print(f"downloaded {i}/{len(urls)}", flush=True)

    d0 = dt.date(args.start_year, 1, 1)
    # records: code -> {var: {day_index: value}}
    data: dict[str, dict[str, dict[int, float]]] = {}
    kinds_of: dict[str, set] = {}

    def put(code, var, di, x):
        if np.isnan(x):
            return
        data.setdefault(code, {}).setdefault(var, {})[di] = x

    for p in paths:
        for kind, r in parse_zip(p):
            try:
                day = dt.date(int(r[2]), int(r[3]), int(r[4]))
            except ValueError:
                continue
            if day < d0:
                continue
            di = (day - d0).days
            code = r[0].strip()
            kinds_of.setdefault(code, set()).add(kind)
            if kind == "s_d":
                put(code, "tmax", di, val(r[5], r[6]))
                put(code, "tmin", di, val(r[7], r[8]))
                put(code, "tmean", di, val(r[9], r[10]))
                put(code, "precip", di, val(r[13], r[14], zero_if_absent=True))
                if len(r) > 21:
                    put(code, "sunshine", di, val(r[20], r[21], zero_if_absent=True))
            elif kind == "s_d_t":
                put(code, "wind10", di, val(r[7], r[8]))
                put(code, "vp_hpa", di, val(r[11], r[12]))
                put(code, "rh", di, val(r[13], r[14]))
            elif kind == "k_d":
                put(code, "tmax", di, val(r[5], r[6]))
                put(code, "tmin", di, val(r[7], r[8]))
                put(code, "tmean", di, val(r[9], r[10]))
                put(code, "precip", di, val(r[13], r[14], zero_if_absent=True))
            elif kind == "o_d":
                put(code, "precip", di, val(r[5], r[6], zero_if_absent=True))

    last_day = max((max(v["precip"].keys()) for v in data.values() if "precip" in v), default=0)
    ndays = last_day + 1
    dates = np.array([(d0 + dt.timedelta(days=i)).toordinal() for i in range(ndays)], dtype=np.int32)
    doy = np.array([(d0 + dt.timedelta(days=i)).timetuple().tm_yday for i in range(ndays)])

    codes = sorted(c for c in data if c in coords)
    missing_coords = sorted(c for c in data if c not in coords)
    print(f"stations with data: {len(data)}, with coordinates: {len(codes)}", flush=True)

    def matrix(var, subset):
        m = np.full((ndays, len(subset)), np.nan, dtype=np.float32)
        for j, c in enumerate(subset):
            for di, x in data[c].get(var, {}).items():
                if di < ndays:
                    m[di, j] = x
        return m

    p_codes = [c for c in codes if "precip" in data[c] and len(data[c]["precip"]) > 300]
    t_codes = [c for c in codes if "tmax" in data[c] and len(data[c]["tmax"]) > 300]
    s_codes = [c for c in t_codes if "s_d" in kinds_of.get(c, set())]

    precip = matrix("precip", p_codes)
    tmax = matrix("tmax", t_codes)
    tmin = matrix("tmin", t_codes)
    # ET0 at synoptic stations (FAO-56 PM with documented missing-data procedures)
    s_tmax, s_tmin = matrix("tmax", s_codes), matrix("tmin", s_codes)
    s_sun, s_wind, s_vp = matrix("sunshine", s_codes), matrix("wind10", s_codes), matrix("vp_hpa", s_codes)
    et0 = np.full_like(s_tmax, np.nan)
    et0_quality = np.zeros_like(s_tmax, dtype=np.uint8)  # bit0 humidity est., bit1 radiation est., bit2 wind est.
    for j, c in enumerate(s_codes):
        lat, lon, elev, _ = coords[c]
        e, fl = et0_penman_monteith(
            s_tmax[:, j], s_tmin[:, j], lat, doy, elev,
            sunshine_h=s_sun[:, j], ea=s_vp[:, j] / 10.0, u2=wind_to_2m(s_wind[:, j]),
        )
        et0[:, j] = e
        et0_quality[:, j] = (
            fl["humidity_estimated"].astype(np.uint8)
            | (fl["radiation_estimated"].astype(np.uint8) << 1)
            | (fl["wind_estimated"].astype(np.uint8) << 2)
        )

    def meta_arr(subset):
        return (
            np.array([coords[c][0] for c in subset], dtype=np.float32),
            np.array([coords[c][1] for c in subset], dtype=np.float32),
            np.array([coords[c][2] for c in subset], dtype=np.float32),
            np.array([coords[c][3] for c in subset]),
            np.array(subset),
        )

    pl = meta_arr(p_codes)
    tl = meta_arr(t_codes)
    sl = meta_arr(s_codes)
    np.savez_compressed(
        OUT / "imgw_daily.npz",
        dates=dates,
        p_lat=pl[0], p_lon=pl[1], p_elev=pl[2], p_name=pl[3], p_code=pl[4], precip=precip,
        t_lat=tl[0], t_lon=tl[1], t_elev=tl[2], t_name=tl[3], t_code=tl[4], tmax=tmax, tmin=tmin,
        s_lat=sl[0], s_lon=sl[1], s_elev=sl[2], s_name=sl[3], s_code=sl[4], et0=et0, et0_quality=et0_quality,
    )

    def last_valid(m):
        ok = np.where(np.isfinite(m).any(axis=1))[0]
        return (d0 + dt.timedelta(days=int(ok[-1]))).isoformat() if len(ok) else None

    meta = {
        "source": "IMGW-PIB, dane publiczne (https://danepubliczne.imgw.pl), dobowe: synop, klimat, opad",
        "licence": "Źródłem pochodzenia danych jest Instytut Meteorologii i Gospodarki Wodnej – Państwowy Instytut Badawczy. "
                   "Dane przetworzone (interpolacja, ET0 FAO-56).",
        "downloaded_at": dt.datetime.now().isoformat(timespec="seconds"),
        "period_start": d0.isoformat(),
        "last_precip_day": last_valid(precip),
        "last_temperature_day": last_valid(tmax),
        "last_et0_day": last_valid(et0),
        "n_precip_stations": len(p_codes),
        "n_temperature_stations": len(t_codes),
        "n_synop_stations": len(s_codes),
        "n_files": len(paths),
        "stations_without_coordinates_skipped": len(missing_coords),
    }
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
