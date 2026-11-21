"""HydroPlon hybrid forecaster: DLinear + LSTM encoder + temporal attention decoder with future covariates.

            target history ──► DLinear (trend/seasonal linear maps, Zeng et al. 2023) ──► base(h)
past covariates + static ──► LSTM encoder ──┐
future covariates (forecast) + static ──► queries ──► multi-head temporal attention ──► MLP ──► e(h) ──► head
                                                                                               (embedding,
                                                                                                fine-tuned
                                                                                                per farm)
output(h) = base(h) + head(e(h))  as monotone quantiles q10 ≤ q50 ≤ q90 (pinball loss)

Why not DLinear or LSTM-attention alone?
  * DLinear cannot use known future inputs (weather forecast) – soil moisture is forcing-driven.
  * LSTM-attention alone tends to under-use strong persistence; the DLinear branch gives a robust,
    interpretable autoregressive baseline and fast convergence.
  * The physics feature (FAO-56-type bucket) in past and future inputs guides the network (physics-guided ML).
~60k parameters – trains in minutes on a Colab T4 / 16 GB GPU, or on CPU.
"""
from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F


class HybridForecaster(nn.Module):
    def __init__(self, L=60, H=14, c_past=9, c_fut=7, n_static=7, d=48, heads=4, emb=32, ma_kernel=7):
        super().__init__()
        self.L, self.H, self.k = L, H, ma_kernel
        self.trend_lin = nn.Linear(L, H)
        self.seas_lin = nn.Linear(L, H)
        self.static = nn.Sequential(nn.Linear(n_static, d), nn.GELU())
        self.inp = nn.Linear(c_past, d)
        self.lstm = nn.LSTM(d, d, batch_first=True)
        self.fut = nn.Sequential(nn.Linear(c_fut, d), nn.GELU(), nn.Linear(d, d))
        self.pos = nn.Parameter(torch.zeros(H, d))
        self.attn = nn.MultiheadAttention(d, heads, batch_first=True)
        self.norm = nn.LayerNorm(d)
        self.dec = nn.Sequential(nn.Linear(2 * d, d), nn.GELU(), nn.Linear(d, emb), nn.GELU())
        self.head = nn.Linear(emb, 3)

    def moving_avg(self, y):
        pad = (self.k - 1) // 2
        yp = torch.cat([y[:, :1].repeat(1, pad), y, y[:, -1:].repeat(1, self.k - 1 - pad)], dim=1)
        return F.avg_pool1d(yp.unsqueeze(1), self.k, stride=1).squeeze(1)

    def forward(self, past, fut, stat):
        y = past[:, :, 0]
        trend = self.moving_avg(y)
        base = self.trend_lin(trend) + self.seas_lin(y - trend)  # (B, H)
        s = self.static(stat)
        h, _ = self.lstm(self.inp(past) + s[:, None, :])
        q = self.fut(fut) + self.pos[None] + s[:, None, :]
        ctx, _ = self.attn(q, h, h, need_weights=False)
        ctx = self.norm(ctx + q)
        e = self.dec(torch.cat([q, ctx], dim=-1))  # (B, H, emb) – embedding used for farm fine-tuning
        raw = self.head(e)
        med = base + raw[..., 1]
        lo = med - F.softplus(raw[..., 0])
        hi = med + F.softplus(raw[..., 2])
        return torch.stack([lo, med, hi], dim=-1), e


def pinball(pred, y, qs=(0.1, 0.5, 0.9)):
    loss = 0.0
    for i, q in enumerate(qs):
        d = y - pred[..., i]
        loss = loss + torch.maximum(q * d, (q - 1) * d).mean()
    return loss
