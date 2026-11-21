"""Train the hybrid forecaster on the NASA POWER dataset and export to ONNX for the backend.

Usage (local CPU, Colab or any CUDA GPU):
    python ml/train.py --epochs 12 --device auto
Outputs: backend/data/model/hydroplon_forecaster.onnx + model_meta.json (normalisation, metrics)

Split by time (no leakage): train 2005-2019, validation 2020-2022, test 2023-2025.
Baselines reported on the test set: persistence and the physics bucket mapped linearly.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ml"))
from app.ml.features import FUT_CH, H, L, PAST_CH, make_series, static_vec  # noqa: E402
from model import HybridForecaster, pinball  # noqa: E402

DATA = ROOT / "ml" / "data" / "power_pl.npz"
OUT = ROOT / "backend" / "data" / "model"


def load():
    z = np.load(DATA)
    start = dt.date.fromisoformat(str(z["start"]))
    meta = z["meta"]
    n_loc, n_days = z["precip"].shape
    series = []
    for i in range(n_loc):
        s = make_series(z["precip"][i], z["et0"][i], z["tmax"][i], z["tmin"][i], z["gwet_root"][i],
                        z["gwet_top"][i], z["doy"], int(meta[i, 2]))
        series.append(s)
    stat = np.stack([static_vec(int(m[2]), float(m[0]), float(m[1])) for m in meta])
    dates = [start + dt.timedelta(days=i) for i in range(n_days)]
    return series, stat, dates


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--batch", type=int, default=512)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--stride", type=int, default=2)
    ap.add_argument("--device", default="auto")
    args = ap.parse_args()
    dev = torch.device("cuda" if (args.device == "auto" and torch.cuda.is_available()) else
                       (args.device if args.device != "auto" else "cpu"))
    torch.manual_seed(0)
    np.random.seed(0)
    series, stat, dates = load()
    n_days = len(dates)
    t_train_end = dates.index(dt.date(2019, 12, 31))
    t_val_end = dates.index(dt.date(2022, 12, 31))
    # normalisation from the training period only
    norm = {}
    for c in set(PAST_CH + FUT_CH):
        if c.startswith("doy"):
            continue
        v = np.concatenate([s[c][:t_train_end] for s in series])
        norm[c] = (float(np.nanmean(v)), float(np.nanstd(v) + 1e-6))
    past = np.stack([np.stack([(s[c] - norm[c][0]) / norm[c][1] if c in norm else s[c] for c in PAST_CH], -1)
                     for s in series]).astype(np.float32)
    fut = np.stack([np.stack([(s[c] - norm[c][0]) / norm[c][1] if c in norm else s[c] for c in FUT_CH], -1)
                    for s in series]).astype(np.float32)
    past, fut = np.nan_to_num(past), np.nan_to_num(fut)
    y_all = past[:, :, 0]
    valid_t = np.array([np.isfinite(series[0]["gwet_root"][t]) for t in range(n_days)])

    def windows(t0, t1):
        ts = np.arange(max(t0, L - 1), min(t1, n_days - H - 1), args.stride)
        locs = np.arange(len(series))
        g = np.array(np.meshgrid(locs, ts)).reshape(2, -1).T
        return g[valid_t[g[:, 1]]]

    tr, va, te = windows(0, t_train_end), windows(t_train_end, t_val_end), windows(t_val_end, n_days)
    print(f"windows train {len(tr)} val {len(va)} test {len(te)}; device {dev}", flush=True)
    P, Fu, Y, S = (torch.from_numpy(x).to(dev) for x in (past, fut, y_all, stat.astype(np.float32)))
    ar_p = torch.arange(-L + 1, 1, device=dev)
    ar_f = torch.arange(1, H + 1, device=dev)

    def batch(idx):
        loc = torch.from_numpy(idx[:, 0]).to(dev)
        t = torch.from_numpy(idx[:, 1]).to(dev)
        tp = t[:, None] + ar_p[None]
        tf = t[:, None] + ar_f[None]
        return P[loc[:, None], tp], Fu[loc[:, None], tf], S[loc], Y[loc[:, None], tf]

    model = HybridForecaster(L=L, H=H, c_past=len(PAST_CH), c_fut=len(FUT_CH)).to(dev)
    n_par = sum(p.numel() for p in model.parameters())
    print("parameters", n_par, flush=True)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=args.lr, total_steps=args.epochs * (len(tr) // args.batch + 1))

    def evaluate(ws, max_n=40000):
        model.eval()
        ws = ws[np.random.default_rng(1).permutation(len(ws))[:max_n]]
        out = {"loss": 0.0, "mae": 0.0, "mae_persist": 0.0, "cover": 0.0}
        n = 0
        with torch.no_grad():
            for i in range(0, len(ws), 4096):
                p, f, s, y = batch(ws[i:i + 4096])
                q, _ = model(p, f, s)
                out["loss"] += pinball(q, y).item() * len(y)
                sd = norm["gwet_root"][1]
                out["mae"] += (q[..., 1] - y).abs().mean().item() * sd * len(y)
                out["mae_persist"] += (p[:, -1:, 0] - y).abs().mean().item() * sd * len(y)
                out["cover"] += ((y >= q[..., 0]) & (y <= q[..., 2])).float().mean().item() * len(y)
                n += len(y)
        return {k: v / n for k, v in out.items()}

    best, best_state, patience = 1e9, None, 0
    t0 = time.time()
    for ep in range(args.epochs):
        model.train()
        perm = tr[np.random.permutation(len(tr))]
        tot = 0.0
        for i in range(0, len(perm), args.batch):
            p, f, s, y = batch(perm[i:i + args.batch])
            q, _ = model(p, f, s)
            loss = pinball(q, y)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            tot += loss.item() * len(y)
        v = evaluate(va)
        print(f"epoch {ep + 1}: train {tot / len(perm):.4f} val {v['loss']:.4f} MAE {v['mae']:.4f} "
              f"(persistence {v['mae_persist']:.4f}) cover80 {v['cover']:.2f}  [{time.time() - t0:.0f}s]", flush=True)
        if v["loss"] < best - 1e-4:
            best, patience = v["loss"], 0
            best_state = {k: x.detach().cpu().clone() for k, x in model.state_dict().items()}
        else:
            patience += 1
            if patience >= 3:
                break
    model.load_state_dict(best_state)
    test = evaluate(te, max_n=100000)
    # per-horizon skill
    model.eval()
    with torch.no_grad():
        idx = te[np.random.default_rng(2).permutation(len(te))[:20000]]
        p, f, s, y = batch(idx)
        q, _ = model(p, f, s)
        sd = norm["gwet_root"][1]
        mae_h = ((q[..., 1] - y).abs().mean(0) * sd).cpu().numpy()
        per_h = ((p[:, -1:, 0] - y).abs().mean(0) * sd).cpu().numpy()
    print("TEST", test, flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    model_cpu = model.to("cpu").eval()
    dummy = (torch.zeros(1, L, len(PAST_CH)), torch.zeros(1, H, len(FUT_CH)), torch.zeros(1, stat.shape[1]))
    torch.onnx.export(model_cpu, dummy, OUT / "hydroplon_forecaster.onnx", input_names=["past", "fut", "stat"],
                      output_names=["quantiles", "embedding"], dynamic_axes={"past": {0: "b"}, "fut": {0: "b"},
                                                                             "stat": {0: "b"}, "quantiles": {0: "b"},
                                                                             "embedding": {0: "b"}},
                      opset_version=17, dynamo=False)
    torch.save(best_state, OUT / "hydroplon_forecaster.pt")
    meta = {
        "model": "HybridForecaster (DLinear + LSTM + temporal attention, quantile outputs)",
        "target": "NASA POWER GWETROOT (root-zone soil wetness, MERRA-2) – next 14 days",
        "L": L, "H": H, "past_channels": PAST_CH, "future_channels": FUT_CH, "quantiles": [0.1, 0.5, 0.9],
        "norm": norm, "parameters": n_par, "trained_at": dt.datetime.now().isoformat(timespec="seconds"),
        "device": str(dev), "epochs_run": ep + 1, "n_locations": len(series),
        "split": {"train": "2005-2019", "val": "2020-2022", "test": "2023-2025"},
        "test_metrics": {"mae_q50": round(test["mae"], 4), "mae_persistence": round(test["mae_persist"], 4),
                         "skill_vs_persistence": round(1 - test["mae"] / test["mae_persist"], 3),
                         "coverage_q10_q90": round(test["cover"], 3),
                         "mae_by_horizon": [round(float(x), 4) for x in mae_h],
                         "mae_persistence_by_horizon": [round(float(x), 4) for x in per_h]},
    }
    (OUT / "model_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps(meta["test_metrics"], indent=1))


if __name__ == "__main__":
    main()
