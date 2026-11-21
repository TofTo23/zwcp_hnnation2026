"""Benchmark of soil-moisture forecasting approaches – identical data, split, inputs horizon and metrics.

Task: 14-day forecast of root-zone soil wetness (NASA POWER GWETROOT, 0-1) for 120 agricultural locations in
Poland; known future weather (P, ET0, Tmax, Tmin) as covariates.  Split by time (no leakage):
train 2005-2019, validation 2020-2022 (early stopping, interval calibration), test 2023-2025 (all issue days).

Compared approaches
  persistence     – y(t+h) = y(t); 80 % interval from validation residual quantiles (baseline)
  wb              – FAO-56 bucket water balance initialised from the observed state (data assimilation),
                    linear calibration per location (physics only)
  lgb / xgb / cat – stand-alone gradient boosting (LightGBM / XGBoost / CatBoost), quantile losses,
                    meteo + lag features only (no physics)
  hyb_lgb/hyb_cat – hybrid: water-balance forecast as base + gradient boosting of its residual
                    (physics features as inputs)
  tft             – Temporal Fusion Transformer (Lim et al. 2021), same inputs as the production network
  dlstm           – production architecture DLinear + LSTM + temporal attention, retrained here
  dlstm_prod      – production weights (backend/data/model/hydroplon_forecaster.pt) evaluated on the same test

Metrics (GWETROOT scale, all 14 horizons pooled; NSE / KGE per location, median over locations):
  RMSE, MAPE (denominator max(|y|, 0.01)), MASE (scale: in-sample 1-day naive MAE per location, 2005-2019),
  NSE, KGE (Gupta et al. 2009), pinball loss (mean of q = 0.1/0.5/0.9), PICP and MPIW of the 80 % interval,
  recall / precision / F1 of the class "high drought risk" = soil wetness below the location's 20th
  percentile for that calendar day (±15 d, 2005-2019; ≈ USDM D1+), decided from q50.
  Time: training wall-clock [s] and inference latency for one parcel (one 14-day forecast) on CPU [ms].

Usage
  python ml/benchmark.py --profile quick                    # CPU smoke run, reduced training budget
  python ml/benchmark.py --profile full --device auto       # Google Colab Pro GPU – final numbers
  python ml/benchmark.py --models lgb,hyb_lgb,tft           # subset of models
Outputs: ml/results/benchmark_<profile>.json and .md
"""
from __future__ import annotations

import argparse
import datetime as dt
import gc
import json
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ml"))
from app.ml.features import FUT_CH, H, L, PAST_CH, WOD_MID, make_series, static_vec  # noqa: E402

DATA = ROOT / "ml" / "data" / "power_pl.npz"
RES = ROOT / "ml" / "results"
PROD = ROOT / "backend" / "data" / "model"
QS = (0.1, 0.5, 0.9)
MAPE_EPS = 0.01
DROUGHT_PCT = 20
ALL_MODELS = ["persistence", "wb", "lgb", "xgb", "cat", "hyb_lgb", "hyb_cat", "tft", "dlstm", "dlstm_prod"]
NAMES = {
    "persistence": "Persystencja (bazowy)",
    "wb": "Bilans wodny FAO-56 (asymilacja stanu)",
    "lgb": "LightGBM (samodzielny)",
    "xgb": "XGBoost (samodzielny)",
    "cat": "CatBoost (samodzielny)",
    "hyb_lgb": "Hybryda: bilans wodny + LightGBM",
    "hyb_cat": "Hybryda: bilans wodny + CatBoost",
    "tft": "Temporal Fusion Transformer",
    "dlstm": "DLinear + LSTM + atencja (ponowny trening)",
    "dlstm_prod": "DLinear + LSTM + atencja (wagi produkcyjne)",
}
PROFILES = {
    "quick": dict(gbm_stride=6, gbm_h=3, gbm_lr=0.1, gbm_rounds=800, val_stride=7, nn_stride=6, nn_epochs=4,
                  nn_batch=512, tft_d=32, patience=2),
    "full": dict(gbm_stride=2, gbm_h=4, gbm_lr=0.05, gbm_rounds=3000, val_stride=3, nn_stride=1, nn_epochs=25,
                 nn_batch=1024, tft_d=64, patience=3),
}


def log(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)


# ----------------------------------------------------------------------------------------------- data
class Data:
    def __init__(self):
        z = np.load(DATA)
        start = dt.date.fromisoformat(str(z["start"]))
        self.meta = z["meta"]
        self.n_loc, self.n_days = z["precip"].shape
        self.dates = [start + dt.timedelta(days=i) for i in range(self.n_days)]
        self.t_tr = self.dates.index(dt.date(2019, 12, 31))
        self.t_va = self.dates.index(dt.date(2022, 12, 31))
        self.doy = z["doy"].astype(int)
        self.cat = self.meta[:, 2].astype(int)
        self.series = [make_series(z["precip"][i], z["et0"][i], z["tmax"][i], z["tmin"][i], z["gwet_root"][i],
                                   z["gwet_top"][i], z["doy"], int(self.cat[i])) for i in range(self.n_loc)]
        st = lambda k: np.stack([s[k] for s in self.series]).astype(np.float64)  # noqa: E731
        self.g, self.gt, self.phys = st("gwet_root"), st("gwet_top"), st("phys")
        self.P, self.E = np.nan_to_num(st("precip")), np.nan_to_num(st("et0"))
        self.tx = np.nan_to_num(st("tmax"))
        self.stat = np.stack([static_vec(int(m[2]), float(m[0]), float(m[1])) for m in self.meta])
        cs = lambda a: np.concatenate([np.zeros((self.n_loc, 1)), np.cumsum(a, 1)], 1)  # noqa: E731
        self.cP, self.cE, self.cT = cs(self.P), cs(self.E), cs(self.tx)
        gtr = self.g[:, :self.t_tr + 1]
        # climatology of the training period (no leakage): mean and drought threshold for each calendar day
        self.clim = np.zeros((self.n_loc, 367))
        self.thr = np.zeros((self.n_loc, 367))
        dtr = self.doy[:self.t_tr + 1]
        for d in range(1, 367):
            dist = np.abs(dtr - d)
            m = np.minimum(dist, 365 - dist) <= 15
            self.clim[:, d] = np.nanmean(gtr[:, m], 1)
            self.thr[:, d] = np.nanpercentile(gtr[:, m], DROUGHT_PCT, 1)
        self.mase_scale = np.nanmean(np.abs(np.diff(gtr, axis=1)), 1)
        self.gmin = np.nanpercentile(gtr, 1, 1)
        self.grng = np.nanpercentile(gtr, 99, 1) - self.gmin
        self.taw = np.array([WOD_MID.get(c, 186.0) * 0.6 for c in self.cat])
        self.k_wb = np.ones(self.n_loc)
        self.d_wb = np.zeros(self.n_loc)

    def windows(self, t0, t1, stride):
        ts = np.arange(max(t0, L - 1), t1, stride)
        w = np.array(np.meshgrid(np.arange(self.n_loc), ts)).reshape(2, -1).T
        ok = np.isfinite(self.g[w[:, 0], w[:, 1]])
        for h in range(1, H + 1):
            ok &= np.isfinite(self.g[w[:, 0], w[:, 1] + h])
        return w[ok]

    def splits(self, p):
        tr = self.windows(0, self.t_tr - H + 1, 1)  # targets inside 2005-2019
        va = self.windows(self.t_tr, self.t_va - H + 1, p["val_stride"])
        te = self.windows(self.t_va, self.n_days - H - 1, 1)  # same windows as ml/train.py
        return tr, va, te

    def targets(self, W):
        return self.g[W[:, 0][:, None], W[:, 1][:, None] + np.arange(1, H + 1)[None]]

    # ---- physics: FAO-56 bucket initialised from the observed state ----
    def simulate(self, W):
        loc, t = W[:, 0], W[:, 1]
        taw, raw = self.taw[loc], 0.5 * self.taw[loc]
        rel0 = np.clip((self.g[loc, t] - self.gmin[loc]) / self.grng[loc], 0, 1)
        w = rel0 * taw
        rel = np.empty((len(W), H))
        for k in range(H):
            w = np.minimum(w + self.P[loc, t + 1 + k], taw)
            dr = taw - w
            ks = np.where(dr <= raw, 1.0, np.maximum((taw - dr) / (taw - raw), 0.0))
            w = np.maximum(w - ks * 0.9 * self.E[loc, t + 1 + k], 0.0)
            rel[:, k] = w / taw
        return rel0, rel

    def calibrate_wb(self, W):
        """Per-location least squares  Δg(h) = k·Δrel(h)·range + d·h  on training windows."""
        rel0, rel = self.simulate(W)
        loc = W[:, 0]
        x = (rel - rel0[:, None]) * self.grng[loc][:, None]
        y = self.targets(W) - self.g[loc, W[:, 1]][:, None]
        hh = np.broadcast_to(np.arange(1, H + 1), x.shape)
        for i in range(self.n_loc):
            m = loc == i
            A = np.stack([x[m].ravel(), hh[m].ravel()], 1)
            sol, *_ = np.linalg.lstsq(A, y[m].ravel(), rcond=None)
            self.k_wb[i], self.d_wb[i] = sol

    def wb_forecast(self, W):
        rel0, rel = self.simulate(W)
        loc = W[:, 0]
        g0 = self.g[loc, W[:, 1]]
        pred = g0[:, None] + self.k_wb[loc][:, None] * (rel - rel0[:, None]) * self.grng[loc][:, None] \
            + self.d_wb[loc][:, None] * np.arange(1, H + 1)[None]
        return pred, rel0, rel

    # ---- tabular features for gradient boosting ----
    def gbm_features(self, W, hsel=None, hybrid=False):
        """Rows = (window, horizon).  hsel: [Nw, k] horizons 1..H (None = all).  Returns X, names, base, y, wi, h."""
        nw = len(W)
        if hsel is None:
            wi, h = np.repeat(np.arange(nw), H), np.tile(np.arange(1, H + 1), nw)
        else:
            wi, h = np.repeat(np.arange(nw), hsel.shape[1]), hsel.ravel()
        loc, t = W[:, 0], W[:, 1]
        g, cP, cE, cT = self.g, self.cP, self.cE, self.cT
        g0 = g[loc, t]
        win = {
            "g0": g0, "dg1": g0 - g[loc, t - 1], "dg3": g0 - g[loc, t - 3], "dg7": g0 - g[loc, t - 7],
            "dg14": g0 - g[loc, t - 14], "dg30": g0 - g[loc, t - 30],
            "gmean60": np.nanmean(g[loc[:, None], t[:, None] + np.arange(-59, 1)], 1) - g0,
            "gmin60": np.nanmin(g[loc[:, None], t[:, None] + np.arange(-59, 1)], 1) - g0,
            "gt0": self.gt[loc, t], "gt_g": self.gt[loc, t] - g0, "dgt3": self.gt[loc, t] - self.gt[loc, t - 3],
            "anom0": g0 - self.clim[loc, self.doy[t]],
            "lat": self.meta[loc, 0], "lon": self.meta[loc, 1], "soil_cat": self.cat[loc], "taw": self.taw[loc],
        }
        for n in (3, 7, 14, 30, 60):
            win[f"P{n}"] = cP[loc, t + 1] - cP[loc, t + 1 - n]
        for n in (7, 30):
            win[f"E{n}"] = cE[loc, t + 1] - cE[loc, t + 1 - n]
        win["PmE60"] = win["P60"] - (cE[loc, t + 1] - cE[loc, t - 59])
        win["tx7"] = (cT[loc, t + 1] - cT[loc, t - 6]) / 7
        lr, tr = loc[wi], t[wi]
        tt = tr + h
        a = 2 * np.pi * self.doy[tt] / 365.25
        row = {
            "h": h, "doy_sin": np.sin(a), "doy_cos": np.cos(a),
            "clim_chg": self.clim[lr, self.doy[tt]] - self.clim[lr, self.doy[tr]],
            "thr_gap": self.thr[lr, self.doy[tt]] - g0[wi],
            "Pf": cP[lr, tt + 1] - cP[lr, tr + 1], "Ef": cE[lr, tt + 1] - cE[lr, tr + 1],
            "Pl3": cP[lr, tt + 1] - cP[lr, np.maximum(tr + 1, tt - 2)],
            "txf": (cT[lr, tt + 1] - cT[lr, tr + 1]) / h,
        }
        row["PmEf"] = row["Pf"] - row["Ef"]
        base = g0[wi]
        if hybrid:
            pred, rel0, rel = self.wb_forecast(W)
            wbp = pred[wi, h - 1]
            row.update({"phys0": self.phys[lr, tr], "dphys": self.phys[lr, tt] - self.phys[lr, tr],
                        "rel0": rel0[wi], "drel": rel[wi, h - 1] - rel0[wi], "wb_delta": wbp - base})
            base = wbp
        names = list(win) + list(row)
        X = np.empty((len(wi), len(names)), dtype=np.float32)
        for j, n in enumerate(names):
            X[:, j] = win[n][wi] if n in win else row[n]
        y = g[lr, tt]
        return X, names, base.astype(np.float64), y, wi, h


# ----------------------------------------------------------------------------------------------- metrics
def metrics(q, Y, W, D: Data):
    """q [N, H, 3] quantiles, Y [N, H] observations."""
    q = np.sort(q, axis=-1)
    med = q[..., 1]
    e = med - Y
    loc = W[:, 0]
    out = {
        "RMSE": float(np.sqrt(np.mean(e ** 2))),
        "MAE": float(np.mean(np.abs(e))),
        "MAPE_%": float(np.mean(np.abs(e) / np.maximum(np.abs(Y), MAPE_EPS)) * 100),
        "MASE": float(np.mean(np.abs(e) / D.mase_scale[loc][:, None])),
    }
    nse, kge, rl = [], [], []
    for i in np.unique(loc):
        m = loc == i
        o, s = Y[m].ravel(), med[m].ravel()
        rl.append(round(float(np.sqrt(np.mean((s - o) ** 2))), 6))
        nse.append(1 - np.sum((s - o) ** 2) / np.sum((o - o.mean()) ** 2))
        r = np.corrcoef(o, s)[0, 1]
        kge.append(1 - np.sqrt((r - 1) ** 2 + (s.std() / o.std() - 1) ** 2 + (s.mean() / o.mean() - 1) ** 2))
    out["NSE"], out["KGE"] = float(np.median(nse)), float(np.median(kge))
    out["RMSE_by_loc"] = rl
    pin = 0.0
    for j, a in enumerate(QS):
        d = Y - q[..., j]
        pin += np.mean(np.maximum(a * d, (a - 1) * d))
    out["Pinball"] = float(pin / len(QS))
    out["PICP_80"] = float(np.mean((Y >= q[..., 0]) & (Y <= q[..., 2])))
    out["MPIW"] = float(np.mean(q[..., 2] - q[..., 0]))
    tt = W[:, 1][:, None] + np.arange(1, H + 1)[None]
    thr = D.thr[loc[:, None], D.doy[tt]]
    obs, pred = Y < thr, med < thr
    tp, fp, fn = np.sum(obs & pred), np.sum(~obs & pred), np.sum(obs & ~pred)
    out["Recall_susza"] = float(tp / max(tp + fn, 1))
    out["Precision_susza"] = float(tp / max(tp + fp, 1))
    out["F1_susza"] = float(2 * tp / max(2 * tp + fp + fn, 1))
    out["prevalence_susza"] = float(obs.mean())
    out["RMSE_by_h"] = [round(float(x), 5) for x in np.sqrt(np.mean(e ** 2, 0))]
    return out


def residual_interval(point_va, Y_va, point_te):
    """80 % interval from validation residual quantiles per horizon (split-conformal style)."""
    r = Y_va - point_va
    lo, hi = np.quantile(r, 0.1, axis=0), np.quantile(r, 0.9, axis=0)
    return np.stack([point_te + lo, point_te, point_te + hi], -1)


def cqr(q_va, Y_va, q_te, alpha=0.2):
    """Conformalized quantile regression (Romano et al. 2019) per horizon on the validation set: widens or narrows
    the q10-q90 band so that the empirical coverage matches the nominal 80 %."""
    q_va, q_te = np.sort(q_va, -1), np.sort(q_te, -1).copy()
    s = np.maximum(q_va[..., 0] - Y_va, Y_va - q_va[..., 2])  # [N, H]
    n = len(s)
    lev = min(1.0, (1 - alpha) * (1 + 1 / n))
    Q = np.quantile(s, lev, axis=0)
    q_te[..., 0] -= Q
    q_te[..., 2] += Q
    return q_te


def latency_ms(fn, n=30):
    fn()
    ts = []
    for _ in range(n):
        t0 = time.perf_counter()
        fn()
        ts.append(time.perf_counter() - t0)
    return float(np.median(ts) * 1000)


# ----------------------------------------------------------------------------------------------- GBM
def gbm_fit_predict(kind, D, tr, va, te, P, args, hybrid):
    rng = np.random.default_rng(0)
    trs = tr[::P["gbm_stride"]]
    hsel = np.argsort(rng.random((len(trs), H)), axis=1)[:, :P["gbm_h"]] + 1
    Xtr, names, btr, ytr, *_ = D.gbm_features(trs, hsel, hybrid)
    vas = va[rng.permutation(len(va))[:12000]]
    Xva, _, bva, yva, *_ = D.gbm_features(vas, None, hybrid)
    ytr_r, yva_r = ytr - btr, yva - bva
    log(f"  {kind}{' (hybryda)' if hybrid else ''}: {Xtr.shape[0]} wierszy x {Xtr.shape[1]} cech")
    gpu = args.gpu
    t0 = time.time()
    info = {}
    if kind == "lgb":
        import lightgbm as lgb

        models = []
        dtr = lgb.Dataset(Xtr, ytr_r, free_raw_data=False)
        dva = lgb.Dataset(Xva, yva_r, reference=dtr)
        for a in QS:
            m = lgb.train(dict(objective="quantile", alpha=a, learning_rate=P["gbm_lr"], num_leaves=63,
                               min_data_in_leaf=200, bagging_fraction=0.8, bagging_freq=1, feature_fraction=0.8,
                               lambda_l2=1.0, verbose=-1, seed=0),
                          dtr, num_boost_round=P["gbm_rounds"], valid_sets=[dva],
                          callbacks=[lgb.early_stopping(100, verbose=False)])
            models.append(m)
        info["trees"] = [int(m.best_iteration or P["gbm_rounds"]) for m in models]
        info["device"] = "cpu"
        del dtr, dva

        def pred(X):
            return np.stack([m.predict(X, num_iteration=m.best_iteration) for m in models], -1)
    elif kind == "xgb":
        import xgboost as xgb

        dev = "cuda" if gpu else "cpu"
        dtr = xgb.QuantileDMatrix(Xtr, ytr_r)
        dva = xgb.QuantileDMatrix(Xva, yva_r, ref=dtr)

        def fit(device):
            return xgb.train(dict(objective="reg:quantileerror", quantile_alpha=np.array(QS), tree_method="hist",
                                  device=device, learning_rate=P["gbm_lr"], max_depth=8, min_child_weight=50,
                                  subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0),
                             dtr, num_boost_round=P["gbm_rounds"], evals=[(dva, "val")], early_stopping_rounds=100,
                             verbose_eval=False)
        try:
            bst = fit(dev)
        except Exception as e:  # noqa: BLE001 – e.g. GPU architecture not supported by the wheel
            if dev == "cpu":
                raise
            log("  XGBoost GPU niedostępny:", str(e)[:120], "-> CPU")
            dev = "cpu"
            bst = fit(dev)
        info["trees"] = int(bst.best_iteration + 1)
        info["device"] = dev
        del dtr, dva

        def pred(X):
            return bst.inplace_predict(X, iteration_range=(0, bst.best_iteration + 1))
    else:
        from catboost import CatBoostRegressor

        kw = dict(loss_function="MultiQuantile:alpha=" + ",".join(map(str, QS)), iterations=P["gbm_rounds"],
                  learning_rate=P["gbm_lr"] * 1.5, depth=8, l2_leaf_reg=3, od_type="Iter", od_wait=100,
                  verbose=False, allow_writing_files=False)
        m = None
        if gpu:
            try:
                m = CatBoostRegressor(task_type="GPU", **kw)
                m.fit(Xtr, ytr_r, eval_set=(Xva, yva_r), use_best_model=True)
                info["device"] = "cuda"
            except Exception as e:  # noqa: BLE001 – MultiQuantile may be CPU-only in some versions
                log("  CatBoost GPU niedostępny:", str(e)[:120], "-> CPU")
                m = None
        if m is None:
            m = CatBoostRegressor(task_type="CPU", thread_count=-1, **kw)
            m.fit(Xtr, ytr_r, eval_set=(Xva, yva_r), use_best_model=True)
            info["device"] = "cpu"
        info["trees"] = int(m.get_best_iteration() + 1)

        def pred(X):
            return np.asarray(m.predict(X)).reshape(len(X), -1)
    train_s = time.time() - t0
    del Xtr, Xva
    gc.collect()
    def predict_all(Wx):
        qs = []
        for i in range(0, len(Wx), 40000):  # chunks keep memory low
            Xc, _, bc, *_ = D.gbm_features(Wx[i:i + 40000], None, hybrid)
            qs.append((pred(Xc) + bc[:, None]).reshape(-1, H, 3))
        return np.concatenate(qs)

    q, qv = predict_all(te), predict_all(va)
    if kind == "xgb" and gpu:
        bst.set_param({"device": "cpu"})
    one = te[:1]

    def single():
        X1, _, b1, *_ = D.gbm_features(one, None, hybrid)
        return pred(X1) + b1[:, None]

    info.update(train_s=train_s, infer_ms=latency_ms(single), n_features=len(names))
    return q, qv, info


# ----------------------------------------------------------------------------------------------- neural nets
class NN:
    def __init__(self, D: Data, dev):
        import torch

        self.torch, self.dev = torch, dev
        series, t_tr = D.series, D.t_tr
        norm = {}
        for c in set(PAST_CH + FUT_CH):  # identical to ml/train.py (production normalisation)
            if c.startswith("doy"):
                continue
            v = np.concatenate([s[c][:t_tr] for s in series])
            norm[c] = (float(np.nanmean(v)), float(np.nanstd(v) + 1e-6))
        self.norm = norm
        past = np.stack([np.stack([(s[c] - norm[c][0]) / norm[c][1] if c in norm else s[c] for c in PAST_CH], -1)
                         for s in series]).astype(np.float32)
        fut = np.stack([np.stack([(s[c] - norm[c][0]) / norm[c][1] if c in norm else s[c] for c in FUT_CH], -1)
                        for s in series]).astype(np.float32)
        past, fut = np.nan_to_num(past), np.nan_to_num(fut)
        self.P = torch.from_numpy(past).to(dev)
        self.F = torch.from_numpy(fut).to(dev)
        self.Y = torch.from_numpy(past[:, :, 0].copy()).to(dev)
        self.S = torch.from_numpy(D.stat.astype(np.float32)).to(dev)
        self.ar_p = torch.arange(-L + 1, 1, device=dev)
        self.ar_f = torch.arange(1, H + 1, device=dev)

    def batch(self, idx):
        torch = self.torch
        loc = torch.from_numpy(idx[:, 0]).to(self.dev)
        t = torch.from_numpy(idx[:, 1]).to(self.dev)
        return (self.P[loc[:, None], t[:, None] + self.ar_p[None]], self.F[loc[:, None], t[:, None] + self.ar_f[None]],
                self.S[loc], self.Y[loc[:, None], t[:, None] + self.ar_f[None]])

    def loss(self, q, y):
        out = 0.0
        for i, a in enumerate(QS):
            d = y - q[..., i]
            out = out + self.torch.maximum(a * d, (a - 1) * d).mean()
        return out

    def train(self, model, tr, va, epochs, batch, lr, patience):
        torch = self.torch
        model = model.to(self.dev)
        opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
        steps = epochs * (len(tr) // batch + 1)
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=steps)
        vsub = va[np.random.default_rng(1).permutation(len(va))[:40000]]
        best, best_state, bad, t0 = 1e9, None, 0, time.time()
        rng = np.random.default_rng(0)
        for ep in range(epochs):
            model.train()
            perm = tr[rng.permutation(len(tr))]
            for i in range(0, len(perm), batch):
                p, f, s, y = self.batch(perm[i:i + batch])
                q, _ = model(p, f, s)
                loss = self.loss(q, y)
                opt.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()
                sched.step()
            model.eval()
            tot, n = 0.0, 0
            with torch.no_grad():
                for i in range(0, len(vsub), 4096):
                    p, f, s, y = self.batch(vsub[i:i + 4096])
                    tot += self.loss(model(p, f, s)[0], y).item() * len(y)
                    n += len(y)
            v = tot / n
            log(f"    epoka {ep + 1}: walidacja pinball {v * self.norm['gwet_root'][1]:.5f} [{time.time() - t0:.0f} s]")
            if v < best - 1e-5:
                best, bad = v, 0
                best_state = {k: x.detach().cpu().clone() for k, x in model.state_dict().items()}
            else:
                bad += 1
                if bad >= patience:
                    break
        model.load_state_dict(best_state)
        return model, time.time() - t0, ep + 1

    def predict(self, model, W):
        torch = self.torch
        model = model.to(self.dev).eval()
        mu, sd = self.norm["gwet_root"]
        out = []
        with torch.no_grad():
            for i in range(0, len(W), 8192):
                p, f, s, _ = self.batch(W[i:i + 8192])
                out.append(model(p, f, s)[0].float().cpu().numpy())
        return np.concatenate(out) * sd + mu

    def latency(self, model, W):
        torch = self.torch
        m = model.to("cpu").eval()
        p, f, s, _ = self.batch(W[:1])
        p, f, s = p.cpu(), f.cpu(), s.cpu()

        def run():
            with torch.no_grad():
                m(p, f, s)
        ms = latency_ms(run)
        model.to(self.dev)
        return ms


# ----------------------------------------------------------------------------------------------- report
COLS = [("RMSE", "RMSE", 4, "min"), ("MAPE_%", "MAPE [%]", 2, "min"), ("MASE", "MASE", 2, "min"),
        ("NSE", "NSE", 3, "max"), ("KGE", "KGE", 3, "max"), ("Pinball", "Pinball", 5, "min"),
        ("PICP_80", "PICP (80 %)", 3, "cal"), ("MPIW", "MPIW", 4, "min"),
        ("PICP_80_cqr", "PICP po CQR", 3, "cal"), ("MPIW_cqr", "MPIW po CQR", 4, "min"),
        ("Recall_susza", "Recall susza", 3, "max"), ("F1_susza", "F1 susza", 3, "max")]
RANKED = ["RMSE", "MAPE_%", "MASE", "NSE", "KGE", "Pinball", "PICP_80", "Recall_susza", "F1_susza"]


def add_ranks(results):
    keys = [k for k in results if "metrics" in results[k]]
    for c, _, _, how in COLS:
        if c not in RANKED:
            continue
        vals = {k: results[k]["metrics"][c] for k in keys}
        if how == "cal":
            vals = {k: abs(v - 0.8) for k, v in vals.items()}
        order = sorted(keys, key=lambda k: vals[k] if how in ("min", "cal") else -vals[k])
        for r, k in enumerate(order, 1):
            results[k].setdefault("ranks", {})[c] = r
    for k in keys:
        results[k]["mean_rank"] = float(np.mean(list(results[k]["ranks"].values())))


def sign_test(wins, n):
    """Two-sided exact binomial sign test, H0: p = 0.5."""
    from math import comb

    if n == 0:
        return 1.0
    k = min(wins, n - wins)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def markdown(results, env, profile):
    keys = [k for k in results if "metrics" in results[k]]
    best = {}
    for c, _, _, how in COLS:
        vals = {k: results[k]["metrics"][c] for k in keys}
        if how == "cal":
            best[c] = min(keys, key=lambda k: abs(vals[k] - 0.8))
        else:
            best[c] = (min if how == "min" else max)(keys, key=lambda k: vals[k])
    per = results.get("persistence", {}).get("metrics", {}).get("RMSE")
    hdr = ["Model"] + [n for _, n, _, _ in COLS] + ["Skill RMSE vs pers.", "Trening [s]", "Inferencja [ms/działkę]",
                                                   "Śr. ranga"]
    lines = [f"Profil `{profile}` · test 2023–2025: {env['test_windows']} prognoz × 14 dni · "
             f"{env['device']} · {env['when']}", "",
             "| " + " | ".join(hdr) + " |", "|" + "---|" * len(hdr)]
    for k in sorted(keys, key=lambda k: results[k]["mean_rank"]):
        m, r = results[k]["metrics"], results[k]
        cells = [NAMES[k]]
        for c, _, nd, _ in COLS:
            s = f"{m[c]:.{nd}f}"
            cells.append(f"**{s}**" if best[c] == k else s)
        cells.append(f"{(1 - m['RMSE'] / per) * 100:.1f} %" if per else "–")
        cells.append(f"{r['train_s']:.0f}" if r.get("train_s") else "–")
        cells.append(f"{r['infer_ms']:.2f}" if r.get("infer_ms") is not None else "–")
        cells.append(f"{r['mean_rank']:.1f}")
        lines.append("| " + " | ".join(cells) + " |")
    top = min(keys, key=lambda k: results[k]["mean_rank"])
    if "RMSE_by_loc" in results[top]["metrics"]:
        a = np.array(results[top]["metrics"]["RMSE_by_loc"])
        tests = []
        for k in sorted(keys, key=lambda k: results[k]["mean_rank"]):
            if k == top or "RMSE_by_loc" not in results[k]["metrics"]:
                continue
            b = np.array(results[k]["metrics"]["RMSE_by_loc"])
            wins, n = int(np.sum(a < b)), int(np.sum(a != b))
            tests.append(f"{NAMES[k]}: {wins}/{n} (p = {sign_test(wins, n):.2g})")
        lines += ["", f"**Test znaków po lokalizacjach** – na ilu z {len(a)} punktów „{NAMES[top]}” ma niższe RMSE "
                      "(p: dwustronny test znaków): " + "; ".join(tests) + "."]
    lines += ["", "Pogrubienie = najlepsza wartość w kolumnie (PICP: najbliżej nominalnych 0,80). "
              "Śr. ranga liczona z RMSE, MAPE, MASE, NSE, KGE, Pinball, |PICP−0,8|, Recall i F1. "
              "PICP/MPIW po CQR: przedział 80 % po kalibracji konforemnej na walidacji 2020–2022 "
              "(Romano i in. 2019), ta sama procedura dla każdego modelu.",
              f"Klasa „wysokie ryzyko suszy”: wilgotność < {DROUGHT_PCT}. percentyl wieloletni dla dnia roku "
              f"(częstość w teście {results[keys[0]]['metrics']['prevalence_susza'] * 100:.1f} %)."]
    return "\n".join(lines)


# ----------------------------------------------------------------------------------------------- main
def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="quick", choices=list(PROFILES))
    ap.add_argument("--models", default=",".join(ALL_MODELS))
    ap.add_argument("--device", default="auto")
    args = ap.parse_args()
    P = PROFILES[args.profile]
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    np.random.seed(0)
    import torch

    torch.manual_seed(0)
    torch.set_num_threads(os.cpu_count() or 4)
    cuda = torch.cuda.is_available() and args.device in ("auto", "cuda")
    args.gpu = cuda
    dev = torch.device("cuda" if cuda else "cpu")
    if cuda:
        torch.backends.cuda.matmul.allow_tf32 = True
        torch.backends.cudnn.allow_tf32 = True
    gpu_name = torch.cuda.get_device_name(0) if cuda else None
    log(f"profil {args.profile}, urządzenie {gpu_name or 'CPU'} ({os.cpu_count()} rdzeni)")
    D = Data()
    tr, va, te = D.splits(P)
    D.calibrate_wb(tr[::5])
    Y_te, Y_va = D.targets(te), D.targets(va)
    log(f"okna: trening {len(tr)}, walidacja {len(va)}, test {len(te)}")
    RES.mkdir(parents=True, exist_ok=True)
    out_json = RES / f"benchmark_{args.profile}.json"
    results = json.loads(out_json.read_text(encoding="utf-8")).get("results", {}) if out_json.exists() else {}
    env = {"profile": args.profile, "device": (f"GPU {gpu_name}" if cuda else f"CPU ({os.cpu_count()} rdzeni)"),
           "cpu": platform.processor() or platform.machine(), "when": dt.datetime.now().isoformat(timespec="minutes"),
           "test_windows": int(len(te)), "train_windows": int(len(tr)), "profile_params": P,
           "drought_definition": f"GWETROOT < P{DROUGHT_PCT} of 2005-2019, same calendar day ±15 d, per location",
           "mape_eps": MAPE_EPS}

    def save():
        add_ranks(results)
        out_json.write_text(json.dumps({"env": env, "results": results}, indent=1, ensure_ascii=False), encoding="utf-8")
        (RES / f"benchmark_{args.profile}.md").write_text(markdown(results, env, args.profile), encoding="utf-8")

    g0_te, g0_va = D.g[te[:, 0], te[:, 1]], D.g[va[:, 0], va[:, 1]]
    nn = None
    for name in models:
        log(f"== {NAMES[name]}")
        info = {}
        if name == "persistence":
            t0 = time.time()
            pv = np.repeat(g0_va[:, None], H, 1)
            q = residual_interval(pv, Y_va, np.repeat(g0_te[:, None], H, 1))
            qv = residual_interval(pv, Y_va, pv)
            info = {"train_s": time.time() - t0, "infer_ms": latency_ms(lambda: D.g[te[:1, 0], te[:1, 1]]),
                    "device": "cpu"}
        elif name == "wb":
            t0 = time.time()
            D.calibrate_wb(tr[::5])
            pv, _, _ = D.wb_forecast(va)
            pt, _, _ = D.wb_forecast(te)
            q, qv = residual_interval(pv, Y_va, pt), residual_interval(pv, Y_va, pv)
            info = {"train_s": time.time() - t0, "infer_ms": latency_ms(lambda: D.wb_forecast(te[:1])),
                    "device": "cpu", "params": 2 * D.n_loc}
        elif name in ("lgb", "xgb", "cat", "hyb_lgb", "hyb_cat"):
            q, qv, info = gbm_fit_predict(name.replace("hyb_", ""), D, tr, va, te, P, args, name.startswith("hyb_"))
        else:
            nn = nn or NN(D, dev)
            from model import HybridForecaster
            from tft import TFT

            if name == "dlstm_prod":
                pt_path = PROD / "hydroplon_forecaster.pt"
                if not pt_path.exists():
                    log("  brak wag produkcyjnych – pomijam")
                    continue
                model = HybridForecaster(L=L, H=H, c_past=len(PAST_CH), c_fut=len(FUT_CH))
                model.load_state_dict(torch.load(pt_path, map_location="cpu"))
                meta = json.loads((PROD / "model_meta.json").read_text(encoding="utf-8-sig"))
                info = {"train_s": None, "device": meta.get("device"), "epochs": meta.get("epochs_run"),
                        "note": "wagi z ml/train.py (Colab), trening poza benchmarkiem"}
            else:
                torch.manual_seed(0)
                if name == "tft":
                    model = TFT(L=L, H=H, c_past=len(PAST_CH), c_fut=len(FUT_CH), d=P["tft_d"])
                    lr = 1e-3
                else:
                    model = HybridForecaster(L=L, H=H, c_past=len(PAST_CH), c_fut=len(FUT_CH))
                    lr = 2e-3
                model, tsec, eps = nn.train(model, tr[::P["nn_stride"]], va, P["nn_epochs"], P["nn_batch"], lr,
                                            P["patience"])
                info = {"train_s": tsec, "epochs": eps, "device": str(dev)}
            info["params"] = int(sum(p.numel() for p in model.parameters()))
            q, qv = nn.predict(model, te), nn.predict(model, va)
            info["infer_ms"] = nn.latency(model, te)
        info["metrics"] = metrics(q, Y_te, te, D)
        mc = metrics(cqr(qv, Y_va, q), Y_te, te, D)
        info["metrics"].update(PICP_80_cqr=mc["PICP_80"], MPIW_cqr=mc["MPIW"], Pinball_cqr=mc["Pinball"])
        results[name] = info
        m = info["metrics"]
        log(f"  RMSE {m['RMSE']:.4f}  NSE {m['NSE']:.3f}  KGE {m['KGE']:.3f}  pinball {m['Pinball']:.5f}  "
            f"PICP {m['PICP_80']:.2f}  F1 {m['F1_susza']:.3f}  trening {info.get('train_s') or 0:.0f} s  "
            f"inferencja {info.get('infer_ms', 0):.2f} ms")
        save()
        gc.collect()
    print()
    print((RES / f"benchmark_{args.profile}.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
