"""Online, backprop-free test-time adaptation for EEG decoders.

RCTTA (Riemannian Co-Training Test-Time Adaptation)
---------------------------------------------------
A source-trained decoder (e.g. an EEG foundation model) gives class probabilities
p_fm for each incoming trial.  In parallel, RCTTA builds a *target-specific*
Riemannian classifier from the unlabeled stream itself:

  1. trial covariances (8-30 Hz, OAS) are re-centred at the running Riemannian
     mean of the target stream and mapped to its tangent space;
  2. class prototypes in that tangent space are estimated by soft EM, using the
     fused posteriors of all trials seen so far as responsibilities;
  3. geometry posteriors p_geo = softmax(-||t - mu_c||^2 / tau) are fused with
     the decoder:  q  ∝  p_fm * p_geo^lambda_eff,
     lambda_eff = lambda * n / (n + n0)  (geometry is trusted as evidence accrues).

Only past + current trials are used (predict-then-update); no gradients, no
source data, no labels.  Everything here is numpy / pyriemann.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, sosfiltfilt
from pyriemann.estimation import Covariances
from pyriemann.utils.mean import mean_riemann
from pyriemann.utils.tangentspace import tangent_space

SFREQ = 200


def softmax(z, axis=1):
    z = z - z.max(axis, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis, keepdims=True)


def bandpass(X, lo=8.0, hi=30.0, fs=SFREQ, order=4):
    sos = butter(order, [lo, hi], btype="band", fs=fs, output="sos")
    return sosfiltfilt(sos, X, axis=-1).astype(np.float64)


def covs(X):
    return Covariances(estimator="oas").fit_transform(np.asarray(X, dtype=np.float64))


# ---------------------------------------------------------------- incremental EA
class OnlineEA:
    """Euclidean alignment with a running arithmetic-mean reference (T-TIME style)."""

    def __init__(self):
        self.S, self.n = None, 0

    def __call__(self, Xb):
        C = covs(Xb)
        self.S = C.sum(0) if self.S is None else self.S + C.sum(0)
        self.n += len(C)
        R = self.S / self.n
        w, V = np.linalg.eigh(R)
        W = (V / np.sqrt(np.maximum(w, 1e-10))) @ V.T
        return np.einsum("ij,njt->nit", W, Xb).astype(np.float32)


class CausalEA(OnlineEA):
    """Revision 2: strict causal EA. The batch is aligned with the reference of PAST trials only,
    then added to the reference.  The first batch of a stream (no past) is aligned with itself."""

    def __call__(self, Xb):
        C = covs(Xb)
        R_ = (C.mean(0) if self.S is None else self.S / self.n)
        w, V = np.linalg.eigh(R_)
        W = (V / np.sqrt(np.maximum(w, 1e-10))) @ V.T
        self.S = C.sum(0) if self.S is None else self.S + C.sum(0)
        self.n += len(C)
        return np.einsum("ij,njt->nit", W, Xb).astype(np.float32)


# ---------------------------------------------------------------- baselines
def t3a_stream(feats_batches, W, b, filter_k=20, temp=0.1):
    """Online T3A (Iwasawa & Matsuo, 2021). Yields class probabilities per batch."""
    n_cls = W.shape[0]
    norm = lambda a: a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-8)
    sup_z, sup_y, sup_ent = norm(W.copy()), np.arange(n_cls), np.zeros(n_cls)
    for z in feats_batches:
        p = softmax(z @ W.T + b)
        ent = -(p * np.log(p + 1e-8)).sum(1)
        sup_z = np.vstack([sup_z, norm(z)])
        sup_y = np.concatenate([sup_y, p.argmax(1)])
        sup_ent = np.concatenate([sup_ent, ent])
        keep = []
        for c in range(n_cls):
            ic = np.where(sup_y == c)[0]
            keep.extend(ic[np.argsort(sup_ent[ic])[:filter_k]])
        keep = np.array(sorted(keep))
        sup_z, sup_y, sup_ent = sup_z[keep], sup_y[keep], sup_ent[keep]
        protos = np.stack([sup_z[sup_y == c].mean(0) for c in range(n_cls)])
        yield softmax((norm(z) @ norm(protos).T) / temp)


def lame(p, feats, k=5, n_iter=10):
    """LAME (Boudiaf et al., CVPR 2022): Laplacian-adjusted max-likelihood on a batch."""
    n = len(p)
    if n < 2:
        return p
    f = feats / (np.linalg.norm(feats, axis=1, keepdims=True) + 1e-8)
    S = f @ f.T
    np.fill_diagonal(S, -np.inf)
    kk = min(k, n - 1)
    W = np.zeros_like(S)
    idx = np.argsort(-S, axis=1)[:, :kk]
    rows = np.repeat(np.arange(n), kk)
    W[rows, idx.ravel()] = 1.0
    W = np.maximum(W, W.T)
    logp = np.log(p + 1e-8)
    z = p.copy()
    for _ in range(n_iter):
        z = softmax(logp + W @ z)
    return z


class T3AStrict:
    """Revision 2: T3A with prediction strictly before the support update (same hyper-parameters)."""

    def __init__(self, W, b, filter_k=20, temp=0.1):
        self.W, self.b, self.k, self.temp = W, b, filter_k, temp
        self.n_cls = W.shape[0]
        self.sup_z, self.sup_y, self.sup_ent = self._n(W.copy()), np.arange(self.n_cls), np.zeros(self.n_cls)

    @staticmethod
    def _n(a):
        return a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-8)

    def predict(self, z):
        protos = np.stack([self.sup_z[self.sup_y == c].mean(0) for c in range(self.n_cls)])
        return softmax((self._n(z) @ self._n(protos).T) / self.temp)

    def update(self, z):
        p = softmax(z @ self.W.T + self.b)
        ent = -(p * np.log(p + 1e-8)).sum(1)
        self.sup_z = np.vstack([self.sup_z, self._n(z)])
        self.sup_y = np.concatenate([self.sup_y, p.argmax(1)])
        self.sup_ent = np.concatenate([self.sup_ent, ent])
        keep = []
        for c in range(self.n_cls):
            ic = np.where(self.sup_y == c)[0]
            keep.extend(ic[np.argsort(self.sup_ent[ic])[:self.k]])
        keep = np.array(sorted(keep))
        self.sup_z, self.sup_y, self.sup_ent = self.sup_z[keep], self.sup_y[keep], self.sup_ent[keep]


def lame_causal(p, feats, past_p, past_f, window=32, k=5, n_iter=10):
    """Revision 2: causal LAME. For trial j of the batch the affinity graph is built on the previous
    (window-1) trials of the stream plus trial j itself; only trial j's adjusted posterior is kept."""
    out = np.empty_like(p)
    hist_p = np.zeros((0, p.shape[1])) if past_p is None else past_p
    hist_f = np.zeros((0, feats.shape[1])) if past_p is None else past_f
    for j in range(len(p)):
        Pw = np.vstack([hist_p, p[:j], p[j:j + 1]])[-window:]
        Fw = np.vstack([hist_f, feats[:j], feats[j:j + 1]])[-window:]
        # earlier trials of the SAME batch arrived before trial j, so they are past for trial j
        out[j] = lame(Pw, Fw, k=k, n_iter=n_iter)[-1]
    return out


# ---------------------------------------------------------------- RCTTA
class RCTTA:
    def __init__(self, n_classes, lam=1.0, n0=20, em_iters=5, band=(8.0, 30.0),
                 recenter=True, conf_weight=True):
        self.K, self.lam, self.n0, self.em_iters = n_classes, lam, n0, em_iters
        self.band, self.recenter, self.conf_weight = band, recenter, conf_weight
        self.C = None          # (n, ch, ch) covariances seen so far
        self.P = None          # (n, K) decoder posteriors seen so far

    def _tangent(self):
        ref = mean_riemann(self.C) if self.recenter else np.eye(self.C.shape[1])
        T = tangent_space(self.C, ref)
        return T / (np.linalg.norm(T, axis=1, keepdims=True).mean() + 1e-12)

    def step(self, Xb, p_fm):
        """Xb: raw (aligned) batch (b, ch, t); p_fm: (b, K). Returns fused posteriors (b, K)."""
        Xf = bandpass(Xb, *self.band) if self.band else np.asarray(Xb, np.float64)
        Cb = covs(Xf)
        self.C = Cb if self.C is None else np.concatenate([self.C, Cb])
        self.P = p_fm if self.P is None else np.concatenate([self.P, p_fm])
        n = len(self.C)
        lam_eff = self.lam * n / (n + self.n0)
        if n < 2 * self.K or lam_eff <= 0:
            return p_fm
        T = self._tangent()
        logpf = np.log(self.P + 1e-8)
        q = self.P.copy()
        for _ in range(self.em_iters):
            w = q * (q.max(1, keepdims=True) if self.conf_weight else 1.0)
            mu = (w.T @ T) / (w.sum(0)[:, None] + 1e-8)                  # (K, D)
            d2 = ((T[:, None, :] - mu[None]) ** 2).sum(-1)               # (n, K)
            tau = np.median(d2) + 1e-8
            logpg = np.log(softmax(-d2 / tau) + 1e-8)
            q = softmax(logpf + lam_eff * logpg)
        self.last_geo = softmax(-d2 / tau)[-len(Xb):]
        return q[-len(Xb):]


class RCTTAStrict(RCTTA):
    """Revision 2: RCTTA with prediction strictly before the update. The current batch is projected to the
    tangent space at the reference mean of PAST trials and classified with prototypes estimated from PAST
    trials only (their fused posteriors from the last update); the batch is added afterwards."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.mu, self.tau, self.ref, self.scale = None, None, None, None

    def _cov(self, Xb):
        Xf = bandpass(Xb, *self.band) if self.band else np.asarray(Xb, np.float64)
        return covs(Xf)

    def predict(self, Xb, p_fm):
        if self.mu is None:
            return p_fm
        n = len(self.C)
        lam_eff = self.lam * n / (n + self.n0)
        Tb = tangent_space(self._cov(Xb), self.ref) / self.scale
        d2 = ((Tb[:, None, :] - self.mu[None]) ** 2).sum(-1)
        return softmax(np.log(p_fm + 1e-8) + lam_eff * np.log(softmax(-d2 / self.tau) + 1e-8))

    def update(self, Xb, p_fm):
        Cb = self._cov(Xb)
        self.C = Cb if self.C is None else np.concatenate([self.C, Cb])
        self.P = p_fm if self.P is None else np.concatenate([self.P, p_fm])
        n = len(self.C)
        lam_eff = self.lam * n / (n + self.n0)
        if n < 2 * self.K or lam_eff <= 0:
            return
        self.ref = mean_riemann(self.C) if self.recenter else np.eye(self.C.shape[1])
        T_ = tangent_space(self.C, self.ref)
        self.scale = np.linalg.norm(T_, axis=1, keepdims=True).mean() + 1e-12
        T_ = T_ / self.scale
        logpf = np.log(self.P + 1e-8)
        q = self.P.copy()
        for _ in range(self.em_iters):
            w = q * (q.max(1, keepdims=True) if self.conf_weight else 1.0)
            mu = (w.T @ T_) / (w.sum(0)[:, None] + 1e-8)
            d2 = ((T_[:, None, :] - mu[None]) ** 2).sum(-1)
            tau = np.median(d2) + 1e-8
            q = softmax(logpf + lam_eff * np.log(softmax(-d2 / tau) + 1e-8))
        self.mu, self.tau = mu, tau
