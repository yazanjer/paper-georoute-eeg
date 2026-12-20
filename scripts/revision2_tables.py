"""Revision 2: the numbers of Tables 3-5, the hypotheses and the failure rates under the strict
prediction-before-update order.

Online rows (source, T3A, LAME, Tent, RCTTA, RCTTA+T3A, MDM-RC) come from jobs 500-519, --order strict.
Transductive rows (SHOT-IM 1e-4 / 1e-5, RCTTA offline) are not affected by the order and are taken from the
original benchmark summary (paper/revision/summary_tta.json, jobs 100-134); their delta is relative to the
source model of those runs. Holm correction: one family per (dataset, backbone) = the 6 strict online
methods + the 3 transductive methods (raw p of each against its own source model), as in revision 1.

Run:  python scripts/revision2_tables.py [--res-glob ...]
Out:  paper/revision2/summary_strict.json, online_vs_offline_strict.json, hypotheses_strict.json,
      failure_strict.json and tables_strict.md
"""
from __future__ import annotations

import argparse, collections, glob, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revision_stats as R  # noqa: E402

ONLINE6 = ["t3a", "lame", "tent", "tent@1e-4", "rctta", "rctta+t3a"]
TRANS = ["shot_im", "shot_im@1e-5", "rctta_offline"]
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def load(pattern, order):
    acc = collections.defaultdict(dict)
    for f in sorted(glob.glob(pattern)):
        j = json.load(open(f))
        if j["config"].get("order", "batch") != order:
            continue
        ds = "bci" if j["dataset"].startswith("bnci") else "lee"
        for m, v in j["methods"].items():
            acc[(ds, j["backbone"], m)][(int(j["target"]), int(j["seed"]))] = float(v["acc"])
    return acc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--res-glob", default=os.path.join(ROOT, "results", "5[01][0-9]_r2strict_*", "*_tta_*.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "paper", "revision2"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    orig = json.load(open(os.path.join(ROOT, "paper", "revision", "summary_tta.json")))
    acc = load(a.res_glob, "strict")
    have = {(d, b) for (d, b, m), v in acc.items() if m == "source" and v}
    R.METHODS = ["source"] + ONLINE6
    _, summ = R.summarise_tta(acc)
    # combine with the transductive rows and redo Holm over the 9 comparisons of each family
    for key, cell in summ.items():
        for m in TRANS:
            if m in orig.get(key, {}):
                cell[m] = dict(orig[key][m], from_original_runs=True)
        ms = [m for m in ONLINE6 + TRANS if m in cell and "p_raw" in cell[m]]
        adj = R.holm([cell[m]["p_raw"] for m in ms])
        for m, p in zip(ms, adj):
            cell[m]["p_holm"] = float(p)
        cell["_seeds"] = sorted({k for (d, b, mm), v in acc.items() if f"{d}_{b}" == key for _, k in v})
    json.dump(summ, open(os.path.join(a.out, "summary_strict.json"), "w"), indent=1)

    # best strict online method vs best transductive; best online EEGNet vs best online CBraMod
    ovo = {}
    def subj(ds, bb, m, src):
        _, _, A = R.matrix(acc, ds, bb, m)
        return np.nanmean(A, 1)
    for ds in ("bci", "lee"):
        best = {}
        for bb in ("cbramod", "eegnet"):
            if (ds, bb) not in have:
                continue
            cell = summ[f"{ds}_{bb}"]
            cand = ["source"] + [m for m in ONLINE6 if m in cell]
            best[bb] = max(cand, key=lambda m: cell[m]["mean"])
            ovo[f"{ds}_{bb}"] = {"best_online": best[bb], "best_online_mean": cell[best[bb]]["mean"]}
        if all((ds, bb) in have for bb in ("cbramod", "eegnet")):
            e = subj(ds, "eegnet", best["eegnet"], None)
            c = subj(ds, "cbramod", best["cbramod"], None)
            d = 100 * (e - c)
            ovo[f"{ds}_online_eegnet_minus_cbramod"] = {"eegnet": best["eegnet"], "cbramod": best["cbramod"],
                                                       "diff": float(d.mean()), "ci": R.boot_mean_ci(d),
                                                       "W/T/L": R.wtl(d), "p": R.wil(d)}
            _, _, Se = R.matrix(acc, ds, "eegnet", "source")
            _, _, Sc = R.matrix(acc, ds, "cbramod", "source")
            d = 100 * (Se.mean(1) - Sc.mean(1))
            ovo[f"{ds}_source_eegnet_minus_cbramod"] = {"diff": float(d.mean()), "ci": R.boot_mean_ci(d),
                                                       "W/T/L": R.wtl(d), "p": R.wil(d)}
    # transductive SHOT-IM (original runs) minus the best strict online method, paired over subjects
    oacc = R.load_tta()
    for ds in ("bci", "lee"):
        for bb in ("cbramod", "eegnet"):
            if (ds, bb) not in have:
                continue
            cell = summ[f"{ds}_{bb}"]
            off = max(["shot_im", "shot_im@1e-5"], key=lambda m: cell[m]["mean"])
            _, _, Bm = R.matrix(oacc, ds, bb, off)
            on = subj(ds, bb, ovo[f"{ds}_{bb}"]["best_online"], None)
            d = 100 * (np.nanmean(Bm, 1) - on)
            ovo[f"{ds}_{bb}"].update({"best_offline": off, "best_offline_mean": cell[off]["mean"],
                                      "offline_minus_online": float(d.mean()), "ci": R.boot_mean_ci(d),
                                      "W/T/L": R.wtl(d), "p": R.wil(d)})
    json.dump(ovo, open(os.path.join(a.out, "online_vs_offline_strict.json"), "w"), indent=1)

    # hypotheses H1, H2 (Holm over the family of 4) and the H4 margin RCTTA+T3A - T3A
    hyp, tests = {}, []
    for ds in ("bci", "lee"):
        if not all((ds, bb) in have for bb in ("cbramod", "eegnet")):
            continue
        _, _, Se = R.matrix(acc, ds, "eegnet", "source")
        _, _, Sc = R.matrix(acc, ds, "cbramod", "source")
        _, _, T = R.matrix(acc, ds, "cbramod", "t3a")
        for h, d in (("H1", 100 * (Se.mean(1) - Sc.mean(1))), ("H2", 100 * (np.nanmean(T, 1) - Sc.mean(1)))):
            hyp[f"{h}_{ds}"] = {"diff": float(d.mean()), "ci": R.boot_mean_ci(d), "W/T/L": R.wtl(d), "p_raw": R.wil(d)}
            tests.append(f"{h}_{ds}")
        for bb in ("cbramod", "eegnet"):
            _, _, T = R.matrix(acc, ds, bb, "t3a")
            _, _, RT = R.matrix(acc, ds, bb, "rctta+t3a")
            d = 100 * (np.nanmean(RT, 1) - np.nanmean(T, 1))
            hyp[f"H4_{ds}_{bb}_rctta+t3a-t3a"] = {"diff": float(d.mean()), "ci": R.boot_mean_ci(d), "W/T/L": R.wtl(d),
                                                 "p": R.wil(d), "excludes_gain_ge_1.5pp": bool(R.boot_mean_ci(d)[1] < 1.5)}
    for t, p in zip(tests, R.holm([hyp[t]["p_raw"] for t in tests])):
        hyp[t]["p_holm_family4"] = float(p)
    # H3 for Tent (lr 1e-3) under the strict order: difference of failure rates CBraMod - EEGNet,
    # subject-cluster bootstrap exactly as in revision_stats.py (SHOT-IM is transductive: original runs)
    for ds in ("bci", "lee"):
        if not all((ds, bb) in have for bb in ("cbramod", "eegnet")):
            continue
        out = {}
        for bb in ("cbramod", "eegnet"):
            _, _, Sx = R.matrix(acc, ds, bb, "source")
            _, _, A = R.matrix(acc, ds, bb, "tent")
            out[bb] = (A < Sx - 1e-12)
        n = min(out["cbramod"].shape[0], out["eegnet"].shape[0])
        idx = R.RNG.integers(0, n, size=(R.B, n))
        bs = out["cbramod"][idx].mean(axis=(1, 2)) - out["eegnet"][idx].mean(axis=(1, 2))
        hyp[f"H3_{ds}_tent"] = {"rate_cbramod": float(out["cbramod"].mean()), "rate_eegnet": float(out["eegnet"].mean()),
                               "diff": float(out["cbramod"].mean() - out["eegnet"].mean()),
                               "ci": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]}
    json.dump(hyp, open(os.path.join(a.out, "hypotheses_strict.json"), "w"), indent=1)

    # Markdown version of Tables 3-4
    lines = []
    for ds in ("bci", "lee"):
        lines.append(f"\n### {ds}\n\n| Method | CBraMod Acc | Δ [CI] | W/T/L | ↓ (≥5) | p Holm | EEGNet Acc | Δ [CI] | W/T/L | ↓ (≥5) | p Holm |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|---|")
        for m in ["source"] + ONLINE6 + TRANS + ["geo_src"]:
            row = [m]
            for bb in ("cbramod", "eegnet"):
                e = summ.get(f"{ds}_{bb}", {}).get(m)
                if not e:
                    row += ["-"] * 5
                elif "delta" not in e:
                    row += [f"{e['mean']:.1f}", "–", "–", "–", "–"]
                else:
                    row += [f"{e['mean']:.1f}", f"{e['delta']:+.1f} [{e['delta_ci'][0]:.1f}, {e['delta_ci'][1]:.1f}]",
                            f"{e['W']}/{e['T']}/{e['L']}", f"{e['runs_below']} ({e['runs_loss_ge5pp']})",
                            f"{e['p_holm']:.2g}"]
            lines.append("| " + " | ".join(row) + " |")
    md = "\n".join(lines)
    open(os.path.join(a.out, "tables_strict.md"), "w").write(md)
    print(md)
    print(json.dumps(ovo, indent=1))
    print(json.dumps(hyp, indent=1))


if __name__ == "__main__":
    main()
