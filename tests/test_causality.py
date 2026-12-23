"""Revision 2 audit: a prediction may depend only on earlier trials and the trial itself.

For a stream X and a cut point k, replace every trial AFTER k by fresh noise and re-run.
Under --order strict the posteriors of trials 0..k must be bit-identical; under --order batch
(the code path of the original benchmark) they change for EA-, T3A-, LAME- and RCTTA-based
methods whenever k is not the last trial of its batch.
Run:  python tests/test_causality.py
"""
import os, sys
import numpy as np
import torch
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import run_tta as RT  # noqa: E402
from georoute.models import compact_model  # noqa: E402

METHODS = ["source", "t3a", "lame", "rctta", "rctta+t3a"]


def main():
    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    C, Tn, K, bs = 22, 800, 4, 32
    X = rng.standard_normal((200, C, Tn)).astype(np.float32)
    dec = RT.Decoder("eegnet", compact_model("eegnet", C, K, Tn))
    report = {}
    for order in ("batch", "strict"):
        RT.ORDER = order
        base = RT.run_backpropfree(dec, X, bs, K, METHODS)
        worst = {m: 0.0 for m in METHODS}
        for k in (40, 77, 130, 150):      # cut points inside batches
            X2 = X.copy()
            X2[k + 1:] = rng.standard_normal(X2[k + 1:].shape).astype(np.float32)
            alt = RT.run_backpropfree(dec, X2, bs, K, METHODS)
            for m in METHODS:
                worst[m] = max(worst[m], float(np.abs(base[m][:k + 1] - alt[m][:k + 1]).max()))
            # tent: separate path
        report[order] = worst
    for order, w in report.items():
        print(order, {m: f"{v:.2e}" for m, v in w.items()})
    assert all(v == 0.0 for v in report["strict"].values()), "strict order leaks future trials"
    print("PASS: under --order strict no prediction depends on a later trial")


if __name__ == "__main__":
    main()
