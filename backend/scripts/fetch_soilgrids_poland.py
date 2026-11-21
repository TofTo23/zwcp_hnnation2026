"""Extract the Poland window from ISRIC SoilGrids 2.0 aggregated 1 km layers (CC BY 4.0).

Reads only the Poland window from the global Cloud-Optimised GeoTIFFs over HTTP:
  https://files.isric.org/soilgrids/latest/data_aggregated/1000m/{prop}/{prop}_{depth}_mean_1000.tif
Stores backend/data/soilgrids/soilgrids_pl_1km.npz (int16, native Homolosine grid) + meta.json.
At runtime the parcel point is projected to the same grid -> instant lookup, no dependency on the
(rate-limited, slow) SoilGrids REST API.
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import json
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.windows import from_bounds

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "soilgrids"
URL = "/vsicurl/https://files.isric.org/soilgrids/latest/data_aggregated/1000m/{p}/{p}_{d}_mean_1000.tif"
PROPS = ("sand", "clay", "soc")
DEPTHS = ("0-5cm", "5-15cm", "15-30cm", "30-60cm", "60-100cm", "100-200cm")
PL_BOUNDS = (13.8, 48.9, 24.4, 55.0)  # lon/lat


def read(p, d):
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="60", GDAL_HTTP_MAX_RETRY="4"):
        with rasterio.open(URL.format(p=p, d=d)) as s:
            tr = Transformer.from_crs(4326, s.crs, always_xy=True)
            xs, ys = [], []
            for lon in np.linspace(PL_BOUNDS[0], PL_BOUNDS[2], 25):
                for lat in np.linspace(PL_BOUNDS[1], PL_BOUNDS[3], 25):
                    x, y = tr.transform(lon, lat)
                    xs.append(x)
                    ys.append(y)
            win = from_bounds(min(xs), min(ys), max(xs), max(ys), s.transform).round_offsets().round_lengths()
            a = s.read(1, window=win)
            return a.astype(np.int16), s.window_transform(win), s.crs.to_wkt(), s.nodata


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = {(p, d): None for p in PROPS for d in DEPTHS}
    with cf.ThreadPoolExecutor(4) as ex:
        futs = {ex.submit(read, p, d): (p, d) for (p, d) in jobs}
        for f in cf.as_completed(futs):
            jobs[futs[f]] = f.result()
            print("ok", futs[f], jobs[futs[f]][0].shape, flush=True)
    any_ = next(iter(jobs.values()))
    tr, crs, nod = any_[1], any_[2], any_[3]
    arrays = {f"{p}_{d}": jobs[(p, d)][0] for (p, d) in jobs}
    np.savez_compressed(OUT / "soilgrids_pl_1km.npz", transform=np.array(tr)[:6], crs=np.array(crs),
                        nodata=np.array(nod if nod is not None else -32768), **arrays)
    meta = {"source": "ISRIC SoilGrids 2.0, aggregated 1000 m mean (https://files.isric.org/soilgrids/latest/)",
            "licence": "CC BY 4.0 – Poggio et al. 2021, SOIL 7:217-240",
            "downloaded_at": dt.datetime.now().isoformat(timespec="seconds"),
            "properties": list(PROPS), "depths": list(DEPTHS),
            "units": "sand/clay: g/kg*... (d_factor 10 -> %), soc: dg/kg (d_factor 10 -> g/kg)"}
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(meta)


if __name__ == "__main__":
    main()
