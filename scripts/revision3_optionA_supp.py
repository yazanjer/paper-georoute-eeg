"""Revision 3, new experiments: supplementary Tables S11 (T-TIME), S12 (nested label-free selection), S13 (source-only
controls) and S14 (compute at B=1 and B=32, feedback latency). Reads paper/revision3/optionA.json
(scripts/revision3_optionA.py); writes supplementary/revision3_optionA_tables.tex (body) and
supplementary/supplementary_revision3_optionA.tex (standalone)."""
import json

o = json.load(open("paper/revision3/optionA.json"))
DSN = {"bci": "BCI IV-2a", "lee": "Lee2019-MI"}
BBN = {"lora": "CBraMod-LoRA", "eegnet": "EEGNet+EA"}
M = {"source": "Source", "t3a": "T3A", "lame": "LAME", "tent": "Tent $10^{-3}$", "tent@1e-4": "Tent $10^{-4}$",
     "shot_past": "SHOT-IM-W $10^{-4}$", "shot_past@1e-5": "SHOT-IM-W $10^{-5}$", "shot_im": "SHOT-IM $10^{-4}$ (T)",
     "shot_im@1e-5": "SHOT-IM $10^{-5}$ (T)", "ttime": "T-TIME $10^{-3}$", "ttime@1e-4": "T-TIME $10^{-4}$",
     "ttime@1e-5": "T-TIME $10^{-5}$", "rctta": "RCTTA", "rctta+t3a": "RCTTA+T3A", "geo_src": "MDM-RC"}
s = lambda x: "0.0" if abs(x) < 0.05 else f"{x:+.1f}".replace("-", "$-$")
n = lambda x: f"{x:.1f}"


def pv(p):
    if p is None:
        return "--"
    if p < 1e-3:
        e = f"{p:.1e}".split("e")
        return f"${e[0]}\\times10^{{{int(e[1])}}}$"
    return f"{p:.3f}" if p < 0.01 else f"{p:.2f}"


def ci(r):
    return f"{s(r['diff'])} [{s(r['ci'][0])}, {s(r['ci'][1])}]"


def wtl(r):
    return "/".join(str(x) for x in r["W/T/L"])


L = [r"\begin{table}[!h]\centering\scriptsize",
     r"\caption{T-TIME [20] (single-model version, Adam on all parameters, window 8, temperature 2) on the archived source "
     r"models of Tables 3 and 4 (jobs 500--519; T-TIME jobs 701--720 and 783--792), 5 seeds, prediction before update. "
     r"$\Delta$ = T-TIME minus the same source model (pp), 95\,\% bootstrap CI over subjects, W/T/L over subjects, two-sided "
     r"Wilcoxon $p$ (unadjusted; exploratory). Learning rates $10^{-3}$ and $10^{-4}$ were fixed before the runs; $10^{-5}$ was "
     r"added for CBraMod after both collapsed. B=1: the original sample-wise schedule.}\label{tab:s11}",
     r"\begin{tabular}{lllrrlr}\toprule Dataset & Backbone & B & Source & T-TIME lr & $\Delta$ [95\,\% CI] & W/T/L, $p$\\\midrule"]
for c, v in o["ttime"].items():
    ds, bb, b = c.split("_")
    first = True
    for m in [x for x in v if x.startswith("ttime")]:
        r = v[m]["vs_source"]
        L.append(f"{DSN[ds] if first else ''} & {BBN[bb] if first else ''} & {b[1:] if first else ''} & "
                 f"{n(v['source_mean']) if first else ''} & {M[m].replace('T-TIME ', '')} ({n(v[m]['mean'])}) & {ci(r)} & "
                 f"{wtl(r)}, {pv(r['p'])}\\\\")
        first = False
    L.append(r"\midrule")
L[-1] = r"\bottomrule\end{tabular}\end{table}"

L += [r"\begin{table}[!h]\centering\scriptsize",
      r"\caption{Nested, label-free method and learning-rate selection (jobs 761--780). In every outer fold, 20\,\% of the source "
      r"subjects (2 of 8 on BCI IV-2a, 9 of 45 on Lee2019-MI) are held out as pseudo-targets, source models are retrained on the "
      r"rest, and each candidate is streamed on the pseudo-targets exactly as on a real target. The candidate with the highest "
      r"mean pseudo-target accuracy is frozen (ties to the source model) and applied to the outer targets; no outer-target label "
      r"is used. Outer gains are read from runs sharing one set of source models (jobs 600--656; T-TIME: jobs 701--792). "
      r"Selected: gain of the frozen choice; Oracle: best single candidate chosen on the outer targets (not deployable); "
      r"$n$ = folds $\times$ seeds. Exploratory; $p$ unadjusted.}\label{tab:s12}",
      r"\begin{tabular}{llp{6.2cm}llll}\toprule Dataset & Backbone & Selection frequency ($n$) & Selected $\Delta$ [95\,\% CI] & "
      r"W/T/L, $p$ & Oracle & Oracle $\Delta$ [95\,\% CI]\\\midrule"]
for c, v in o["nested_selection"].items():
    ds, bb = c.split("_")
    fr = ", ".join(f"{M[m]} {k}" for m, k in v["selection_frequency"].items())
    r, q = v["selected_vs_source"], v["oracle_best_single_method"]
    L.append(f"{DSN[ds]} & {BBN[bb]} & {fr} ({v['folds_selected']}) & {ci(r)} & {wtl(r)}, {pv(r['p'])} & {M[q['method']]} & "
             f"{ci(q)}\\\\")
L += [r"\bottomrule\end{tabular}", r"\vspace{2mm}", r"\begin{tabular}{l" + "r" * 4 + r"}\toprule Candidate (outer gain over "
      r"source, pp) & BCI, CBraMod-LoRA & BCI, EEGNet+EA & Lee, CBraMod-LoRA & Lee, EEGNet+EA\\\midrule"]
cells = ["bci_lora", "bci_eegnet", "lee_lora", "lee_eegnet"]
for m in ["t3a", "lame", "tent", "tent@1e-4", "shot_past", "shot_past@1e-5", "shot_im", "shot_im@1e-5", "ttime", "ttime@1e-4",
          "ttime@1e-5"]:
    row = []
    for c in cells:
        r = o["nested_selection"][c]["every_method_vs_source"].get(m)
        row.append(ci(r) if r else "--")
    L.append(M[m] + " & " + " & ".join(row) + r"\\")
L.append(r"\bottomrule\end{tabular}\end{table}")

L += [r"\begin{table}[!h]\centering\scriptsize",
      r"\caption{Source-only controls (jobs 721--750 and 801--822), 5 seeds, same folds, stream and stopping rule as Tables 3 and 4. "
      r"No EA: no Euclidean alignment in training or in the stream. Probe: pretrained CBraMod frozen, only the head trained. "
      r"Random: CBraMod architecture from random weights, trained with the full fine-tuning recipe; it is compared with the "
      r"standard CBraMod-LoRA and with the pretrained full-fine-tuning models of Table 6, which share architecture, recipe, data "
      r"and seeds. $\Delta$ in pp with 95\,\% CI, W/T/L and Wilcoxon $p$ over subjects. T3A and LAME: change from the control's "
      r"own source model.}\label{tab:s13}",
      r"\begin{tabular}{lllrllll}\toprule Dataset & Backbone & Control & Acc & vs standard $\Delta$ [95\,\% CI] & W/T/L, $p$ & "
      r"T3A $\Delta$ & LAME $\Delta$\\\midrule"]
NAMEC = {"noea": "No EA", "probe": "Linear probe", "random": "Random init."}
for c, v in o["controls"].items():
    ds, bb, k = c.split("_")
    r = v["source_vs_standard"]
    L.append(f"{DSN[ds]} & {BBN[bb]} & {NAMEC[k]} & {n(v['source_mean'])} & {ci(r)} (standard {n(v['standard_source_mean'])}) & "
             f"{wtl(r)}, {pv(r['p'])} & {ci(v['t3a']['vs_own_source']) if 't3a' in v else '--'} & "
             f"{ci(v['lame']['vs_own_source']) if 'lame' in v else '--'}\\\\")
    if "source_vs_fullft" in v:
        q = v["source_vs_fullft"]
        L.append(f" & & \\quad vs pretrained full FT & & {ci(q)} (full FT {n(v['fullft_source_mean'])}) & {wtl(q)}, {pv(q['p'])} & & \\\\")
L.append(r"\bottomrule\end{tabular}\end{table}")

L += [r"\begin{table}[!h]\centering\scriptsize",
      r"\caption{Computation per trial (ms, median over three subjects and three repeats; per-batch time divided by B) in 32-bit "
      r"floating point, CUDA-synchronised (jobs 781 and 782; BCI IV-2a on an NVIDIA RTX A4000, Lee2019-MI on an RTX 5000 Ada). "
      r"SHOT-IM and SHOT-IM-W adapt offline: total adaptation time divided by the number of trials. Prep.: band-pass, resampling "
      r"and epoching per trial; EA: alignment per batch. Peak: largest GPU memory over methods (MB). Feedback latency from the "
      r"recording: median inter-trial interval, mean (worst) wait for a batch of 8 or 32 trials to be recorded, and the "
      r"warm-up session length.}\label{tab:s14}",
      r"\begin{tabular}{lr" + "r" * 12 + r"}\toprule Cell & B & Source & T3A & LAME & Tent & SHOT-IM-W & SHOT-IM & RCTTA & MDM-RC & "
      r"T-TIME & Prep. & EA & Peak\\\midrule"]
for c, v in o["timing"].items():
    if "per_trial_ms" not in v:
        continue
    ds, bb, b = c.split("_")
    t = v["per_trial_ms"]
    g = lambda k: f"{t[k]:.1f}" if k in t else "--"
    L.append(f"{DSN[ds]}, {BBN[bb]} & {b[1:]} & {g('source')} & {g('t3a')} & {g('lame')} & {g('tent')} & "
             f"{g('shot_past (offline)')} & {g('shot_im (offline)')} & {g('rctta')} & {g('geo_src')} & {g('ttime')} & "
             f"{v['preproc_per_trial_ms']:.1f} & {v['ea_per_batch_ms']:.1f} & {max(v['peak_gpu_mem_mb'].values()):.0f}\\\\")
L.append(r"\midrule")
for ds in DSN:
    v = o["timing"].get(f"{ds}_latency")
    if v:
        w = v["batch_wait_s"]
        L.append(f"\\multicolumn{{14}}{{l}}{{{DSN[ds]}: inter-trial interval {v['iti_median_s']:.2f} s; wait for B=8 "
                 f"{w['8']['mean']:.0f} s ({w['8']['worst']:.0f} s), B=32 {w['32']['mean']:.0f} s ({w['32']['worst']:.0f} s); "
                 f"warm-up session {v['warmup_recording_s_median'] / 60:.0f} min}}\\\\")
L.append(r"\bottomrule\end{tabular}\end{table}")

body = "\n".join(L) + "\n"
open("supplementary/revision3_optionA_tables.tex", "w").write(body)
open("supplementary/supplementary_revision3_optionA.tex", "w").write(
    r"\documentclass[10pt]{article}\usepackage[margin=1.6cm,landscape]{geometry}\usepackage{booktabs}\usepackage[T1]{fontenc}"
    r"\usepackage{newtxtext,newtxmath}\renewcommand{\thetable}{S\arabic{table}}\setcounter{table}{10}\begin{document}"
    r"\section*{Supplementary data, revision 3: Tables S11--S14}Generated by \texttt{scripts/revision3\_optionA\_supp.py} from "
    r"\texttt{paper/revision3/optionA.json} (\texttt{scripts/revision3\_optionA.py}). Reference [20]: S. Li et al., T-TIME, "
    r"IEEE Trans. Biomed. Eng. 71(2), 2024." "\n" + body + r"\end{document}" "\n")
print("written")
