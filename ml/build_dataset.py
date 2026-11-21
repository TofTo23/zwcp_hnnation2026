"""Build the pre-training dataset for the hybrid soil-moisture forecaster.

For ~N locations over Polish agricultural land (regular grid, filtered with the IUNG soil-category WMS):
  * NASA POWER daily 2005-01-01 .. 2025-12-31: precipitation, Tmax, Tmin, RH, wind, radiation,
    GWETROOT, GWETTOP  -> FAO-56 PM ET0
  * IUNG-PIB soil drought-susceptibility category at the point
Saves ml/data/power_pl.npz (all series) – used by train.py (locally or on Google Colab).

Usage:  python ml/build_dataset.py --n 120
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import sys
import time
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.analysis.et0 import et0_penman_monteith  # noqa: E402

OUT = ROOT / "ml" / "data"
POWER = "https://power.larc.nasa.gov/api/temporal/daily/point"
IUNG = "https://sgeo.iung.pl/geoserver/Susza/wms"
START, END = dt.date(2005, 1, 1), dt.date(2025, 12, 31)
UA = {"User-Agent": "HydroPlon-ml-dataset/1.0 (hackathon prototype)"}


def iung_cat(c: httpx.Client, lat: float, lon: float) -> int:
    b = f"{lon - 0.002},{lat - 0.002},{lon + 0.002},{lat + 0.002}"
    r = c.get(IUNG, params={"SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetFeatureInfo",
                            "LAYERS": "Susza:katgl_landuse2024", "QUERY_LAYERS": "Susza:katgl_landuse2024",
                            "SRS": "EPSG:4326", "BBOX": b, "WIDTH": 5, "HEIGHT": 5, "X": 2, "Y": 2,
                            "INFO_FORMAT": "application/json"}, timeout=20)
    f = r.json()["features"]
    return int(f[0]["properties"]["GRAY_INDEX"]) if f else 0


def power(c: httpx.Client, lat: float, lon: float) -> dict:
    for attempt in range(4):
        try:
            r = c.get(POWER, params={
                "parameters": "PRECTOTCORR,T2M_MAX,T2M_MIN,RH2M,WS2M,ALLSKY_SFC_SW_DWN,GWETROOT,GWETTOP",
                "community": "AG", "longitude": f"{lon:.3f}", "latitude": f"{lat:.3f}",
                "start": START.strftime("%Y%m%d"), "end": END.strftime("%Y%m%d"), "format": "JSON"}, timeout=90)
            r.raise_for_status()
            js = r.json()
            par = js["properties"]["parameter"]
            keys = sorted(par["PRECTOTCORR"].keys())
            out = {k: np.array([v.get(d, -999) for d in keys], dtype=float) for k, v in par.items()}
            for k in out:
                out[k][out[k] <= -998] = np.nan
            out["elev"] = float(js["geometry"]["coordinates"][2])
            return out
        except Exception:  # noqa: BLE001
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("POWER failed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=120)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)
    lats = np.arange(49.4, 54.7, 0.25)
    lons = np.arange(14.5, 24.0, 0.35)
    grid = [(la, lo) for la in lats for lo in lons]
    rng.shuffle(grid)
    pts = []
    with httpx.Client(headers=UA) as c:
        for la, lo in grid:
            if len(pts) >= args.n:
                break
            try:
                cat = iung_cat(c, la, lo)
            except Exception:  # noqa: BLE001
                continue
            if cat in (1, 2, 3, 4, 5):
                pts.append((la, lo, cat))
        print(f"{len(pts)} agricultural points", flush=True)
        res = {}
        with cf.ThreadPoolExecutor(4) as ex:
            futs = {ex.submit(power, c, la, lo): (la, lo, cat) for la, lo, cat in pts}
            for i, f in enumerate(cf.as_completed(futs), 1):
                try:
                    res[futs[f]] = f.result()
                except Exception as e:  # noqa: BLE001
                    print("fail", futs[f], e)
                if i % 10 == 0:
                    print(f"POWER {i}/{len(pts)}", flush=True)
    n_days = (END - START).days + 1
    doy = np.array([(START + dt.timedelta(days=i)).timetuple().tm_yday for i in range(n_days)])
    keys = sorted(res)
    arr = {k: np.zeros((len(keys), n_days), dtype=np.float32) for k in
           ("precip", "tmax", "tmin", "et0", "gwet_root", "gwet_top")}
    meta = np.zeros((len(keys), 3), dtype=np.float32)
    for i, (la, lo, cat) in enumerate(keys):
        d = res[(la, lo, cat)]
        e, _ = et0_penman_monteith(d["T2M_MAX"], d["T2M_MIN"], la, doy, d["elev"], rs=d["ALLSKY_SFC_SW_DWN"],
                                   rh_mean=d["RH2M"], u2=d["WS2M"])
        arr["precip"][i], arr["tmax"][i], arr["tmin"][i] = d["PRECTOTCORR"], d["T2M_MAX"], d["T2M_MIN"]
        arr["et0"][i], arr["gwet_root"][i], arr["gwet_top"][i] = e, d["GWETROOT"], d["GWETTOP"]
        meta[i] = (la, lo, cat)
    np.savez_compressed(OUT / "power_pl.npz", doy=doy, start=np.array(START.isoformat()), meta=meta, **arr)
    (OUT / "dataset_meta.json").write_text(json.dumps({
        "source": "NASA POWER daily (MERRA-2), IUNG-PIB soil categories", "created": dt.datetime.now().isoformat(),
        "n_locations": len(keys), "period": [START.isoformat(), END.isoformat()]}, indent=1))
    print("saved", OUT / "power_pl.npz", len(keys))


if __name__ == "__main__":
    main()
