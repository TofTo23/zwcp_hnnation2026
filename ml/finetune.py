"""Continual fine-tuning of the production TFT on new measurement data – with layer freezing and data mixing
(rehearsal) against catastrophic forgetting, then ONNX export for the backend.

Why: when a pretrained network is trained further only on new data (a new season, new measurement points,
sensor-derived series), its weights drift towards that data and it gets worse on everything else –
catastrophic forgetting (McCloskey & Cohen 1989; Kirkpatrick et al. 2017, PNAS 114:3521). Three standard,
complementary protections are used:
  1. freezing layers – the input representation (variable selection networks, static encoders, LSTM
     encoder/decoder) is kept fixed; only the upper part adapts (--freeze);
  2. data mixing / rehearsal – every batch contains a fraction of windows from the base training data
     (--replay-frac; Robins 1995; Rolnick et al. 2019, NeurIPS "Experience Replay for Continual Learning");
  3. L2-SP – penalty for moving away from the pretrained weights (--l2sp; Li, Grandvalet & Davel 2018, ICML).

Freeze levels (TFT modules, see ml/tft.py):
  none      – all layers trainable
  encoder   – frozen: static_vsn, cs_*, past_vsn, fut_vsn, enc, dec, lstm_gate   (trainable: enrichment,
              attention, position-wise GRN, gates, quantile head)
  attention – frozen additionally: enrich, attn, att_gate                         (trainable: ff, out_gate, head)
  head      – only the quantile output head

Usage
  python ml/finetune.py --new-from 2023-01-01 --new-to 2024-12-31 --freeze encoder --replay-frac 0.5
  python ml/finetune.py --compare --new-locs 6      # experiment: forgetting with vs without protection
New data: an NPZ in the format of ml/build_dataset.py (--new-data, default the base dataset); rebuild it with a
later END date in build_dataset.py to add new seasons, or add new locations.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
import train as T  # noqa: E402

MODEL_DIR = ROOT / "backend" / "data" / "model"
FROZEN = {
    "none": [],
    "encoder": ["static_vsn", "cs_sel", "cs_enr", "cs_h", "cs_c", "past_vsn", "fut_vsn", "enc", "dec", "lstm_gate"],
}
FROZEN["attention"] = FROZEN["encoder"] + ["enrich", "attn", "att_gate"]
FROZEN["head"] = FROZEN["attention"] + ["ff", "out_gate"]


def apply_freeze(model, level: str):
    for name, p in model.named_parameters():
        p.requires_grad = name.split(".")[0] not in FROZEN[level]
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def l2sp(model, ref: dict, alpha: float):
    def penalty(m):
        return alpha * sum(((p - ref[n]) ** 2).sum() for n, p in m.named_parameters() if p.requires_grad)
    return penalty


def load_base(dev, base_dir: Path = MODEL_DIR):
    meta = json.loads((base_dir / "model_meta.json").read_text(encoding="utf-8-sig"))
    if meta.get("arch") != "tft":
        raise SystemExit("Bazowy model nie jest TFT – najpierw: python ml/train.py")
    model = T.build_model("tft", meta["d_model"])
    model.load_state_dict(torch.load(base_dir / "hydroplon_forecaster.pt", map_location="cpu"))
    return model.to(dev), meta


def run_variant(name, base, data, new_tr, new_va, old_va, replay, args, dev, log):
    """Fine-tunes a copy of the base model with one protection setting."""
    model = copy.deepcopy(base).to(dev)
    level, frac, alpha = args["freeze"], args["replay_frac"], args["l2sp"]
    n_train = apply_freeze(model, level)
    ref = {n: p.detach().clone() for n, p in model.named_parameters()}
    va = new_va if args["val_new_only"] else np.concatenate(
        [new_va, old_va[np.random.default_rng(3).permutation(len(old_va))[:len(new_va)]]])
    log(f"== {name}: zamrożenie={level}, mieszanie={frac:.0%}, L2-SP={alpha:g}, trenowane parametry {n_train}")
    model, secs, eps = T.train_loop(model, data, new_tr, va, args["epochs"], args["batch"], args["lr"], args["patience"],
                                    extra_loss=l2sp(model, ref, alpha) if alpha > 0 else None,
                                    mix=(replay, frac) if frac > 0 else None, log=log)
    return model, {"trainable_params": n_train, "train_s": round(secs, 1), "epochs": eps}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-data", default=str(T.DATA))
    ap.add_argument("--new-from", default="2023-01-01")
    ap.add_argument("--new-to", default="2024-12-31")
    ap.add_argument("--test-from", default="2025-01-01")
    ap.add_argument("--test-to", default="2025-12-31")
    ap.add_argument("--new-locs", type=int, default=0, help="use only N random locations as new data (0 = all)")
    ap.add_argument("--freeze", default="encoder", choices=list(FROZEN))
    ap.add_argument("--replay-frac", type=float, default=0.5)
    ap.add_argument("--l2sp", type=float, default=1e-3)
    ap.add_argument("--epochs", type=int, default=15)
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--device", default="auto")
    ap.add_argument("--compare", action="store_true", help="run the forgetting experiment (several variants)")
    ap.add_argument("--out", default=None, help="save the fine-tuned model (ONNX, .pt, meta, replay) here")
    ap.add_argument("--base-dir", default=str(MODEL_DIR), help="folder with the base model (train.py output)")
    ap.add_argument("--patience", type=int, default=3, help="early stopping patience (99 = train all epochs)")
    ap.add_argument("--val-new-only", action="store_true",
                    help="select the epoch on new data only (naive practice; default: new + old data)")
    ap.add_argument("--tag", default=None, help="name of the results file in ml/results/")
    args = ap.parse_args()
    dev = torch.device("cuda" if (args.device == "auto" and torch.cuda.is_available()) else
                       (args.device if args.device != "auto" else "cpu"))
    torch.manual_seed(0)
    base, meta = load_base(dev, Path(args.base_dir))
    norm = {k: tuple(v) for k, v in meta["norm"].items()}
    data = T.Data(Path(args.new_data), dev, norm=norm)  # base normalisation – same input space
    d = dt.date.fromisoformat
    new_all = data.windows(d(args.new_from), d(args.new_to), 1)
    test_new = data.windows(d(args.test_from), d(args.test_to), 1)
    locs = np.arange(data.n_loc)
    if args.new_locs:
        locs = np.sort(np.random.default_rng(11).choice(data.n_loc, args.new_locs, replace=False))
        new_all = new_all[np.isin(new_all[:, 0], locs)]
        test_new = test_new[np.isin(test_new[:, 0], locs)]
    cut = int(len(np.unique(new_all[:, 1])) * 0.8)  # last 20 % of the new period = validation
    t_cut = np.unique(new_all[:, 1])[cut]
    new_tr, new_va = new_all[new_all[:, 1] < t_cut - 14], new_all[new_all[:, 1] >= t_cut]
    replay = data.windows(d("2005-01-01"), d("2019-12-31"), 2)          # base training data
    old_va = data.windows(d("2020-01-01"), d("2022-12-31"), 3)           # base validation period
    old_eval = old_va[~np.isin(old_va[:, 0], locs)] if args.new_locs else old_va
    log = lambda m: print(m, flush=True)  # noqa: E731
    log(f"nowe dane: {len(new_tr)} okien uczących, {len(new_va)} walidacyjnych, test {len(test_new)}; "
        f"lokalizacje {'wszystkie' if not args.new_locs else list(map(int, locs))}; bufor powtórek {len(replay)}")

    def score(model):
        return {"new_test": T.evaluate(model, data, test_new), "old": T.evaluate(model, data, old_eval, 60000)}

    results = {"base": score(base)}
    variants = ({"Pełne douczanie bez ochrony": dict(freeze="none", replay_frac=0.0, l2sp=0.0),
                 "Zamrożony koder + mieszanie 50% + L2-SP": dict(freeze="encoder", replay_frac=0.5, l2sp=1e-3),
                 "Tylko górne warstwy + mieszanie 50%": dict(freeze="attention", replay_frac=0.5, l2sp=0.0)}
                if args.compare else
                {"Wybrany wariant": dict(freeze=args.freeze, replay_frac=args.replay_frac, l2sp=args.l2sp)})
    chosen = None
    for name, v in variants.items():
        model, info = run_variant(name, base, data, new_tr, new_va, old_va, replay,
                                  {**v, "epochs": args.epochs, "batch": args.batch, "lr": args.lr,
                                   "patience": args.patience, "val_new_only": args.val_new_only}, dev, log)
        results[name] = {**score(model), **info, **v}
        r, b = results[name], results["base"]
        log(f"   RMSE nowe dane {b['new_test']['rmse']:.4f} → {r['new_test']['rmse']:.4f}; "
            f"stare dane {b['old']['rmse']:.4f} → {r['old']['rmse']:.4f} "
            f"(zapominanie {100 * (r['old']['rmse'] / b['old']['rmse'] - 1):+.1f}%)")
        if not args.compare or name.startswith("Zamrożony"):
            chosen = model

    res_dir = ROOT / "ml" / "results"
    res_dir.mkdir(parents=True, exist_ok=True)
    tag = args.tag or ("finetune_experiment" if args.compare else "finetune")
    env = {"new_period": [args.new_from, args.new_to], "test_period": [args.test_from, args.test_to],
           "new_locations": None if not args.new_locs else list(map(int, locs)),
           "old_eval": "2020–2022" + (" (lokalizacje spoza nowych danych)" if args.new_locs else ""),
           "device": str(dev), "when": dt.datetime.now().isoformat(timespec="minutes"),
           "lr": args.lr, "epochs": args.epochs, "patience": args.patience,
           "epoch_selection": "nowe dane" if args.val_new_only else "nowe + stare dane"}
    (res_dir / f"{tag}.json").write_text(json.dumps({"env": env, "results": results}, indent=1, ensure_ascii=False),
                                         encoding="utf-8")
    lines = [f"Nowe dane {args.new_from} – {args.new_to} ({'wszystkie lokalizacje' if not args.new_locs else f'{args.new_locs} lokalizacji'}), "
             f"test nowych danych {args.test_from} – {args.test_to}; stare dane: {env['old_eval']}. "
             f"Krok uczenia {args.lr:g}, do {args.epochs} epok, wybór epoki na: {env['epoch_selection']}"
             f"{', bez wczesnego zatrzymania' if args.patience >= 99 else ''}.", "",
             "| Wariant | Trenowane parametry | RMSE – nowe dane | RMSE – stare dane | Zapominanie | Pinball – nowe | Trening [s] |",
             "|---|---|---|---|---|---|---|"]
    b = results["base"]
    lines.append(f"| Model bazowy (bez douczania) | 0 | {b['new_test']['rmse']:.4f} | {b['old']['rmse']:.4f} | – | "
                 f"{b['new_test']['pinball']:.5f} | – |")
    for name, r in results.items():
        if name == "base":
            continue
        lines.append(f"| {name} | {r['trainable_params']:,} | {r['new_test']['rmse']:.4f} | {r['old']['rmse']:.4f} | "
                     f"{100 * (r['old']['rmse'] / b['old']['rmse'] - 1):+.1f}% | {r['new_test']['pinball']:.5f} | "
                     f"{r['train_s']:.0f} |".replace(",", " "))
    (res_dir / f"{tag}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))

    if args.out and chosen is not None:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        for p in chosen.parameters():
            p.requires_grad = True
        torch.save({k: v.cpu() for k, v in chosen.state_dict().items()}, out / "hydroplon_forecaster.pt")
        T.replay_buffer(chosen, data, np.concatenate([replay, new_tr]), 2000, out / "replay_buffer.npz")
        parity = T.export_onnx(chosen, out / "hydroplon_forecaster.onnx", data.stat.shape[1])
        new_meta = {**meta, "trained_at": dt.datetime.now().isoformat(timespec="seconds"),
                    "fine_tuned": {**env, "freeze": args.freeze, "replay_frac": args.replay_frac, "l2sp": args.l2sp,
                                   "metrics": results[next(k for k in results if k != "base")]["new_test"]},
                    "onnx": {**meta.get("onnx", {}), "parity_max_abs_diff": parity}}
        (out / "model_meta.json").write_text(json.dumps(new_meta, indent=1, ensure_ascii=False), encoding="utf-8")
        log(f"zapisano douczony model w {out} (ONNX max |Δ| = {parity:.1e})")


if __name__ == "__main__":
    main()
