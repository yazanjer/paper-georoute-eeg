"""Revision 2: supplementary tables and text numbers from the protocol-order runs only.

Online methods come from jobs 500-519 (--order strict, files *_strict.json); transductive methods (SHOT-IM,
RCTTA offline), which do not depend on the online order, from the original benchmark runs (jobs 100-134);
warm-up / single-trial / full fine-tuning / subject-level selection from the protocol-order re-run of the
revision-1 analyses (jobs 600-655, via scripts/revision_new_stats.py with R2STRICT=1).

Writes into --out: tab_warmup.tex, tab_kappa.tex, tab_persub_online.tex, numbers.json
Run from the repository root:  R2STRICT=1 python scripts/revision2_supp_full.py --out DIR
"""
import argparse, collections, glob, json, os, sys
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
RES = os.path.join(ROOT, "results")
ONLINE = ["source", "t3a", "lame", "tent", "tent@1e-4", "rctta", "rctta+t3a", "geo_src"]
TRANS = ["shot_im", "shot_im@1e-5", "rctta_offline"]
NAME = {"source": "Source", "t3a": "T3A", "lame": "LAME", "tent": "Tent $10^{-3}$", "tent@1e-4": "Tent $10^{-4}$",
        "shot_im": "SHOT-IM $10^{-4}$", "shot_im@1e-5": "SHOT-IM $10^{-5}$", "rctta": "RCTTA", "rctta+t3a": "RCTTA+T3A",
        "rctta_offline": "RCTTA offline", "geo_src": "MDM-RC"}
KAPPA_ROWS = ["source", "t3a", "lame", "tent", "tent@1e-4", "shot_im", "shot_im@1e-5", "rctta", "rctta+t3a", "rctta_offline"]
PERSUB_ROWS = [("source", "Source"), ("t3a", "T3A"), ("lame", "LAME"), ("tent", "Tent, $10^{-3}$"),
               ("tent@1e-4", "Tent, $10^{-4}$"), ("shot_im", "SHOT-IM, $10^{-4}$ (T)"),
               ("shot_im@1e-5", "SHOT-IM, $10^{-5}$ (T)"), ("rctta", "RCTTA"), ("rctta+t3a", "RCTTA+T3A"),
               ("rctta_offline", "RCTTA offline (T)"), ("geo_src", "MDM-RC")]


def load():
    """(ds, bb, method) -> {(subject, seed): {acc, bacc, kappa}}"""
    R = collections.defaultdict(dict)
    for f in glob.glob(os.path.join(RES, "5[01]?_r2strict_*", "*_tta_*_strict.json")):
        j = json.load(open(f))
        if j["config"].get("order") != "strict":
            continue
        ds = "bci" if j["dataset"].startswith("bnci") else "lee"
        for m, v in j["methods"].items():
            if m in ONLINE:
                R[(ds, j["backbone"], m)][(int(j["target"]), int(j["seed"]))] = v
    for f in glob.glob(os.path.join(RES, "1[0-3]?_bench_*", "*_tta_*.json")):
        j = json.load(open(f))
        ds = "bci" if j["dataset"].startswith("bnci") else "lee"
        for m, v in j["methods"].items():
            if m in TRANS:
                R[(ds, j["backbone"], m)][(int(j["target"]), int(j["seed"]))] = v
    return R


def subj(d, key):
    subs = sorted({s for s, _ in d})
    return subs, np.array([np.mean([v[key] for (s, k), v in d.items() if s == q]) for q in subs])


def kappa_table(R):
    cols = [(ds, bb) for ds in ("bci", "lee") for bb in ("cbramod", "eegnet")]
    cell = {}
    for c in cols:
        for m in KAPPA_ROWS:
            d = R.get((c[0], c[1], m))
            if not d:
                continue
            _, ba = subj(d, "bacc"); _, ka = subj(d, "kappa")
            cell[(c, m)] = (100 * ba.mean(), 100 * ba.std(ddof=1), ka.mean(), ka.std(ddof=1))
    best = {c: (max(cell[(c, m)][0] for m in KAPPA_ROWS if (c, m) in cell),
                max(cell[(c, m)][2] for m in KAPPA_ROWS if (c, m) in cell)) for c in cols}
    k2 = lambda x: (f"{x:.2f}").replace("0.", ".", 1) if x >= 0 else "$-$" + (f"{-x:.2f}").replace("0.", ".", 1)
    rows = []
    for m in KAPPA_ROWS:
        r = [NAME[m]]
        for c in cols:
            b, bs, k, ks = cell[(c, m)]
            bt = f"{b:.1f}"; kt = k2(k)
            if round(b, 1) == round(best[c][0], 1):
                bt = "\\textbf{" + bt + "}"
            if round(k, 2) == round(best[c][1], 2):
                kt = "\\textbf{" + kt + "}"
            r += [bt + "{\\tiny$\\pm$" + f"{bs:.1f}" + "}", kt + "{\\tiny$\\pm$" + k2(ks) + "}"]
        rows.append(" & ".join(r) + "\\\\")
    return "\n".join(rows) + "\n"


def persub_rows(R):
    out = []
    for bb, title in (("cbramod", "CBraMod-LoRA"), ("eegnet", "EEGNet+EA")):
        out.append("\\multicolumn{11}{l}{\\textit{" + title + ", online stream (protocol order), mean of 5 seeds}}\\\\")
        for m, lab in PERSUB_ROWS:
            subs, a = subj(R[("bci", bb, m)], "acc")
            assert len(subs) == 9, (bb, m, subs)
            out.append(lab + " & " + " & ".join(f"{100 * x:.1f}" for x in a) + f" & {100 * a.mean():.1f} \\\\")
        out.append("\\midrule")
    return "\n".join(out) + "\n"


def warmup_table(NS):
    S = NS["summary"]
    g = lambda ds, mdl, cond, m: S.get(f"{ds}|{mdl}|{cond}|{m}", {}).get("mean")
    f = lambda x: "--" if x is None else f"{x:.1f}"
    blocks = [("bs1w0", "No warm-up (cold start)", ["source", "t3a", "tent@1e-4"]),
              ("bs1w32", "Last 32 warm-up trials", ["source", "t3a", "tent@1e-4", "shot_past@1e-5"]),
              ("bs1w96", "Last 96 warm-up trials (BCI IV-2a only)", ["source", "t3a", "tent@1e-4", "shot_past@1e-5"]),
              ("bs1", "Full warm-up session", ["source", "t3a", "tent@1e-4", "shot_past@1e-5"])]
    nm = {"source": "Source", "t3a": "T3A", "tent@1e-4": "Tent $10^{-4}$", "shot_past@1e-5": "SHOT-IM-W $10^{-5}$"}
    out = []
    for i, (cond, title, ms) in enumerate(blocks):
        if i:
            out.append("\\midrule")
        out.append("\\multicolumn{5}{l}{\\textit{" + title + "}}\\\\")
        for m in ms:
            out.append(nm[m] + " & " + " & ".join(f(g(ds, mdl, cond, m)) for ds in ("bci", "lee") for mdl in ("lora", "eegnet")) + " \\\\")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True)
    ap.add_argument("--new-stats", default=os.path.join(ROOT, "paper", "revision", "new_stats_strict.json"))
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    R = load(); NS = json.load(open(a.new_stats))
    open(os.path.join(a.out, "tab_kappa.tex"), "w").write(kappa_table(R))
    open(os.path.join(a.out, "tab_persub_online.tex"), "w").write(persub_rows(R))
    open(os.path.join(a.out, "tab_warmup.tex"), "w").write(warmup_table(NS))
    # numbers used in the supplementary text
    N = {}
    sm = {(ds, bb, m): subj(R[(ds, bb, m)], "acc")[1] * 100 for (ds, bb, m) in R}
    for ds in ("bci", "lee"):
        for bb in ("cbramod", "eegnet"):
            src = sm[(ds, bb, "source")]
            for m in ONLINE[1:] + TRANS:
                if (ds, bb, m) in sm:
                    d = sm[(ds, bb, m)] - src
                    N[f"{ds}|{bb}|{m}"] = {"mean_diff": float(d.mean()), "n_worse": int((d < 0).sum()), "n": int(len(d)),
                                           "min": float(d.min()), "max": float(d.max())}
    json.dump(N, open(os.path.join(a.out, "numbers.json"), "w"), indent=1)
    print("written", a.out)


if __name__ == "__main__":
    main()
