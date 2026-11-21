"""Runtime of the hybrid neural soil-moisture forecaster (ONNX Runtime, CPU, ~ms per call).

1. 14-day forecast of root-zone soil wetness (NASA POWER GWETROOT scale) with an 80 % prediction
   interval (quantiles 0.1 / 0.5 / 0.9), driven by the weather forecast used in the report.
2. Conversion to percentiles of the local 10-year climatology -> farmer-readable anomaly.
3. Farm-level fine-tuning ("douczanie"): when the farmer records soil-moisture readings (sensor, % vol),
   the network is frozen and only the output mapping is re-fitted in closed form (ridge regression):
     * < 30 readings:  y = a + b * q50                (2-parameter calibration – robust for few data)
     * >= 30 readings: y = w · [1, embedding(32)]     (ridge on the decoder embedding – personalised head)
   Leave-one-out RMSE is reported so the farmer sees whether the personalisation helps.
"""
from __future__ import annotations

import datetime as dt
import json
from functools import lru_cache

import numpy as np

from ..config import settings
from .features import FUT_CH, H, L, PAST_CH, build_window, make_series, static_vec


@lru_cache(maxsize=1)
def _load():
    path = settings.model_dir / "hydroplon_forecaster.onnx"
    meta_path = settings.model_dir / "model_meta.json"
    if not path.exists() or not meta_path.exists():
        return None
    import onnxruntime as ort

    so = ort.SessionOptions()
    so.intra_op_num_threads = 2
    sess = ort.InferenceSession(str(path), sess_options=so, providers=["CPUExecutionProvider"])
    meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))  # tolerate BOM (files edited on Windows)
    meta["norm"] = {k: tuple(v) for k, v in meta["norm"].items()}
    return sess, meta


def _run(sess, past, fut, stat):
    q, e = sess.run(["quantiles", "embedding"], {"past": past, "fut": fut, "stat": stat})
    return q, e


def _ridge(X, y, lam):
    A = X.T @ X + lam * np.eye(X.shape[1])
    A[0, 0] -= lam  # do not penalise intercept
    return np.linalg.solve(A, X.T @ y)


def _loo_rmse(X, y, lam):
    errs = []
    for i in range(len(y)):
        m = np.ones(len(y), bool)
        m[i] = False
        w = _ridge(X[m], y[m], lam)
        errs.append(float(X[i] @ w - y[i]))
    return float(np.sqrt(np.mean(np.square(errs))))


def predict(dates, ia, precip, et0, tmax, tmin, gwet_root, gwet_top, wb, lat, lon, soil_cat, observations=None,
            **_):
    loaded = _load()
    if loaded is None or gwet_root is None:
        return None
    sess, meta = loaded
    norm = meta["norm"]
    doy = np.array([d.timetuple().tm_yday for d in dates])
    gr = np.array(gwet_root, dtype=float)
    gt = np.array(gwet_top if gwet_top is not None else gwet_root, dtype=float)
    t = ia
    while t > ia - 10 and t >= 0 and not np.isfinite(gr[t]):
        t -= 1
    if t < L or not np.isfinite(gr[t]) or t + H >= len(dates):
        return None
    # fill rare gaps in history (model cannot see NaN)
    for arr in (gr, gt):
        idx = np.where(np.isfinite(arr[:t + 1]))[0]
        arr[:t + 1] = np.interp(np.arange(t + 1), idx, arr[idx])
    series = make_series(precip, et0, tmax, tmin, gr, gt, doy, soil_cat)
    stat = static_vec(soil_cat, lat, lon)[None].astype(np.float32)
    past, fut = build_window(series, t, norm)
    q, emb = _run(sess, past[None], fut[None], stat)
    mu, sd = norm["gwet_root"]
    qv = q[0] * sd + mu  # (H, 3)
    f_dates = dates[t + 1:t + 1 + H]

    # climatology percentiles of the forecast median
    def pct(i_target, val):
        sample = []
        for k in range(1, 11):
            j = i_target - int(round(365.25 * k))
            if j - 15 >= 0:
                sample.extend(gr[j - 15:j + 16])
        s = np.array(sample)
        s = s[np.isfinite(s)]
        return None if s.size < 50 else round(float((s < val).mean() * 100), 0)

    traj = []
    for h in range(H):
        it = t + 1 + h
        traj.append({"date": f_dates[h].isoformat(), "q10": round(float(qv[h, 0]), 3), "q50": round(float(qv[h, 1]), 3),
                     "q90": round(float(qv[h, 2]), 3), "percentile": pct(it, qv[h, 1])})
    now_val = float(gr[t])
    end = traj[-1]
    p_now = pct(t, now_val)
    wb_dir = float(wb["rel_water"][min(t + H, len(dates) - 1)] - wb["rel_water"][t])
    ml_dir = float(qv[-1, 1] - now_val)
    agree = (np.sign(wb_dir) == np.sign(ml_dir)) or (abs(wb_dir) < 0.03 and abs(ml_dir) < 0.01)
    def ptxt(p):
        if p is None:
            return "?"
        if p <= 2:
            return "najniżej w ostatnich 10 latach"
        if p >= 98:
            return "najwyżej w ostatnich 10 latach"
        return f"{p:.0f}. percentyl wieloletni"

    trend = 'spadek' if ml_dir < -0.005 else 'wzrost' if ml_dir > 0.005 else 'stabilizację'
    res = {
        "model": meta["model"], "trained_at": meta.get("trained_at"), "target": meta["target"],
        "test_skill_vs_persistence": meta.get("test_metrics", {}).get("skill_vs_persistence"),
        "test_mae": meta.get("test_metrics", {}).get("mae_q50"),
        "test_coverage_80": meta.get("test_metrics", {}).get("coverage_q10_q90"),
        "issued_from": dates[t].isoformat(), "current_value": round(now_val, 3), "current_percentile": p_now,
        "trajectory": traj,
        "summary": (f"Model AI przewiduje {trend} wilgotności strefy korzeniowej w ciągu {H} dni "
                    f"(z {now_val:.2f} do {end['q50']:.2f}, przedział 80%: {end['q10']:.2f}–{end['q90']:.2f}); "
                    f"na tle tego samego okresu w 10 latach – obecnie: {ptxt(p_now)}, za {H} dni: "
                    f"{ptxt(end['percentile'])}."
                    if p_now is not None and end["percentile"] is not None else None),
        "agreement_with_fao56": bool(agree),
        "agreement_text": ("kierunek zmian zgodny z bilansem wodnym FAO-56 – wyższa wiarygodność prognozy"
                           if agree else "kierunek zmian różni się od bilansu FAO-56 – prognoza obarczona większą "
                                         "niepewnością (różne założenia modeli)"),
    }

    # ---- farm fine-tuning with farmer's soil-moisture readings ----
    obs = {o["date"]: o for o in observations or [] if o.get("type") == "soil_moisture_pct"
           and o["date"] <= dates[ia].isoformat() and 0 <= o["value"] <= 100}
    if len(obs) >= 3:
        idx_map = {d: i for i, d in enumerate(dates)}
        rows = []
        for o in obs.values():
            i = idx_map.get(dt.date.fromisoformat(o["date"]))
            if i is None or i - 1 < L or i - 1 + H >= len(dates):
                continue
            if not np.isfinite(gr[i - 1]):
                continue
            pp, ff = build_window(series, i - 1, norm)
            rows.append((pp, ff, float(o["value"])))
        if len(rows) >= 3:
            Pb = np.stack([r[0] for r in rows])
            Fb = np.stack([r[1] for r in rows])
            yb = np.array([r[2] for r in rows])
            qb, eb = _run(sess, Pb, Fb, np.repeat(stat, len(rows), axis=0))
            q50_1 = qb[:, 0, 1] * sd + mu
            if len(rows) >= 30:
                X = np.hstack([np.ones((len(rows), 1)), eb[:, 0, :]])
                Xf = np.hstack([np.ones((H, 1)), emb[0]])
                lam, method = 1.0, "ridge – osadzenie dekodera (32 cechy)"
            else:
                X = np.stack([np.ones(len(rows)), q50_1], axis=1)
                Xf = np.stack([np.ones(H), qv[:, 1]], axis=1)
                lam, method = 1e-3, "kalibracja liniowa a + b·prognoza"
            w = _ridge(X, yb, lam)
            loo = _loo_rmse(X, yb, lam)
            base_rmse = float(np.sqrt(np.mean((yb - yb.mean()) ** 2)))
            pf = Xf @ w
            res["personalized"] = {
                "n_observations": len(rows), "method": method, "loo_rmse": round(loo, 2),
                "rmse_mean_only": round(base_rmse, 2), "unit": "% obj.",
                "forecast": [{"date": f_dates[h].isoformat(), "value": round(float(pf[h]), 1),
                              "lo": round(float(pf[h] - 1.28 * loo), 1), "hi": round(float(pf[h] + 1.28 * loo), 1)}
                             for h in range(H)],
                "note": "Model douczony na pomiarach wilgotności gleby z działki (sieć zamrożona, dopasowana "
                        "warstwa wyjściowa).",
            }
    return res
