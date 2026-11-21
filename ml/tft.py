"""Temporal Fusion Transformer (Lim, Arık, Loeff & Pfister 2021, Int. J. Forecasting 37(4)) – compact, faithful
PyTorch implementation for the HydroPlon benchmark (no pytorch-forecasting dependency).

Components (as in the paper):
  * static covariate encoder -> 4 context vectors (variable selection, enrichment, LSTM h0, c0)
  * variable selection networks (per-variable GRN + softmax weights) for past and known-future inputs
  * LSTM encoder (past L days) / LSTM decoder (future H days) + gated skip connection
  * static enrichment GRN
  * interpretable multi-head attention (shared values, causal mask)
  * position-wise GRN + gated skip, quantile outputs (q10 <= q50 <= q90, pinball loss)
Target is modelled relative to the last observation (window normalisation, as pytorch-forecasting's
EncoderNormalizer); same inputs as the production model: PAST_CH / FUT_CH / static vector.
"""
from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F


class GRN(nn.Module):
    def __init__(self, d_in, d_hid, d_out, d_ctx=None, dropout=0.1):
        super().__init__()
        self.skip = nn.Linear(d_in, d_out) if d_in != d_out else nn.Identity()
        self.fc1 = nn.Linear(d_in, d_hid)
        self.ctx = nn.Linear(d_ctx, d_hid, bias=False) if d_ctx else None
        self.fc2 = nn.Linear(d_hid, d_hid)
        self.drop = nn.Dropout(dropout)
        self.gate = nn.Linear(d_hid, 2 * d_out)
        self.norm = nn.LayerNorm(d_out)

    def forward(self, x, c=None):
        a = self.fc1(x)
        if self.ctx is not None and c is not None:
            a = a + self.ctx(c)
        a = self.fc2(F.elu(a))
        a = F.glu(self.gate(self.drop(a)), dim=-1)
        return self.norm(self.skip(x) + a)


class GateAddNorm(nn.Module):
    def __init__(self, d, dropout=0.1):
        super().__init__()
        self.drop = nn.Dropout(dropout)
        self.gate = nn.Linear(d, 2 * d)
        self.norm = nn.LayerNorm(d)

    def forward(self, x, skip):
        return self.norm(skip + F.glu(self.gate(self.drop(x)), dim=-1))


class VSN(nn.Module):
    """Variable selection network: scalar inputs -> per-variable embeddings -> per-variable GRNs (batched with
    einsum) weighted by a softmax computed from all variables (+ static context)."""

    def __init__(self, n, d, d_ctx=None, dropout=0.1):
        super().__init__()
        self.emb_w = nn.Parameter(torch.randn(n, d) * 0.1)
        self.emb_b = nn.Parameter(torch.zeros(n, d))
        self.sel = GRN(n * d, d, n, d_ctx, dropout)
        s = d ** -0.5
        self.w1 = nn.Parameter(torch.randn(n, d, d) * s)
        self.b1 = nn.Parameter(torch.zeros(n, d))
        self.w2 = nn.Parameter(torch.randn(n, d, d) * s)
        self.b2 = nn.Parameter(torch.zeros(n, d))
        self.wg = nn.Parameter(torch.randn(n, d, 2 * d) * s)
        self.bg = nn.Parameter(torch.zeros(n, 2 * d))
        self.drop = nn.Dropout(dropout)
        self.norm = nn.LayerNorm(d)

    def forward(self, x, c=None):  # x [B, T, n], c [B, d] or None
        B, T, n = x.shape
        e = x.unsqueeze(-1) * self.emb_w + self.emb_b  # [B, T, n, d]
        w = torch.softmax(self.sel(e.reshape(B, T, -1), None if c is None else c[:, None, :]), dim=-1)
        a = F.elu(torch.einsum("btnd,nde->btne", e, self.w1) + self.b1)
        a = torch.einsum("btnd,nde->btne", a, self.w2) + self.b2
        a = F.glu(torch.einsum("btnd,nde->btne", self.drop(a), self.wg) + self.bg, dim=-1)
        v = self.norm(e + a)
        return (w.unsqueeze(-1) * v).sum(2), w


class InterpretableMHA(nn.Module):
    def __init__(self, d, heads=4, dropout=0.1):
        super().__init__()
        self.h, self.dk = heads, d // heads
        self.q = nn.Linear(d, self.dk * heads)
        self.k = nn.Linear(d, self.dk * heads)
        self.v = nn.Linear(d, self.dk)  # values shared across heads -> interpretable average attention
        self.out = nn.Linear(self.dk, d)
        self.drop = nn.Dropout(dropout)

    def forward(self, q, k, v, mask):
        B, Tq, _ = q.shape
        Tk = k.shape[1]
        Q = self.q(q).view(B, Tq, self.h, self.dk).transpose(1, 2)
        K = self.k(k).view(B, Tk, self.h, self.dk).transpose(1, 2)
        V = self.v(v)[:, None]
        att = (Q @ K.transpose(-1, -2)) * self.dk ** -0.5
        att = self.drop(att.masked_fill(mask, float("-inf")).softmax(-1))
        return self.out((att @ V).mean(1)), att.mean(1)


class TFT(nn.Module):
    def __init__(self, L=60, H=14, c_past=9, c_fut=7, n_static=7, d=64, heads=4, dropout=0.1):
        super().__init__()
        self.L, self.H = L, H
        self.static_vsn = VSN(n_static, d, None, dropout)
        self.cs_sel, self.cs_enr, self.cs_h, self.cs_c = (GRN(d, d, d, None, dropout) for _ in range(4))
        self.past_vsn = VSN(c_past, d, d, dropout)
        self.fut_vsn = VSN(c_fut, d, d, dropout)
        self.enc = nn.LSTM(d, d, batch_first=True)
        self.dec = nn.LSTM(d, d, batch_first=True)
        self.lstm_gate = GateAddNorm(d, dropout)
        self.enrich = GRN(d, d, d, d, dropout)
        self.attn = InterpretableMHA(d, heads, dropout)
        self.att_gate = GateAddNorm(d, dropout)
        self.ff = GRN(d, d, d, None, dropout)
        self.out_gate = GateAddNorm(d, dropout)
        self.head = nn.Linear(d, 3)
        pos = torch.arange(L + H)
        self.register_buffer("mask", pos[None, :] > (L + torch.arange(H))[:, None], persistent=False)

    def forward(self, past, fut, stat):
        s, _ = self.static_vsn(stat[:, None, :])
        s = s[:, 0]
        c_sel, c_enr = self.cs_sel(s), self.cs_enr(s)
        h0, c0 = self.cs_h(s)[None].contiguous(), self.cs_c(s)[None].contiguous()
        xp, _ = self.past_vsn(past, c_sel)
        xf, _ = self.fut_vsn(fut, c_sel)
        hp, state = self.enc(xp, (h0, c0))
        hf, _ = self.dec(xf, state)
        x_in = torch.cat([xp, xf], 1)
        phi = self.lstm_gate(torch.cat([hp, hf], 1), x_in)
        enr = self.enrich(phi, c_enr[:, None, :])
        q = enr[:, self.L:]
        att, _ = self.attn(q, enr, enr, self.mask)
        z = self.ff(self.att_gate(att, q))
        z = self.out_gate(z, phi[:, self.L:])
        raw = self.head(z)
        med = past[:, -1:, 0] + raw[..., 1]
        lo = med - F.softplus(raw[..., 0])
        hi = med + F.softplus(raw[..., 2])
        return torch.stack([lo, med, hi], dim=-1), z
