"""Farm-level fine-tuning of the TFT output head – frozen network, data mixing, L2-SP (numpy only, no PyTorch).

The TFT is split into a frozen feature extractor (everything up to the decoder embedding z, ONNX output
"embedding") and the quantile head (Linear d→3) – the same composition as in ml/tft.py:
    raw = z·Wᵀ + b ;  q50 = base + raw₁ ;  q10 = q50 − softplus(raw₀) ;  q90 = q50 + softplus(raw₂)
(base = last observed value, normalised). Only W and b are trained on the farm's sensor readings (converted to
the model scale), so the network keeps everything learnt from 120 locations × 20 years ("layer freezing").

Protection against catastrophic forgetting (the farm has few, autocorrelated readings):
  * data mixing / rehearsal – every update uses the farm samples together with a fixed sample of base-training
    pairs (embedding, target) from `replay_buffer.npz` written by ml/train.py (Rolnick et al. 2019);
    the farm share of the loss weight is `farm_share` (default 0.5);
  * L2-SP – penalty α‖θ − θ₀‖² towards the pretrained head (Li, Grandvalet & Davel 2018).
Loss: pinball for q = 0.1 / 0.5 / 0.9; optimiser: Adam (Kingma & Ba 2015), fixed seed – deterministic.
"""
from __future__ import annotations

import numpy as np

QS = np.array([0.1, 0.5, 0.9])


def _softplus(x):
    return np.logaddexp(0.0, x)


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def head_quantiles(z: np.ndarray, base: np.ndarray, W: np.ndarray, b: np.ndarray) -> np.ndarray:
    """z [N, d], base [N] → quantiles [N, 3] (normalised scale)."""
    raw = z @ W.T + b
    med = base + raw[:, 1]
    return np.stack([med - _softplus(raw[:, 0]), med, med + _softplus(raw[:, 2])], axis=1)


def pinball(q: np.ndarray, y: np.ndarray, w: np.ndarray | None = None) -> float:
    d = y[:, None] - q
    loss = np.maximum(QS * d, (QS - 1) * d).mean(axis=1)
    return float(np.average(loss, weights=w))


def replay_sample(buf: dict, n: int = 1024, seed: int = 0):
    """Fixed random (window, horizon) pairs from the base training data."""
    emb, base, y = buf["emb"], buf["base"], buf["y"]
    rng = np.random.default_rng(seed)
    wi = rng.integers(0, emb.shape[0], n)
    hi = rng.integers(0, emb.shape[1], n)
    return emb[wi, hi].astype(np.float64), base[wi].astype(np.float64), y[wi, hi].astype(np.float64)


def finetune_head(z_farm, base_farm, y_farm, W0, b0, replay=None, farm_share: float = 0.5, l2sp: float = 0.05,
                  steps: int = 200, lr: float = 0.01):
    """Returns the fine-tuned (W, b). Inputs on the normalised model scale; z_farm [F, d]."""
    z_farm = np.asarray(z_farm, float)
    base_farm = np.asarray(base_farm, float)
    y_farm = np.asarray(y_farm, float)
    if replay is not None and len(replay[0]):
        zr, br, yr = replay
        Z = np.concatenate([z_farm, zr])
        B = np.concatenate([base_farm, br])
        Y = np.concatenate([y_farm, yr])
        wts = np.concatenate([np.full(len(z_farm), farm_share / len(z_farm)),
                              np.full(len(zr), (1 - farm_share) / len(zr))])
    else:
        Z, B, Y = z_farm, base_farm, y_farm
        wts = np.full(len(Z), 1.0 / len(Z))
    W, b = np.array(W0, float).copy(), np.array(b0, float).copy()
    W0, b0 = W.copy(), b.copy()
    mW, vW, mb, vb = np.zeros_like(W), np.zeros_like(W), np.zeros_like(b), np.zeros_like(b)
    b1, b2, eps = 0.9, 0.999, 1e-8
    for t in range(1, steps + 1):
        raw = Z @ W.T + b
        sp0, sp2 = _softplus(raw[:, 0]), _softplus(raw[:, 2])
        med = B + raw[:, 1]
        q = np.stack([med - sp0, med, med + sp2], axis=1)
        d = Y[:, None] - q
        g = np.where(d > 0, -QS, 1 - QS) / 3.0 * wts[:, None]  # dLoss/dq (mean over quantiles, weighted)
        graw = np.empty_like(raw)
        graw[:, 1] = g.sum(axis=1)                                # every quantile moves with the median
        graw[:, 0] = -_sigmoid(raw[:, 0]) * g[:, 0]
        graw[:, 2] = _sigmoid(raw[:, 2]) * g[:, 2]
        gW = graw.T @ Z + 2 * l2sp * (W - W0)
        gb = graw.sum(axis=0) + 2 * l2sp * (b - b0)
        mW = b1 * mW + (1 - b1) * gW
        vW = b2 * vW + (1 - b2) * gW ** 2
        mb = b1 * mb + (1 - b1) * gb
        vb = b2 * vb + (1 - b2) * gb ** 2
        c1, c2 = 1 - b1 ** t, 1 - b2 ** t
        W -= lr * (mW / c1) / (np.sqrt(vW / c2) + eps)
        b -= lr * (mb / c1) / (np.sqrt(vb / c2) + eps)
    return W, b
