"""Runtime of the hybrid neural soil-moisture forecaster (ONNX Runtime, CPU, ~ms per call).

1. 14-day forecast of root-zone soil wetness (NASA POWER GWETROOT scale) with an 80 % prediction
   interval (quantiles 0.1 / 0.5 / 0.9), driven by the weather forecast used in the report.
2. Conversion to percentiles of the local 10-year climatology -> farmer-readable anomaly.
3. Compare parcel-specific output mappings and simple baselines on later sensor dates.
   Selection uses one-day retrospective errors in volumetric percentage points.
   With the TFT model one more candidate is fine-tuned per parcel: the frozen network + its quantile head
   re-trained on the farm's readings mixed with base-training data (headtune.py – protection against
   catastrophic forgetting). It is used only when it beats the other methods on the later readings.
"""
from __future__ import annotations

import datetime as dt
import json
from functools import lru_cache

import numpy as np

from ..config import settings
from .features import FUT_CH, H, L, PAST_CH, build_window, make_series, static_vec
from .headtune import finetune_head, head_quantiles, replay_sample

TFT_METHOD = "Douczona sieć TFT"
TFT_MIN_READINGS = 10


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
    rb = settings.model_dir / "replay_buffer.npz"
    if meta.get("arch") == "tft" and rb.exists():
        z = np.load(rb)
        buf = {k: z[k] for k in z.files}
        meta["_replay"] = {"sample": replay_sample(buf), "W0": buf["head_w"].astype(float),
                           "b0": buf["head_b"].astype(float)}
    return sess, meta


def _run(sess, past, fut, stat):
    q, e = sess.run(["quantiles", "embedding"], {"past": past, "fut": fut, "stat": stat})
    return q, e


def _ridge(X, y, lam):
    A = X.T @ X + lam * np.eye(X.shape[1])
    A[0, 0] -= lam  # do not penalise intercept
    return np.linalg.solve(A, X.T @ y)


def _parcel_forecast(y, q50, embeddings, future_q50, future_embeddings, tft=None):
    """Rows are distinct sensor days in chronological order. Score each before learning its label.
    `tft` (TFT model only): {"base", "base_now", "mu", "sd", "replay"} for the fine-tuned-head candidate."""
    n = len(y)
    test_days = min(14, max(3, n // 5)) if n >= 6 else 0
    first_test = n - test_days
    heads = {"Kalibracja liniowa": (q50[:, None], future_q50[:, None], 0.001)}
    if first_test >= 30:
        heads["Lokalna warstwa sieci"] = (embeddings, future_embeddings, 1.0)
    extra = [TFT_METHOD] if tft is not None and test_days and first_test >= TFT_MIN_READINGS else []

    def tft_estimate(stop, historical):
        # sensor (% vol) ↔ model scale (GWETROOT) from the readings seen so far, then fine-tune the head of the
        # frozen TFT on these readings mixed with base data, then map the forecast back to % vol
        a, b = _ridge(np.column_stack((np.ones(stop), q50[:stop])), y[:stop], 0.001)
        if abs(b) < 1e-3:
            return y[stop - 1]
        mu, sd, rp = tft["mu"], tft["sd"], tft["replay"]
        y_norm = ((y[:stop] - a) / b - mu) / sd
        W, bb = finetune_head(embeddings[:stop], tft["base"][:stop], y_norm, rp["W0"], rp["b0"], rp["sample"])
        if historical:
            q = head_quantiles(embeddings[stop:stop + 1], tft["base"][stop:stop + 1], W, bb)[0, 1]
        else:
            q = head_quantiles(future_embeddings, np.full(len(future_embeddings), tft["base_now"]), W, bb)[:, 1]
        return np.clip(a + b * (q * sd + mu), 0, 100)

    def estimate(method, stop, historical):
        if method == "Ostatni pomiar":
            return y[stop - 1]
        if method == "Średnia z działki":
            return y[:stop].mean()
        if method == TFT_METHOD:
            return tft_estimate(stop, historical)
        features, future, penalty = heads[method]
        design = np.column_stack((np.ones(stop), features[:stop]))
        weights = _ridge(design, y[:stop], penalty)
        inputs = features[stop] if historical else future
        return np.clip(weights[0] + inputs @ weights[1:], 0, 100)

    scores = {}
    winner = "Kalibracja liniowa"
    if test_days:
        for method in ("Ostatni pomiar", "Średnia z działki", *heads, *extra):
            errors = [estimate(method, i, True) - y[i] for i in range(first_test, n)]
            scores[method] = float(np.sqrt(np.mean(np.square(errors))))
        winner = min(scores, key=scores.get)
    values = np.broadcast_to(estimate(winner, n, False), future_q50.shape)
    return winner, scores, test_days, values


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
           and o["date"] <= dates[t].isoformat() and 0 <= o["value"] <= 100}
    if len(obs) >= 3:
        idx_map = {d: i for i, d in enumerate(dates)}
        rows = []
        for day in sorted(obs):
            o = obs[day]
            i = idx_map.get(dt.date.fromisoformat(o["date"]))
            if i is None or i - 1 < L or i - 1 + H >= len(dates):
                continue
            if not np.isfinite(gr[i - 1]):
                continue
            pp, ff = build_window(series, i - 1, norm)
            rows.append((pp, ff, float(o["value"])))
        if len(rows) >= 3:
            Pb = np.stack([r[0] for r in rows])
            tft = None
            if meta.get("_replay"):
                tft = {"base": Pb[:, -1, 0].astype(float), "base_now": float(past[-1, 0]), "mu": mu, "sd": sd,
                       "replay": meta["_replay"]}
            Fb = np.stack([r[1] for r in rows])
            yb = np.array([r[2] for r in rows])
            # Bound ONNX activation memory for parcels with a long sensor history.
            medians, embeddings = [], []
            for offset in range(0, len(rows), 64):
                batch = Pb[offset:offset + 64]
                qb, eb = _run(sess, batch, Fb[offset:offset + 64], np.repeat(stat, len(batch), axis=0))
                medians.append(qb[:, 0, 1] * sd + mu)
                embeddings.append(eb[:, 0, :])
            method, scores, test_days, values = _parcel_forecast(
                yb, np.concatenate(medians), np.concatenate(embeddings), qv[:, 1], emb[0], tft)
            res["personalized"] = {
                "n_observations": len(rows), "method": method, "validation_days": test_days,
                "scores_rmse": {name: round(score, 3) for name, score in scores.items()},
                "unit": "% obj.",
                "forecast": [{"date": day.isoformat(), "value": round(float(value), 1)}
                             for day, value in zip(f_dates, values)],
            }
    return res
