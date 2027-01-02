"""Online test-time adaptation benchmark (cross-subject, calibration-free).

Protocol (identical for every method):
  * source model trained on the source subjects of the fold (EA per source subject)
  * target stream = session 1 (unscored warm-up) followed by the evaluation session,
    presented in fixed chronological order, batch size --bs
  * Euclidean alignment of the stream is ONLINE; nothing ever sees target labels
  * order of prediction and update (--order):
      batch  (default; the code path of the original benchmark runs, jobs 100-134 and 400-414)
             EA, T3A, LAME and RCTTA use the CURRENT batch before returning its predictions
             (batch-causal); Tent returns predictions before its gradient step
      strict prediction-before-update, as in BENCHMARK_PROTOCOL.md: every prediction uses only
             trials streamed before it (revision-2 jobs 500-519; tests/test_causality.py)
    NOTE (revision 2, 2026-12): in the code path used for the original benchmark (--order batch, the
    default, kept for reproducibility) EA, T3A, LAME and RCTTA use the CURRENT batch before returning its
    predictions (batch-causal, up to bs-1 later trials of the same batch).  --order strict implements the
    pre-registered prediction-before-update order exactly; see docs/DEVIATIONS.md.
  * only the evaluation session is scored

Methods
  source        no adaptation
  t3a           T3A prototype adjustment (backprop-free)
  lame          LAME output adaptation (backprop-free)
  tent          Tent: entropy minimisation on normalisation affine params (backprop)
  shot_im       SHOT-IM, offline on the whole unlabeled stream (backprop, upper-ish baseline)
  rctta         ours
  rctta+t3a     ours with T3A posteriors as the decoder evidence
  rctta_* ablations: lam0.5 / lam2 / nobp (no 8-30 Hz band) / norecenter / nogate (n0=0)
  rctta_offline ours, transductive over the whole stream
  geo_src       source-trained Riemannian MDM with online re-centring (geometry alone)
  ttime         revision 3: T-TIME (Li et al., IEEE TBME 2023), EEG-specific online test-time adaptation,
                single-model version; "ttime@1e-4" selects the second pre-specified learning rate
Revision 3 options: --no-ea 1 (alignment control: no Euclidean alignment in training or in the stream),
  --variant probe (frozen pretrained CBraMod, linear-probe head) / random (CBraMod randomly initialised, trained
  with the full fine-tuning recipe), --inner-val 1 (nested source-subject validation: the target stream is a
  held-out subset of the fold's SOURCE subjects, used only to select methods and learning rates).
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import time

import numpy as np
import torch
import torch.nn as nn

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from georoute import data as D, geometry as G, lora as L, train as T, rctta as R  # noqa: E402
from georoute.models import load_cbramod, FMClassifier, compact_model  # noqa: E402
sys.path.insert(0, os.path.dirname(__file__))
from run_georoute import folds  # noqa: E402

ALL = ("source,t3a,lame,tent,shot_im,rctta,rctta+t3a,rctta_lam0.5,rctta_lam2,rctta_nobp,"
       "rctta_norecenter,rctta_nogate,rctta_offline,geo_src")
# frozen benchmark set (pre-registered 2026-09-24): two pre-specified lrs for each gradient method
BENCH = "source,t3a,lame,tent,tent@1e-4,shot_im,shot_im@1e-5,rctta,rctta+t3a,rctta_offline,geo_src"


# ------------------------------------------------------------------ decoders
class Decoder:
    """Uniform interface: logits + penultimate features + last linear layer (W, b)."""

    def __init__(self, kind, model):
        self.kind, self.model = kind, model
        if kind == "eegnet":
            self._feat = None
            conv = model.final_layer.conv_classifier
            conv.register_forward_hook(lambda m, i, o: setattr(self, "_feat", i[0]))

    @torch.no_grad()
    def forward(self, X, bs=256):
        self.model.eval().to(T.DEV)
        L_, F_ = [], []
        for i in range(0, len(X), bs):
            xb = torch.from_numpy(np.ascontiguousarray(X[i:i + bs], dtype=np.float32)).to(T.DEV)
            if self.kind == "cbramod":
                f = self.model.embed(xb)
                z = self.model.fc(f)
            else:
                z = self.model(xb)
                f = self._feat.flatten(1)
            L_.append(z.float().cpu()); F_.append(f.float().cpu())
        return torch.cat(L_).numpy(), torch.cat(F_).numpy()

    def linear(self):
        if self.kind == "cbramod":
            return (self.model.fc.weight.detach().cpu().numpy(), self.model.fc.bias.detach().cpu().numpy())
        c = self.model.final_layer.conv_classifier
        return (c.weight.detach().flatten(1).cpu().numpy(), c.bias.detach().cpu().numpy())

    def norm_params(self):
        ps = []
        for m in self.model.modules():
            if isinstance(m, (nn.LayerNorm, nn.GroupNorm, nn.BatchNorm1d, nn.BatchNorm2d)) and m.weight is not None:
                ps += [m.weight, m.bias]
        return ps


def train_source(kind, Xs, ys, C, n_cls, Tn, a, ckpt, gs=None):
    groups = None
    if kind == "cbramod":
        bb, _ = load_cbramod(not a.synthetic and a.variant != "random")
        model = FMClassifier(bb, C, n_cls).to(T.DEV)
        if a.variant == "probe":
            # revision 3: linear probing, a standard foundation-model recipe: the pretrained encoder is frozen and
            # only the classification head is trained (same data, seeds, epochs and stopping rule as LoRA)
            for p in model.backbone.parameters():
                p.requires_grad = False
            ps = model.head_params()
            for p in ps:
                p.requires_grad = True
        elif a.variant in ("fullft", "random"):
            # revision: full fine-tuning under the SAME stream, seeds, epochs, stopping rule and source data
            # as LoRA (learning rates as in the offline full-FT baseline: backbone 1e-4, head 1e-3)
            # revision 3, variant "random": the same architecture and recipe from random initial weights
            ps = None
            groups = [{"params": list(model.backbone.parameters()), "lr": 1e-4},
                      {"params": model.head_params(), "lr": a.lr}]
            for p in model.parameters():
                p.requires_grad = True
        else:
            wr = L.inject_lora(model.backbone, rank=a.rank)
            for w in wr:
                w.to(T.DEV)
            for p in model.backbone.parameters():
                p.requires_grad = False
            ps = L.global_params(wr) + model.head_params()
            for p in ps:
                p.requires_grad = True
    else:
        model = compact_model(kind, C, n_cls, Tn).to(T.DEV)
        ps = list(model.parameters())
    model._nparams = (sum(p.numel() for p in model.parameters()),
                      sum(p.numel() for p in model.parameters() if p.requires_grad))
    if os.path.exists(ckpt):
        model.load_state_dict(torch.load(ckpt, map_location=T.DEV))
        return model
    h = T.fit(model, ps, Xs, ys, epochs=a.epochs, lr=a.lr, bs=64, seed=a.seed,
              patience=8 if kind == "cbramod" else 15, param_groups=groups,
              groups=gs if a.val_by_subject else None)
    model._hist = h["hist"]   # per-epoch (train loss, val loss); logged with --save-preds
    model._fitinfo = {k: h[k] for k in ("epochs_run", "best_val_loss", "n_train", "n_val")}
    os.makedirs(os.path.dirname(ckpt), exist_ok=True)
    torch.save(model.state_dict(), ckpt)
    return model


# ------------------------------------------------------------------ methods
ORDER = "batch"   # set from --order in main(); "batch" = original code path, "strict" = revision 2
NO_EA = False     # revision 3 alignment control (--no-ea 1)


def stream_batches(Xstream, bs, order=None):
    """order "batch" (original): EA reference = past + current trials.
    order "strict" (revision 2): EA reference = past trials only; the current batch is aligned with the
    reference available BEFORE it arrived and is added afterwards (the very first batch of the stream,
    which has no past, is aligned with itself; it lies in the unscored warm-up whenever warm-up > 0)."""
    order = order or ORDER
    ea = R.OnlineEA() if order == "batch" else R.CausalEA()
    for i in range(0, len(Xstream), bs):
        yield i, (np.ascontiguousarray(Xstream[i:i + bs], dtype=np.float32) if NO_EA else ea(Xstream[i:i + bs]))


def run_backpropfree(dec, Xstream, bs, n_cls, which):
    """All backprop-free methods in one pass over the stream (shared EA + forward)."""
    if ORDER == "strict":
        return run_backpropfree_strict(dec, Xstream, bs, n_cls, which)
    W, b = dec.linear()
    out = {m: [] for m in which}
    t3a_gen, t3a_q = None, []
    feats_all = []
    rc = {
        "rctta": R.RCTTA(n_cls), "rctta+t3a": R.RCTTA(n_cls),
        "rctta_lam0.5": R.RCTTA(n_cls, lam=0.5), "rctta_lam2": R.RCTTA(n_cls, lam=2.0),
        "rctta_nobp": R.RCTTA(n_cls, band=None), "rctta_norecenter": R.RCTTA(n_cls, recenter=False),
        "rctta_nogate": R.RCTTA(n_cls, n0=0), "rctta_offline": R.RCTTA(n_cls),
    }
    rc = {k: v for k, v in rc.items() if k in which}

    def t3a_feed():
        while True:
            yield feats_all[-1]
    t3a_gen = R.t3a_stream(t3a_feed(), W, b)
    for i, Xa in stream_batches(Xstream, bs):
        z, f = dec.forward(Xa)
        p = R.softmax(z)
        feats_all.append(f)
        pt = next(t3a_gen) if ("t3a" in which or "rctta+t3a" in which) else None
        if "source" in out: out["source"].append(p)
        if "t3a" in out: out["t3a"].append(pt)
        if "lame" in out: out["lame"].append(R.lame(p, f))
        for k, obj in rc.items():
            q = obj.step(Xa, pt if k == "rctta+t3a" else p)
            if k != "rctta_offline":
                out[k].append(q)
    res = {k: np.concatenate(v) for k, v in out.items() if v}
    if "rctta_offline" in rc:  # transductive: one EM pass over everything seen, final posteriors
        obj = rc["rctta_offline"]
        n = len(obj.C); lam_eff = obj.lam * n / (n + obj.n0)
        Tg = obj._tangent(); logpf = np.log(obj.P + 1e-8); q = obj.P.copy()
        for _ in range(obj.em_iters):
            w = q * q.max(1, keepdims=True)
            mu = (w.T @ Tg) / (w.sum(0)[:, None] + 1e-8)
            d2 = ((Tg[:, None, :] - mu[None]) ** 2).sum(-1)
            q = R.softmax(logpf + lam_eff * np.log(R.softmax(-d2 / (np.median(d2) + 1e-8)) + 1e-8))
        res["rctta_offline"] = q
    return res


def run_backpropfree_strict(dec, Xstream, bs, n_cls, which):
    """Revision 2: strict prediction-before-update for every backprop-free method.
    Each trial's returned posterior depends only on (i) trials that arrived in EARLIER batches and
    (ii) the trial itself.  No method sees another trial of the current batch before predicting it.
      source/t3a/rctta*: state (EA reference, T3A supports, RCTTA covariances + prototypes) is frozen
                         while the batch is predicted and updated afterwards;
      lame:              causal LAME, affinity graph over the previous `bs-1` trials plus the trial itself,
                         the trial's own row is returned (a sliding window of the past, never the future).
    rctta_offline is transductive by definition and is computed as in the original code."""
    W, b = dec.linear()
    out = {m: [] for m in which if m != "rctta_offline"}
    t3a = R.T3AStrict(W, b) if ("t3a" in which or "rctta+t3a" in which) else None
    rc = {
        "rctta": R.RCTTAStrict(n_cls), "rctta+t3a": R.RCTTAStrict(n_cls),
        "rctta_lam0.5": R.RCTTAStrict(n_cls, lam=0.5), "rctta_lam2": R.RCTTAStrict(n_cls, lam=2.0),
        "rctta_nobp": R.RCTTAStrict(n_cls, band=None), "rctta_norecenter": R.RCTTAStrict(n_cls, recenter=False),
        "rctta_nogate": R.RCTTAStrict(n_cls, n0=0),
    }
    rc = {k: v for k, v in rc.items() if k in which}
    past_f, past_p = np.zeros((0, 0)), None
    for i, Xa in stream_batches(Xstream, bs, "strict"):
        z, f = dec.forward(Xa)
        p = R.softmax(z)
        pt = t3a.predict(f) if t3a is not None else None
        if "source" in out: out["source"].append(p)
        if "t3a" in out: out["t3a"].append(pt)
        if "lame" in out:
            out["lame"].append(R.lame_causal(p, f, past_p, past_f, window=bs))
        for k, obj in rc.items():
            out[k].append(obj.predict(Xa, pt if k == "rctta+t3a" else p))
        # ---- update AFTER the whole batch has been predicted
        if t3a is not None: t3a.update(f)
        for k, obj in rc.items():
            obj.update(Xa, pt if k == "rctta+t3a" else p)
        past_f = f if past_p is None else np.vstack([past_f, f])[-bs:]
        past_p = p if past_p is None else np.vstack([past_p, p])[-bs:]
    res = {k: np.concatenate(v) for k, v in out.items() if v}
    if "rctta_offline" in which:
        res["rctta_offline"] = run_backpropfree_batch_offline(dec, Xstream, bs, n_cls)
    return res


def run_backpropfree_batch_offline(dec, Xstream, bs, n_cls):
    global ORDER
    o, ORDER = ORDER, "batch"
    try:
        return run_backpropfree(dec, Xstream, bs, n_cls, ["rctta_offline"])["rctta_offline"]
    finally:
        ORDER = o


def run_tent(dec, Xstream, bs, lr=1e-3):
    dec2 = Decoder(dec.kind, copy.deepcopy(dec.model))
    model = dec2.model.to(T.DEV)
    for p in model.parameters():
        p.requires_grad = False
    ps = dec2.norm_params()
    for p in ps:
        p.requires_grad = True
    opt = torch.optim.SGD(ps, lr=lr, momentum=0.9)
    outs = []
    for i, Xa in stream_batches(Xstream, bs):
        model.train()  # BN uses batch stats (Tent); dropout off below
        for m in model.modules():
            if isinstance(m, nn.Dropout):
                m.eval()
        xb = torch.from_numpy(np.ascontiguousarray(Xa)).to(T.DEV)
        if ORDER == "strict":   # revision 2: prediction must not use current-batch BN statistics
            model.eval()
            with torch.no_grad():
                zp = model.fc(model.embed(xb)) if dec.kind == "cbramod" else model(xb)
            outs.append(torch.softmax(zp, 1).cpu().numpy())
            model.train()
            for m in model.modules():
                if isinstance(m, nn.Dropout):
                    m.eval()
        z = model.fc(model.embed(xb)) if dec.kind == "cbramod" else model(xb)
        p = torch.softmax(z, 1)
        if ORDER != "strict":
            outs.append(p.detach().cpu().numpy())
        loss = -(p * torch.log(p + 1e-8)).sum(1).mean()
        opt.zero_grad(); loss.backward(); opt.step()
    return np.concatenate(outs)


def run_shot_im(dec, Xstream, bs, epochs=10, lr=1e-4):
    """Offline SHOT-IM: maximise information (low entropy, high diversity); last layer frozen."""
    dec2 = Decoder(dec.kind, copy.deepcopy(dec.model))
    model = dec2.model.to(T.DEV)
    # align the whole stream once with the online EA (last reference = full stream)
    Xa = np.concatenate([x for _, x in stream_batches(Xstream, bs)])
    last = model.fc if dec.kind == "cbramod" else model.final_layer.conv_classifier
    for p in model.parameters():
        p.requires_grad = True
    for p in last.parameters():
        p.requires_grad = False
    ps = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.Adam(ps, lr=lr)
    Xt = torch.from_numpy(np.ascontiguousarray(Xa))
    rng = np.random.default_rng(0)
    for _ in range(epochs):
        model.train()
        for idx in np.array_split(rng.permutation(len(Xt)), max(1, len(Xt) // 32)):
            xb = Xt[idx].to(T.DEV)
            z = model.fc(model.embed(xb)) if dec.kind == "cbramod" else model(xb)
            p = torch.softmax(z, 1)
            ent = -(p * torch.log(p + 1e-8)).sum(1).mean()
            pm = p.mean(0)
            div = (pm * torch.log(pm + 1e-8)).sum()
            loss = ent + div
            opt.zero_grad(); loss.backward(); opt.step()
    z, _ = dec2.forward(Xa)
    return R.softmax(z)


def run_shot_past(dec, Xstream, bs, n_past, epochs=10, lr=1e-4):
    """Revision: SHOT-IM adapted on the unlabeled WARM-UP trials only (online-aligned), then frozen and
    applied to the scored session. Uses no scored-session trial for adaptation (causal w.r.t. scoring)."""
    dec2 = Decoder(dec.kind, copy.deepcopy(dec.model))
    model = dec2.model.to(T.DEV)
    Xa = np.concatenate([x for _, x in stream_batches(Xstream, bs)])
    last = model.fc if dec.kind == "cbramod" else model.final_layer.conv_classifier
    for p in model.parameters():
        p.requires_grad = True
    for p in last.parameters():
        p.requires_grad = False
    opt = torch.optim.Adam([p for p in model.parameters() if p.requires_grad], lr=lr)
    Xt = torch.from_numpy(np.ascontiguousarray(Xa[:n_past]))
    rng = np.random.default_rng(0)
    for _ in range(epochs):
        model.train()
        for idx in np.array_split(rng.permutation(len(Xt)), max(1, len(Xt) // 32)):
            xb = Xt[idx].to(T.DEV)
            z = model.fc(model.embed(xb)) if dec.kind == "cbramod" else model(xb)
            p = torch.softmax(z, 1)
            pm = p.mean(0)
            loss = -(p * torch.log(p + 1e-8)).sum(1).mean() + (pm * torch.log(pm + 1e-8)).sum()
            opt.zero_grad(); loss.backward(); opt.step()
    z, _ = dec2.forward(Xa)
    return R.softmax(z)


def run_ttime(dec, Xstream, bs, lr=1e-3, win=8, steps=1, temp=2.0, eps=1e-5):
    """Revision 3: T-TIME (Li, Wang, Wu et al., IEEE Trans. Biomed. Eng. 2023), EEG-specific online test-time
    adaptation, single-model version (the ensemble over per-source-subject models is not used), with the defaults
    of the authors' code (github.com/sylyoung/DeepTransferEEG, tl/ttime.py, MIT): Adam on all model parameters,
    sliding window of the last `win`=8 trials, `steps`=1 update per incoming trial, temperature 2, loss = mean
    conditional entropy + marginal-distribution regulariser (balanced classes), BN/dropout in train mode during
    the update and eval mode for prediction, incremental Euclidean alignment.
    Protocol order: a batch of `bs` trials is predicted with the state left by earlier batches (and, under
    --order strict, aligned with the reference of earlier trials only); only then is the model updated once per
    trial of the batch, in arrival order, on the window ending at that trial, re-aligned with the reference that
    now includes the batch (the reference code re-aligns its window with the current reference). With bs=1 this
    is the sample-wise schedule of the original method."""
    dec2 = Decoder(dec.kind, copy.deepcopy(dec.model))
    model = dec2.model.to(T.DEV)
    ps = list(model.parameters())
    for p in ps:
        p.requires_grad = True
    opt = torch.optim.Adam(ps, lr=lr)
    ea = R.OnlineEA() if ORDER == "batch" else R.CausalEA()
    fwd = (lambda xb: model.fc(model.embed(xb))) if dec.kind == "cbramod" else model
    outs = []
    for i in range(0, len(Xstream), bs):
        xb_raw = Xstream[i:i + bs]
        Xa = np.ascontiguousarray(xb_raw, dtype=np.float32) if NO_EA else ea(xb_raw)
        model.eval()
        with torch.no_grad():
            outs.append(torch.softmax(fwd(torch.from_numpy(Xa).to(T.DEV)), 1).float().cpu().numpy())
        if NO_EA:
            W = None
        else:
            w_, V = np.linalg.eigh(ea.S / ea.n)
            W = ((V / np.sqrt(np.maximum(w_, 1e-10))) @ V.T).astype(np.float32)
        model.train()
        for j in range(i, min(i + bs, len(Xstream))):
            if j + 1 < win:
                continue
            xw = Xstream[j - win + 1:j + 1]
            xw = np.ascontiguousarray(xw if W is None else np.einsum("ij,njt->nit", W, xw), dtype=np.float32)
            xw = torch.from_numpy(xw).to(T.DEV)
            for _ in range(steps):
                p = torch.softmax(fwd(xw) / temp, 1)
                pm = p.mean(0)
                loss = -(p * torch.log(p + eps)).sum(1).mean() + (pm * torch.log(pm + eps)).sum()
                opt.zero_grad(); loss.backward(); opt.step()
    model.eval()
    return np.concatenate(outs)


def _sync():
    if torch.cuda.is_available():
        torch.cuda.synchronize()


def _recenter(C, ref):
    from scipy.linalg import fractional_matrix_power as fmp
    M = np.real(fmp(ref, -0.5))
    return np.einsum("ij,njk,kl->nil", M, C, M)


def fit_geo_src(data, sources):
    """Source-trained MDM on per-subject re-centred 8-30 Hz covariances (fit once per fold)."""
    from pyriemann.classification import MDM
    from pyriemann.utils.mean import mean_riemann
    Cs, ys = [], []
    for s in sources:
        C = R.covs(R.bandpass(data[s]["X"]))
        Cs.append(_recenter(C, mean_riemann(C))); ys.append(data[s]["y"])
    return MDM().fit(np.concatenate(Cs), np.concatenate(ys))


def run_geo_src(clf, Xstream, bs):
    """geo_src on the target stream, re-centred online. Deterministic: independent of seed/backbone."""
    from pyriemann.utils.mean import mean_riemann
    rc = _recenter
    outs, seen = [], None
    for i in range(0, len(Xstream), bs):
        Cb = R.covs(R.bandpass(Xstream[i:i + bs]))
        if ORDER == "strict" and seen is not None:
            outs.append(clf.predict_proba(rc(Cb, mean_riemann(seen))))
            seen = np.concatenate([seen, Cb])
            continue
        seen = Cb if seen is None else np.concatenate([seen, Cb])
        outs.append(clf.predict_proba(rc(Cb, mean_riemann(seen))))
    return np.concatenate(outs)


def time_methods(dec, Xstream, a, n_cls, which, n_past, data, sources):
    """Revision: wall-clock cost of each method ALONE on this target stream.
    CUDA-synchronised before/after, repeated `timing_repeats` times, peak GPU memory per method.
    Online methods also report the mean latency per incoming batch (total / number of batches),
    which includes the online Euclidean alignment of that batch."""
    import platform
    nb = int(np.ceil(len(Xstream) / a.bs))
    out = {"n_batches": nb, "bs": a.bs, "n_trials": int(len(Xstream)), "repeats": a.timing_repeats,
           "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu",
           "cpu": platform.processor() or platform.machine(), "torch_threads": torch.get_num_threads(),
           "methods": {}}
    try:
        out["cpu"] = [l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")][0]
    except Exception:
        pass
    geo = None
    for m in which:
        base, _, lr_s = m.partition("@")
        if base == "shot_past" and n_past == 0:
            continue
        if base == "geo_src" and geo is None:
            _sync(); t0 = time.time(); geo = fit_geo_src(data, sources); _sync()
            out["geo_src_fit_s"] = time.time() - t0
        ts, mem = [], 0.0
        for _ in range(a.timing_repeats):
            if torch.cuda.is_available():
                torch.cuda.reset_peak_memory_stats()
            _sync(); t0 = time.time()
            if base == "tent":
                run_tent(dec, Xstream, a.bs, lr=float(lr_s or 1e-3))
            elif base == "shot_im":
                run_shot_im(dec, Xstream, a.bs, lr=float(lr_s or 1e-4))
            elif base == "shot_past":
                run_shot_past(dec, Xstream, a.bs, n_past, lr=float(lr_s or 1e-4))
            elif base == "geo_src":
                run_geo_src(geo, Xstream, a.bs)
            elif base == "ttime":
                run_ttime(dec, Xstream, a.bs, lr=float(lr_s or 1e-3))
            else:
                run_backpropfree(dec, Xstream, a.bs, n_cls, [m])
            _sync(); ts.append(time.time() - t0)
            if torch.cuda.is_available():
                mem = max(mem, torch.cuda.max_memory_allocated() / 2 ** 20)
        online = base not in ("shot_im", "shot_past", "rctta_offline")
        out["methods"][m] = {"total_s": ts, "peak_gpu_mem_mb": mem,
                             "per_batch_ms": [1000 * t / nb for t in ts] if online else None}
    out.update(time_preproc(Xstream, a))
    return out


def time_preproc(Xstream, a, reps=50):
    """Revision 3: per-trial cost of the steps outside the decoder. (i) causal preprocessing of one raw 4-s
    trial at the dataset's recording rate (4th-order Butterworth 0.5-45 Hz band-pass, sosfilt, then polyphase
    resampling to 200 Hz; the benchmark itself filters the continuous run offline with MOABB's zero-phase IIR),
    (ii) the online Euclidean-alignment step for one incoming batch of `bs` trials (covariances, reference update,
    inverse square root, projection), including the initialisation on the first batch."""
    from scipy.signal import butter, sosfilt, resample_poly
    fs = {"bnci2014_001": 250, "lee2019_mi": 1000}.get(a.dataset, 250)
    C = Xstream.shape[1]
    raw = np.random.default_rng(0).normal(size=(C, 4 * fs)).astype(np.float64)
    sos = butter(4, [0.5, 45], btype="bandpass", fs=fs, output="sos")
    tp = []
    for _ in range(reps):
        t0 = time.perf_counter(); resample_poly(sosfilt(sos, raw, axis=-1), 200, fs, axis=-1); tp.append(time.perf_counter() - t0)
    te, tfirst = [], None
    for _ in range(3):
        ea = R.CausalEA() if a.order == "strict" else R.OnlineEA()
        for k, i in enumerate(range(0, len(Xstream), a.bs)):
            t0 = time.perf_counter(); ea(Xstream[i:i + a.bs]); dt = time.perf_counter() - t0
            if k == 0:
                tfirst = dt if tfirst is None else min(tfirst, dt)
            else:
                te.append(dt)
    return {"preproc_per_trial_ms": 1000 * float(np.median(tp)), "preproc_fs_raw": fs,
            "ea_first_batch_ms": 1000 * tfirst, "ea_per_batch_ms": 1000 * float(np.median(te)) if te else None}


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="bnci2014_001")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--cv", default="loso")
    ap.add_argument("--fold-ids", default="all")
    ap.add_argument("--backbone", default="cbramod", choices=["cbramod", "eegnet"])
    ap.add_argument("--methods", default=ALL)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=0, help="0 = backbone default (30 FM / 100 EEGNet)")
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--rank", type=int, default=8)
    ap.add_argument("--synthetic", type=int, default=0)
    ap.add_argument("--save-preds", type=int, default=0,
                    help="1 = also store per-trial predictions of the whole stream and the source training history")
    ap.add_argument("--variant", default="lora", choices=["lora", "fullft", "probe", "random"],
                    help="CBraMod adaptation recipe for the source model (revision: matched full fine-tuning)")
    ap.add_argument("--val-by-subject", type=int, default=0,
                    help="1 = early stopping on whole held-out SOURCE subjects instead of a random trial split")
    ap.add_argument("--warmup", type=int, default=-1,
                    help="-1 = whole first session as warm-up (original); N >= 0 = only the last N trials of it")
    ap.add_argument("--order", default="batch", choices=["batch", "strict"],
                    help="batch = original code path (current batch used before prediction by EA/T3A/LAME/RCTTA); "
                         "strict = revision 2, every prediction uses only earlier batches plus the trial itself")
    ap.add_argument("--tag", default="", help="suffix for output files (condition label)")
    ap.add_argument("--no-ea", type=int, default=0,
                    help="revision 3 alignment control: 1 = no Euclidean alignment (training and target stream)")
    ap.add_argument("--inner-val", type=int, default=0,
                    help="revision 3 nested selection: 1 = stream held-out SOURCE subjects of each fold (20%%, at "
                         "least 2) through a model trained on the remaining source subjects; no target subject used")
    ap.add_argument("--timing", type=int, default=0,
                    help="1 = time every method separately (CUDA-synchronised), peak GPU memory, repeats")
    ap.add_argument("--timing-repeats", type=int, default=3)
    ap.add_argument("--max-targets", type=int, default=0, help="0 = all targets of the selected folds")
    ap.add_argument("--permute-scored-labels", type=int, default=0,
                    help="1 = permute the target's scored-session labels (audit: predictions must be identical)")
    ap.add_argument("--ckpt-dir", default=os.environ.get("GEOROUTE_CKPT", "/workspace/ckpt"))
    ap.add_argument("--out", default=os.environ.get("RESULTS_DIR", "results/local"))
    a = ap.parse_args()
    global ORDER, NO_EA
    ORDER = a.order
    NO_EA = bool(a.no_ea)
    if a.methods == "bench":
        a.methods = BENCH
    a.epochs = a.epochs or (30 if a.backbone == "cbramod" else 100)
    os.makedirs(a.out, exist_ok=True)
    which = a.methods.split(",")

    data, classes = D.synthetic() if a.synthetic else D.load(a.dataset)
    subjects = sorted(data)
    n_cls = len(classes)
    C, Tn = data[subjects[0]]["X"].shape[1:]
    fl = folds(subjects, a.cv, a.seed)
    fold_ids = range(len(fl)) if a.fold_ids == "all" else [int(i) for i in a.fold_ids.split(",")]
    ea_W = {s: (np.eye(C, dtype=np.float32) if a.no_ea else G.ea_matrix(data[s]["X"])) for s in subjects}

    for fi in fold_ids:
        targets = fl[fi]
        sources = [s for s in subjects if s not in targets]
        if a.inner_val:   # revision 3: pseudo-targets drawn from this fold's source subjects only
            k_in = max(2, int(round(0.2 * len(sources))))
            inner = sorted(int(s) for s in np.random.default_rng(a.seed * 1000 + fi + 777).choice(sources, k_in, replace=False))
            targets = inner
            sources = [s for s in sources if int(s) not in inner]
        T.seed_all(a.seed * 1000 + fi)
        Xs = np.concatenate([G.apply_ea(data[s]["X"], ea_W[s]) for s in sources])
        ys = np.concatenate([data[s]["y"] for s in sources])
        gs = np.concatenate([np.full(len(data[s]["y"]), s) for s in sources])
        if a.max_targets:
            targets = targets[:a.max_targets]
        fsuf = f"_f{fi}" if a.inner_val else ""
        fns = {t: os.path.join(a.out, f"{a.dataset}_seed{a.seed}_sub{int(t):03d}{fsuf}_tta_{a.backbone}{a.tag}.json")
               for t in targets}
        if all(os.path.exists(f) for f in fns.values()):   # resume: fold already done
            continue
        geo_clf = None
        tag = "synthetic" if a.synthetic else a.dataset
        vtag = ({"fullft": "_fullft", "probe": "_probe", "random": "_random"}.get(a.variant, "")
                if a.backbone == "cbramod" else "") + ("_valsubj" if a.val_by_subject else "") + \
               ("_noea" if a.no_ea else "") + ("_inner" if a.inner_val else "")
        ckpt = os.path.join(a.ckpt_dir, f"{tag}_{a.backbone}{vtag}_s{a.seed}_{a.cv.replace(':', '')}_f{fi}.pt")
        t0 = time.time()
        model = train_source(a.backbone, Xs, ys, C, n_cls, Tn, a, ckpt, gs=gs)
        dec = Decoder(a.backbone, model)
        t_train = time.time() - t0
        for t in targets:
            if os.path.exists(fns[t]):
                continue
            d = data[t]
            r_idx, e_idx = D.split_target(d)
            if a.warmup >= 0:                            # revision: shorter warm-up (most recent N trials)
                r_idx = r_idx[max(0, len(r_idx) - a.warmup):] if a.warmup > 0 else r_idx[:0]
            order = np.concatenate([r_idx, e_idx])      # warm-up session, then scored session
            Xstream, ystream = d["X"][order], d["y"][order]
            if a.permute_scored_labels:   # label-isolation check: predictions must not change
                ystream = ystream.copy()
                sc = np.arange(len(r_idx), len(order))
                ystream[sc] = np.random.default_rng(12345).permutation(ystream[sc])
            scored = np.arange(len(r_idx), len(order))
            res = {"dataset": a.dataset, "seed": a.seed, "fold": fi, "target": int(t),
                   "backbone": a.backbone, "bs": a.bs, "n_warmup": int(len(r_idx)),
                   "n_scored": int(len(e_idx)), "train_time_s": t_train, "methods": {},
                   "config": {"tag": f"_{a.backbone}{a.tag}", "order": a.order, "variant": a.variant if a.backbone == "cbramod" else "-",
                              "val_by_subject": a.val_by_subject, "warmup": a.warmup, "bs": a.bs,
                              "no_ea": a.no_ea, "inner_val": a.inner_val,
                              "sources": [int(s) for s in sources], "ckpt": os.path.basename(ckpt),
                              "n_params_total": model._nparams[0], "n_params_trainable": model._nparams[1],
                              "fit": getattr(model, "_fitinfo", None),
                              "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"},
                   "time_s": {}}
            probs = {}
            t1 = time.time()
            bpf = [m for m in which if m in ("source", "t3a", "lame") or m.startswith("rctta")]
            if bpf:
                probs.update(run_backpropfree(dec, Xstream, a.bs, n_cls, bpf))
                res["time_s"]["backprop_free_all"] = time.time() - t1
            # gradient-based baselines; "name@lr" selects a pre-specified learning rate
            for m in which:
                base, _, lr_s = m.partition("@")
                if base == "shot_past":
                    if len(r_idx) == 0:
                        continue
                    t1 = time.time(); probs[m] = run_shot_past(dec, Xstream, a.bs, len(r_idx), lr=float(lr_s or 1e-4))
                    res["time_s"][m] = time.time() - t1
                elif base == "tent":
                    t1 = time.time(); probs[m] = run_tent(dec, Xstream, a.bs, lr=float(lr_s or 1e-3))
                    res["time_s"][m] = time.time() - t1
                elif base == "shot_im":
                    t1 = time.time(); probs[m] = run_shot_im(dec, Xstream, a.bs, lr=float(lr_s or 1e-4))
                    res["time_s"][m] = time.time() - t1
                elif base == "ttime":
                    t1 = time.time(); probs[m] = run_ttime(dec, Xstream, a.bs, lr=float(lr_s or 1e-3))
                    res["time_s"][m] = time.time() - t1
            if "geo_src" in which and a.seed == 0:   # seed-independent: computed once (seed 0)
                t1 = time.time()
                if geo_clf is None:
                    geo_clf = fit_geo_src(data, sources)
                probs["geo_src"] = run_geo_src(geo_clf, Xstream, a.bs)
                res["time_s"]["geo_src"] = time.time() - t1
            for m, P in probs.items():
                res["methods"][m] = T.metrics(ystream[scored], P[scored].argmax(1))
            if a.timing:
                res["timing"] = time_methods(dec, Xstream, a, n_cls, which, len(r_idx), data, sources)
            if a.save_preds:   # for online-accuracy and convergence curves
                res["train_hist"] = getattr(model, "_hist", None)
                res["y_stream"] = ystream.tolist()
                # order metadata: original within-subject trial index, session label, batch index, scored flag
                res["stream_meta"] = {"trial_index": order.tolist(), "session": [str(x) for x in d["session"][order]],
                                      "batch": (np.arange(len(order)) // a.bs).tolist(),
                                      "scored": [bool(i >= len(r_idx)) for i in range(len(order))]}
                res["preds"] = {m: P.argmax(1).tolist() for m, P in probs.items()}
            fn = fns[t]
            json.dump(res, open(fn, "w"), indent=1)
            mm = res["methods"]
            print(f"[fold {fi}] target {t} ({a.backbone}): " + " ".join(
                f"{k}={mm[k]['acc']:.3f}" for k in ("source", "t3a", "lame", "tent", "rctta", "rctta+t3a") if k in mm),
                flush=True)
        del model, dec
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
