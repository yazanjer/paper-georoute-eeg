"""Revision 2: LaTeX for the supplementary document from the strict-order results.

Writes supplementary/revision2_strict.tex and supplementary/revision2_hyp.tex with
  * Table S12: every online method in the strict (prediction-before-update) and in the original batch order, the
    paired strict - batch difference, and the original benchmark value (jobs 100-134);
  * the hypothesis table (tab:hyp) with H1, H2, H3 (Tent) and H4 (RCTTA) under the strict order; SHOT-IM in H3 and
    GeoRoute in H4 are unaffected by the order and keep the values of paper/revision/hypotheses.json and geo margins.
Run:  python scripts/revision2_supp.py [--dir paper/revision2]
"""
from __future__ import annotations

import argparse, json, os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MNAME = [("source", "Source"), ("t3a", "T3A"), ("lame", "LAME"), ("tent", "Tent, lr $10^{-3}$"),
         ("tent@1e-4", "Tent, lr $10^{-4}$"), ("rctta", "RCTTA"), ("rctta+t3a", "RCTTA+T3A"), ("geo_src", "MDM-RC")]


def f(x, nd=1, sign=False):
    if abs(x) < 0.5 * 10 ** -nd:
        return "0." + "0" * nd if nd else "0"
    s = f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"
    return s.replace("-", "$-$")


def pv(x):
    if x < 1e-3:
        import math
        e = math.floor(math.log10(x)); a = x / 10 ** e
        return f"${a:.1f}{{\\times}}10^{{{e}}}$"
    return f"{x:.3f}" if x < 0.01 else f"{x:.2f}"


def ci(c, nd=1):
    return f"[{f(c[0], nd)}, {f(c[1], nd)}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.path.join(ROOT, "paper", "revision2"))
    ap.add_argument("--out", default=os.path.join(ROOT, "supplementary"))
    a = ap.parse_args()
    SB = json.load(open(os.path.join(a.dir, "strict_vs_batch.json")))
    H = json.load(open(os.path.join(a.dir, "hypotheses_strict.json")))
    S = json.load(open(os.path.join(a.dir, "summary_strict.json")))
    H1J = json.load(open(os.path.join(ROOT, "paper", "revision", "hypotheses.json")))

    rows = []
    for ds, dsn in (("bci", "BCI IV-2a"), ("lee", "Lee2019-MI")):
        for bb, bbn in (("cbramod", "CBraMod-LoRA"), ("eegnet", "EEGNet+EA")):
            first = True
            for mm, mn in MNAME:
                k = f"{ds}/{bb}/{mm}"
                if k not in SB:
                    continue
                e = SB[k]; d = e.get("strict_minus_batch")
                lab = f"{dsn}, {bbn}" if first else ""
                first = False
                orig = f(e["original_batch"]) if e.get("original_batch") is not None else "--"
                if d:
                    rows.append(f"{lab} & {mn} & {f(e['strict'])} & {f(e['batch'])} & {f(d['diff'], sign=True)} "
                                f"{ci(d['ci'])} & {'/'.join(map(str, d['W/T/L']))} & {pv(d['p'])} & {orig} \\\\")
                else:
                    rows.append(f"{lab} & {mn} & {f(e['strict'])} & {f(e['batch'])} & -- & -- & -- & {orig} \\\\")
            rows.append("\\addlinespace")
    seeds = {k: v.get("_seeds") for k, v in S.items()}
    note = ("Lee2019-MI CBraMod-LoRA: seeds " + ", ".join(map(str, seeds.get("lee_cbramod") or [])) + ". "
            if seeds.get("lee_cbramod") and len(seeds["lee_cbramod"]) < 5 else "")
    t12 = r"""
\begin{table}[!htbp]
\centering
\caption{Online methods in the protocol order (strict: each batch is predicted before any method adapts on it) and in
the original order (batch: the current batch is used before its predictions are returned), with the same source
models (jobs 500--519, 5 seeds). Accuracy (\%%, mean over subjects of seed means); paired strict $-$ batch difference
with 95\,\%% bootstrap CI over subjects, W/T/L and Wilcoxon $p$ (uncorrected). Original = the value of the original
benchmark runs (jobs 100--134, batch order, source models trained in those runs). MDM-RC does not depend on the
backbone. %s}
\label{tab:strict}
\setlength{\tabcolsep}{3pt}
\begin{adjustbox}{max width=\textwidth}
\begin{tabular}{@{}llrrlrrr@{}}
\toprule
Dataset, backbone & Method & Strict & Batch & Strict $-$ batch [95\,\%% CI] & W/T/L & $p$ & Original \\
\midrule
%s
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""" % (note, "\n".join(rows[:-1]))

    def hrow(e, key="p_raw", holm=False):
        p = e.get(key)
        return (f"{f(e['diff'], sign=True)}\\,pp {ci(e['ci'])}, {'/'.join(map(str, e['W/T/L']))}, "
                f"{'Holm ' if holm else ''}$p={pv(p).strip('$')}$")

    def t2(ds):  # H2 = T3A vs source on CBraMod, Holm within (dataset, backbone) as in Tables 3-4
        e = S[f"{ds}_cbramod"]["t3a"]
        return (f"{f(e['delta'], sign=True)}\\,pp {ci(e['delta_ci'])}, {e['W']}/{e['T']}/{e['L']}, "
                f"Holm $p={pv(e['p_holm']).strip('$')}$")

    def h3(ds, mm, src):
        e = src[f"H3_{ds}_{mm}"]
        return f"{f(100 * e['diff'], 1, sign=True)} {ci([100 * e['ci'][0], 100 * e['ci'][1]])}"

    def h4(ds):
        out = []
        for bb, n in (("cbramod", "CBraMod"), ("eegnet", "EEGNet")):
            e = H[f"H4_{ds}_{bb}_rctta+t3a-t3a"]
            out.append(f"{n} {f(e['diff'], sign=True)} {ci(e['ci'])}")
        return "RCTTA+T3A vs T3A: " + "; ".join(out)

    h1 = {ds: H[f"H1_{ds}"] for ds in ("bci", "lee")}
    v1 = {ds: "confirmed" if h1[ds]["p_raw"] < 0.05 else "directional" for ds in h1}
    v2 = {ds: "confirmed" if S[f"{ds}_cbramod"]["t3a"]["p_holm"] < 0.05 else "directional" for ds in h1}
    verdict = lambda v: (f"\\textbf{{{v['lee'].capitalize()}}} on Lee2019-MI; \\textbf{{{v['bci']}}} on BCI IV-2a"
                         if v["lee"] != v["bci"] else f"\\textbf{{{v['lee'].capitalize()}}} on both datasets")
    thyp = r"""
\begin{table}[!htbp]
\centering
\caption{Verdicts on the pre-specified hypotheses, with the online methods in the protocol order (jobs 500--519).
Paired differences with 95\,\%% bootstrap CIs over subjects, W/T/L and $p$; confirmed = pre-specified test significant
after the pre-specified correction (H1: Wilcoxon; H2: Wilcoxon, Holm within dataset and backbone as in Tables 3--4 of
the main text). SHOT-IM (transductive) and GeoRoute are not affected by the order and come from the original runs.}
\label{tab:hyp}
\setlength{\tabcolsep}{4pt}
\begin{adjustbox}{max width=\textwidth}
\begin{tabular}{@{}>{\raggedright\arraybackslash}p{3.4cm}>{\raggedright\arraybackslash}p{4.4cm}>{\raggedright\arraybackslash}p{4.4cm}>{\raggedright\arraybackslash}p{4.4cm}@{}}
\toprule
Hypothesis & BCI IV-2a & Lee2019-MI & Verdict \\
\midrule
H1: EEGNet+EA source $\ge$ CBraMod-LoRA source & %s & %s & %s \\
H2: T3A improves CBraMod & %s & %s & %s \\
H3: gradient TTA less stable on CBraMod (share of runs below source, aggressive lr; CBraMod $-$ EEGNet, pp) & Tent %s; SHOT-IM %s & Tent %s; SHOT-IM %s & \textbf{Supported} (descriptive) on both datasets for Tent and SHOT-IM \\
H4: GeoRoute / RCTTA add $<1.5$\,pp over the best geometry-free alternative & GeoRoute vs shared +0.6 [$-$1.0, 2.8]; %s & GeoRoute vs shared +0.3 [$-$0.4, 1.0]; %s & \textbf{Supported} on Lee2019-MI and for RCTTA on BCI IV-2a (CI excludes 1.5\,pp); \textbf{inconclusive} for GeoRoute on BCI IV-2a \\
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""" % (hrow(h1["bci"]), hrow(h1["lee"]), verdict(v1), t2("bci"), t2("lee"), verdict(v2),
       h3("bci", "tent", H), h3("bci", "shot_im", H1J), h3("lee", "tent", H), h3("lee", "shot_im", H1J), h4("bci"), h4("lee"))
    head = "% generated by scripts/revision2_supp.py -- do not edit\n"
    open(os.path.join(a.out, "revision2_strict.tex"), "w").write(head + t12)
    open(os.path.join(a.out, "revision2_hyp.tex"), "w").write(head + thyp)
    print("written", a.out)


if __name__ == "__main__":
    main()
