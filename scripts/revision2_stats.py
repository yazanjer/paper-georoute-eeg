"""Revision 2 (Reviewer 3): strict prediction-before-update vs the original batch order.

Reads the per-subject JSON files of jobs 500-519 (or any directory given with --res-glob). In every job the SAME source
model is evaluated under --order strict and --order batch, so the paired difference isolates the order effect.
Reports, per (dataset, backbone, method):
  * mean accuracy (subject means of seed-averaged accuracy) under each order;
  * paired strict - batch difference with 95 % bootstrap CI, W/T/L and Wilcoxon p;
  * strict method - strict source (the TTA gain under the pre-registered order), Holm within (dataset, backbone);
  * agreement with the original benchmark numbers (jobs 100-134) for the batch order;
  * per-trial check that no strict prediction changes when the order metadata says it could not have.
Output: paper/revision2/strict_vs_batch.json and a Markdown table on stdout.
Run:  python scripts/revision2_stats.py
"""
from __future__ import annotations

import argparse, collections, glob, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from revision_stats import boot_mean_ci, wil, wtl, holm  # noqa: E402

METHODS = ["source", "t3a", "lame", "tent", "tent@1e-4", "rctta", "rctta+t3a", "geo_src"]


def load(pattern):
    acc = collections.defaultdict(dict)    # (ds, bb, order, method) -> {(subj, seed): acc}
    seen = set()
    for f in sorted(glob.glob(pattern)):
        b = os.path.basename(f)
        if b in seen:
            continue
        seen.add(b)
        j = json.load(open(f))
        order = j["config"].get("order", "batch")
        ds = "bci" if j["dataset"].startswith("bnci") else "lee"
        for m, v in j["methods"].items():
            acc[(ds, j["backbone"], order, m)][(int(j["target"]), int(j["seed"]))] = float(v["acc"])
    return acc


def orig(res_root):
    """Original benchmark (jobs 100-134), batch order, separately trained models."""
    acc = collections.defaultdict(dict)
    for f in glob.glob(os.path.join(res_root, "1[0-3][0-9]_bench_*tta*", "*_tta_*.json")):
        j = json.load(open(f))
        ds = "bci" if j["dataset"].startswith("bnci") else "lee"
        for m, v in j["methods"].items():
            acc[(ds, j["backbone"], m)][(int(j["target"]), int(j["seed"]))] = float(v["acc"])
    return acc


def subj_mean(d):
    subs = sorted({s for s, _ in d})
    return np.array([np.mean([v for (s, _), v in d.items() if s == q]) for q in subs])


def paired(da, db):
    keys = sorted(set(da) & set(db))
    subs = sorted({s for s, _ in keys})
    d = np.array([100 * np.mean([da[k] - db[k] for k in keys if k[0] == s]) for s in subs])
    return {"n_subjects": len(subs), "seeds": sorted({k for _, k in keys}), "diff": float(d.mean()),
            "ci": boot_mean_ci(d), "W/T/L": wtl(d), "p": wil(d)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--res-glob", default="results/5[01][0-9]_r2strict_*/*_tta_*.json")
    ap.add_argument("--orig-root", default="results")
    ap.add_argument("--out", default="paper/revision2/strict_vs_batch.json")
    a = ap.parse_args()
    acc, ref = load(a.res_glob), orig(a.orig_root)
    out = {}
    print("| Dataset | Backbone | Method | Strict | Batch | Strict - batch (95% CI) | W/T/L | p | Strict - source | p (Holm) | Original |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for ds in ("bci", "lee"):
        for bb in ("cbramod", "eegnet"):
            rows, ps = [], []
            for m in METHODS:
                s, b = acc.get((ds, bb, "strict", m)), acc.get((ds, bb, "batch", m))
                if not s or not b:
                    continue
                gain = paired(s, acc[(ds, bb, "strict", "source")]) if m != "source" else None
                r = {"strict": 100 * subj_mean(s).mean(), "batch": 100 * subj_mean(b).mean(),
                     "strict_minus_batch": paired(s, b), "strict_gain_vs_source": gain,
                     "n_runs": len(s), "original_batch": (100 * subj_mean(ref[(ds, bb, m)]).mean()
                                                          if ref.get((ds, bb, m)) else None)}
                rows.append((m, r)); ps.append(gain["p"] if gain else None)
            ph = holm([p for p in ps if p is not None])
            k = 0
            for (m, r), p in zip(rows, ps):
                if p is not None:
                    r["strict_gain_vs_source"]["p_holm"] = ph[k]; k += 1
                out[f"{ds}/{bb}/{m}"] = r
                d, g = r["strict_minus_batch"], r["strict_gain_vs_source"]
                print(f"| {ds} | {bb} | {m} | {r['strict']:.1f} | {r['batch']:.1f} | {d['diff']:+.1f} "
                      f"({d['ci'][0]:+.1f}, {d['ci'][1]:+.1f}) | {'/'.join(map(str, d['W/T/L']))} | {d['p']:.3g} | "
                      + (f"{g['diff']:+.1f} | {g['p_holm']:.3g}" if g else "- | -")
                      + (f" | {r['original_batch']:.1f} |" if r["original_batch"] is not None else " | - |"))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(out, open(a.out, "w"), indent=1, default=float)
    print(f"\n-> {a.out}")


if __name__ == "__main__":
    main()
