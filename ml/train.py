"""Train the production soil-moisture forecaster (Temporal Fusion Transformer) and export it to ONNX.

Usage (CUDA GPU, Colab or CPU):
    python ml/train.py --device auto                 # TFT, d = 64 (benchmark winner, ml/results/benchmark_full.md)
    python ml/train.py --arch dlstm                  # previous DLinear + LSTM + attention model
Outputs in backend/data/model/:
    hydroplon_forecaster.onnx   – inference graph (inputs past/fut/stat, outputs quantiles/embedding)
    hydroplon_forecaster.pt     – PyTorch weights (start point for ml/finetune.py)
    model_meta.json             – normalisation, metrics, ONNX parity check
    replay_buffer.npz           – frozen-network embeddings + targets of base-training windows and the base
                                  output head: used by the backend to fine-tune the head on a farm's sensor
                                  readings while mixing in base data (protection against catastrophic forgetting)

Split by time (no leakage): train 2005-2019, validation 2020-2022 (early stopping), test 2023-2025.

ONNX export notes (why TFT is harder than an LSTM): the variable-selection networks use batched per-variable
GRNs (einsum), the GRNs/gates use GLU, and the interpretable attention uses a causal mask with -inf. All of them
map to standard ONNX ops in opset 17 (Einsum, Split+Sigmoid+Mul, Where, Softmax, LSTM); dynamic batch size is
kept by deriving every reshape from the runtime tensor shape. The export is verified numerically against
PyTorch for batch sizes 1, 3 and 7 (max |Δ| stored in model_meta.json) – the build fails if it exceeds 1e-4.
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

DATA = ROOT / "ml" / "data" / "power_pl.npz"
OUT = ROOT / "backend" / "data" / "model"
QS = (0.1, 0.5, 0.9)


def build_model(arch: str, d: int):
    if arch == "tft":
        from tft import TFT

        return TFT(L=L, H=H, c_past=len(PAST_CH), c_fut=len(FUT_CH), d=d)
    from model import HybridForecaster

    return HybridForecaster(L=L, H=H, c_past=len(PAST_CH), c_fut=len(FUT_CH))


class Data:
    """Normalised tensors of all locations + window sampler (shared with ml/finetune.py)."""

    def __init__(self, path: Path, dev, norm: dict | None = None):
        z = np.load(path)
        start = dt.date.fromisoformat(str(z["start"]))
        meta = z["meta"]
        n_loc, n_days = z["precip"].shape
        self.dates = [start + dt.timedelta(days=i) for i in range(n_days)]
        series = [make_series(z["precip"][i], z["et0"][i], z["tmax"][i], z["tmin"][i], z["gwet_root"][i],
                              z["gwet_top"][i], z["doy"], int(meta[i, 2])) for i in range(n_loc)]
        self.stat = np.stack([static_vec(int(m[2]), float(m[0]), float(m[1])) for m in meta]).astype(np.float32)
        if norm is None:  # statistics of the base training period only
            t_tr = self.index(dt.date(2019, 12, 31))
            norm = {}
            for c in set(PAST_CH + FUT_CH):
                if c.startswith("doy"):
                    continue
                v = np.concatenate([s[c][:t_tr] for s in series])
                norm[c] = (float(np.nanmean(v)), float(np.nanstd(v) + 1e-6))
        self.norm = norm
        tr = lambda s, c: (s[c] - norm[c][0]) / norm[c][1] if c in norm else s[c]  # noqa: E731
        past = np.nan_to_num(np.stack([np.stack([tr(s, c) for c in PAST_CH], -1) for s in series]).astype(np.float32))
        fut = np.nan_to_num(np.stack([np.stack([tr(s, c) for c in FUT_CH], -1) for s in series]).astype(np.float32))
        self.valid = np.isfinite(np.stack([s["gwet_root"] for s in series]))
        self.dev = dev
        self.P = torch.from_numpy(past).to(dev)
        self.F = torch.from_numpy(fut).to(dev)
        self.Y = torch.from_numpy(past[:, :, 0].copy()).to(dev)
        self.S = torch.from_numpy(self.stat).to(dev)
        self.ar_p = torch.arange(-L + 1, 1, device=dev)
        self.ar_f = torch.arange(1, H + 1, device=dev)
        self.n_loc, self.n_days = n_loc, n_days

    def index(self, d: dt.date) -> int:
        return (d - self.dates[0]).days

    def windows(self, d0: dt.date, d1: dt.date, stride: int = 1) -> np.ndarray:
        """(location, t) with t = last observed day, all targets t+1..t+H inside [d0, d1]."""
        t0 = max(self.index(d0) - 1, L - 1)
        t1 = min(self.index(d1) - H, self.n_days - H - 1)
        ts = np.arange(t0, t1 + 1, stride)
        w = np.array(np.meshgrid(np.arange(self.n_loc), ts)).reshape(2, -1).T
        ok = self.valid[w[:, 0], w[:, 1]]
        for h in range(1, H + 1):
            ok &= self.valid[w[:, 0], w[:, 1] + h]
        return w[ok]

    def batch(self, idx: np.ndarray):
        loc = torch.from_numpy(idx[:, 0]).to(self.dev)
        t = torch.from_numpy(idx[:, 1]).to(self.dev)
        return (self.P[loc[:, None], t[:, None] + self.ar_p[None]], self.F[loc[:, None], t[:, None] + self.ar_f[None]],
                self.S[loc], self.Y[loc[:, None], t[:, None] + self.ar_f[None]])


def pinball(q, y):
    loss = 0.0
    for i, a in enumerate(QS):
        d = y - q[..., i]
        loss = loss + torch.maximum(a * d, (a - 1) * d).mean()
    return loss


@torch.no_grad()
def evaluate(model, data: Data, W: np.ndarray, max_n: int | None = None) -> dict:
    model.eval()
    if max_n and len(W) > max_n:
        W = W[np.random.default_rng(1).permutation(len(W))[:max_n]]
    sd = data.norm["gwet_root"][1]
    se = ae = ap = pin = cov = width = 0.0
    n = 0
    for i in range(0, len(W), 2048):
        p, f, s, y = data.batch(W[i:i + 2048])
        q, _ = model(p, f, s)
        q = torch.sort(q, dim=-1).values
        e = (q[..., 1] - y) * sd
        se += (e ** 2).sum().item()
        ae += e.abs().sum().item()
        ap += ((p[:, -1:, 0] - y) * sd).abs().sum().item()
        pin += pinball(q, y).item() / len(QS) * sd * y.numel()  # mean over the 3 quantiles
        cov += ((y >= q[..., 0]) & (y <= q[..., 2])).float().sum().item()
        width += ((q[..., 2] - q[..., 0]) * sd).sum().item()
        n += y.numel()
    return {"rmse": (se / n) ** 0.5, "mae": ae / n, "mae_persistence": ap / n, "pinball": pin / n,
            "coverage_q10_q90": cov / n, "width_q10_q90": width / n, "n_windows": int(len(W))}


def train_loop(model, data: Data, tr: np.ndarray, va: np.ndarray, epochs: int, batch: int, lr: float,
               patience: int, params=None, extra_loss=None, mix=None, log=print):
    """AdamW + OneCycle, early stopping on validation pinball. `mix=(replay_windows, fraction)` mixes base
    windows into every batch (rehearsal); `extra_loss(model)` adds a regulariser (e.g. L2-SP)."""
    params = [p for p in (params if params is not None else model.parameters()) if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=1e-4)
    steps = epochs * (len(tr) // batch + 1)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=steps)
    vsub = va[np.random.default_rng(1).permutation(len(va))[:40000]]
    rng = np.random.default_rng(0)
    best, best_state, bad, t0 = float("inf"), None, 0, time.time()
    for ep in range(epochs):
        model.train()
        perm = tr[rng.permutation(len(tr))]
        for i in range(0, len(perm), batch):
            idx = perm[i:i + batch]
            if mix is not None:
                rep, frac = mix
                k = int(round(len(idx) * frac / (1 - frac)))
                idx = np.concatenate([idx, rep[rng.integers(0, len(rep), k)]])
            p, f, s, y = data.batch(idx)
            q, _ = model(p, f, s)
            loss = pinball(q, y)
            if extra_loss is not None:
                loss = loss + extra_loss(model)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()
            sched.step()
        v = evaluate(model, data, vsub)
        log(f"  epoka {ep + 1}: walidacja pinball {v['pinball']:.5f}, RMSE {v['rmse']:.4f} [{time.time() - t0:.0f} s]")
        if v["pinball"] < best - 1e-6:
            best, bad = v["pinball"], 0
            best_state = {k: x.detach().cpu().clone() for k, x in model.state_dict().items()}
        else:
            bad += 1
            if bad >= patience:
                break
    model.load_state_dict(best_state)
    return model, time.time() - t0, ep + 1


def export_onnx(model, path: Path, n_static: int) -> float:
    """Export with dynamic batch and verify against PyTorch; returns max |Δ| over batch sizes 1, 3, 7."""
    import onnxruntime as ort

    m = model.to("cpu").eval()
    dummy = (torch.zeros(2, L, len(PAST_CH)), torch.zeros(2, H, len(FUT_CH)), torch.zeros(2, n_static))
    torch.onnx.export(m, dummy, path, input_names=["past", "fut", "stat"], output_names=["quantiles", "embedding"],
                      dynamic_axes={k: {0: "b"} for k in ("past", "fut", "stat", "quantiles", "embedding")},
                      opset_version=17, dynamo=False)
    sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    g = torch.Generator().manual_seed(0)
    worst = 0.0
    for b in (1, 3, 7):
        x = (torch.randn(b, L, len(PAST_CH), generator=g), torch.randn(b, H, len(FUT_CH), generator=g),
             torch.randn(b, n_static, generator=g))
        with torch.no_grad():
            q_t, e_t = m(*x)
        q_o, e_o = sess.run(["quantiles", "embedding"], {"past": x[0].numpy(), "fut": x[1].numpy(),
                                                          "stat": x[2].numpy()})
        worst = max(worst, float(np.abs(q_o - q_t.numpy()).max()), float(np.abs(e_o - e_t.numpy()).max()))
    if worst > 1e-4:
        raise RuntimeError(f"ONNX niezgodny z PyTorch: max |Δ| = {worst:.2e}")
    return worst


@torch.no_grad()
def replay_buffer(model, data: Data, W: np.ndarray, n: int, path: Path):
    """Embeddings of the frozen network (input of the output head) + normalised targets of base windows."""
    model = model.to(data.dev).eval()
    W = W[np.random.default_rng(7).permutation(len(W))[:n]]
    embs, bases, ys = [], [], []
    for i in range(0, len(W), 1024):
        p, f, s, y = data.batch(W[i:i + 1024])
        _, e = model(p, f, s)
        embs.append(e.cpu().numpy().astype(np.float16))
        bases.append(p[:, -1, 0].cpu().numpy())
        ys.append(y.cpu().numpy())
    head = model.head
    np.savez_compressed(path, emb=np.concatenate(embs), base=np.concatenate(bases).astype(np.float32),
                        y=np.concatenate(ys).astype(np.float32), head_w=head.weight.cpu().numpy(),
                        head_b=head.bias.cpu().numpy())


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--arch", default="tft", choices=["tft", "dlstm"])
    ap.add_argument("--d", type=int, default=64)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--batch", type=int, default=1024)
    ap.add_argument("--lr", type=float, default=None)
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--patience", type=int, default=4)
    ap.add_argument("--device", default="auto")
    ap.add_argument("--replay", type=int, default=2000, help="windows in the replay buffer for the backend")
    ap.add_argument("--out", default=str(OUT), help="output folder (default: backend/data/model)")
    args = ap.parse_args()
    out = Path(args.out)
    dev = torch.device("cuda" if (args.device == "auto" and torch.cuda.is_available()) else
                       (args.device if args.device != "auto" else "cpu"))
    if dev.type == "cuda":
        torch.backends.cuda.matmul.allow_tf32 = True
        torch.backends.cudnn.allow_tf32 = True
    torch.manual_seed(0)
    np.random.seed(0)
    data = Data(DATA, dev)
    tr = data.windows(dt.date(2005, 1, 1), dt.date(2019, 12, 31), args.stride)
    va = data.windows(dt.date(2020, 1, 1), dt.date(2022, 12, 31), 3)
    te = data.windows(dt.date(2023, 1, 1), dt.date(2025, 12, 31), 1)
    print(f"okna: trening {len(tr)}, walidacja {len(va)}, test {len(te)}; {args.arch} na {dev}", flush=True)
    model = build_model(args.arch, args.d).to(dev)
    n_par = sum(p.numel() for p in model.parameters())
    lr = args.lr or (1e-3 if args.arch == "tft" else 2e-3)
    model, train_s, epochs = train_loop(model, data, tr, va, args.epochs, args.batch, lr, args.patience,
                                        log=lambda m: print(m, flush=True))
    out.mkdir(parents=True, exist_ok=True)
    # save the weights first – nothing after training may lose them
    torch.save({k: v.cpu() for k, v in model.state_dict().items()}, out / "hydroplon_forecaster.pt")
    if dev.type == "cuda":
        torch.cuda.empty_cache()
    test = evaluate(model, data, te)
    model.eval()
    sd = data.norm["gwet_root"][1]
    err_h = np.zeros(H)
    per_h = np.zeros(H)
    idx_all = te[np.random.default_rng(2).permutation(len(te))[:20000]]
    with torch.no_grad():
        for i in range(0, len(idx_all), 2048):  # chunks: TFT activations are large (VSN per variable)
            p, f, s, y = data.batch(idx_all[i:i + 2048])
            q, _ = model(p, f, s)
            err_h += ((q[..., 1] - y).abs().sum(0) * sd).cpu().numpy()
            per_h += ((p[:, -1:, 0] - y).abs().sum(0) * sd).cpu().numpy()
    by_h, per_h = err_h / len(idx_all), per_h / len(idx_all)
    print("TEST", json.dumps(test), flush=True)
    if args.arch == "tft":
        replay_buffer(model, data, np.concatenate([tr, va]), args.replay, out / "replay_buffer.npz")
    parity = export_onnx(model, out / "hydroplon_forecaster.onnx", data.stat.shape[1])
    print(f"ONNX zgodny z PyTorch: max |Δ| = {parity:.2e}", flush=True)
    names = {"tft": "Temporal Fusion Transformer (Lim i in. 2021), wyjście kwantylowe",
             "dlstm": "HybridForecaster (DLinear + LSTM + temporal attention, quantile outputs)"}
    meta = {
        "model": names[args.arch], "arch": args.arch, "d_model": args.d if args.arch == "tft" else None,
        "target": "NASA POWER GWETROOT (root-zone soil wetness, MERRA-2) – next 14 days",
        "L": L, "H": H, "past_channels": PAST_CH, "future_channels": FUT_CH, "quantiles": list(QS),
        "norm": data.norm, "parameters": n_par, "trained_at": dt.datetime.now().isoformat(timespec="seconds"),
        "device": str(dev) if dev.type != "cuda" else torch.cuda.get_device_name(0),
        "epochs_run": epochs, "train_seconds": round(train_s), "n_locations": data.n_loc,
        "split": {"train": "2005-2019", "val": "2020-2022", "test": "2023-2025"},
        "onnx": {"opset": 17, "parity_max_abs_diff": parity, "dynamic_batch": True},
        "test_metrics": {"rmse": round(test["rmse"], 4), "mae_q50": round(test["mae"], 4),
                         "mae_persistence": round(test["mae_persistence"], 4),
                         "skill_vs_persistence": round(1 - test["mae"] / test["mae_persistence"], 3),
                         "pinball": round(test["pinball"], 5), "coverage_q10_q90": round(test["coverage_q10_q90"], 3),
                         "width_q10_q90": round(test["width_q10_q90"], 4),
                         "mae_by_horizon": [round(float(x), 4) for x in by_h],
                         "mae_persistence_by_horizon": [round(float(x), 4) for x in per_h]},
    }
    (out / "model_meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(meta["test_metrics"], indent=1))


if __name__ == "__main__":
    main()
