"""Revision 3, new experiments (jobs 701-792 and 801-822): analyses for the manuscript and the response letter.

1. T-TIME (Li et al., IEEE TBME 2023) on the archived Table 3/4 source models (jobs 500-519): source vs T-TIME at
   the three pre-specified learning rates (1e-3, 1e-4; 1e-5 for CBraMod), at B=32 and B=1. Paired contrasts over
   subjects (seed-mean), 95 % bootstrap CI, W/T/L, Wilcoxon p.
2. Nested, label-free method selection. Inside every outer fold the source subjects were split into inner sources
   and inner pseudo-targets (jobs 761-780, --inner-val). For each (dataset, backbone, seed, outer fold) the method
   with the highest mean accuracy on the inner pseudo-targets is chosen (ties go to source); no outer-target
   label is used. Its outer gain over source is then read from runs that share one set of source models:
   the matched c1 runs (jobs 600-656) for source, T3A, LAME, Tent and SHOT, the Table 3/4 models (jobs 500-519 and
   the T-TIME jobs) for T-TIME. Reported: gain of the selected method per outer subject (seed-mean), selection
   frequencies, and, separately, the oracle (best single method chosen on the outer targets, not a valid selector).
3. Controls (source-only accuracy unless noted): no Euclidean alignment (and T3A/LAME without EA), frozen
   backbone with a trained head (probe), CBraMod architecture from random initialisation, against the standard
   LoRA / EEGNet+EA source models of jobs 500-519.
4. Timing at B=1 and B=32 (jobs 781, 782), preprocessing and EA cost, and stream latency.
Output: paper/revision3/optionA.json and tables on stdout. Partial results are handled: each table states its n.
Run:  python scripts/revision3_optionA.py
"""
from __future__ import annotations
import collections, glob, json, os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from revision_stats import boot_mean_ci, wil, wtl  # noqa: E402

RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
DS = {"bci": "bnci2014_001", "lee": "lee2019_mi"}
BB = {"lora": "cbramod", "eegnet": "eegnet"}
TABLE34 = {("bci", "lora"): "50[0-4]_*", ("bci", "eegnet"): "50[5-9]_*",
           ("lee", "lora"): "51[0-4]_*", ("lee", "eegnet"): "51[5-9]_*"}
C1 = {("bci", "lora"): "60[0-4]_*/bnci*_cbramod_c1_strict.json", ("bci", "eegnet"): "60[0-4]_*/bnci*_eegnet_c1_strict.json",
      ("lee", "lora"): "6[15]*/lee*_cbramod_c1_strict.json", ("lee", "eegnet"): "62*/lee*_eegnet_c1_strict.json"}


def rows(pat):
    """(method -> {(target, seed): acc%}), first directory wins for a repeated file name (retries)."""
    acc, fold, seen = collections.defaultdict(dict), {}, set()
    for f in sorted(glob.glob(os.path.join(RES, pat))):
        if os.path.basename(f) in seen:
            continue
        seen.add(os.path.basename(f))
        j = json.load(open(f))
        k = (int(j["target"]), int(j["seed"]))
        fold[k] = int(j.get("fold", 0))
        for m, v in j["methods"].items():
            acc[m][k] = 100 * float(v["acc"] if isinstance(v, dict) else v)
    return acc, fold


def pair(a, b):
    keys = sorted(set(a) & set(b)); subs = sorted({s for s, _ in keys})
    if not subs:
        return None
    d = np.array([np.mean([a[k] - b[k] for k in keys if k[0] == s]) for s in subs])
    return {"diff": float(d.mean()), "ci": [float(x) for x in boot_mean_ci(d)], "W/T/L": wtl(d),
            "p": float(wil(d)) if len(d) > 5 else None, "n_subjects": len(subs), "seeds": sorted({k for _, k in keys})}


def smean(d):
    subs = sorted({s for s, _ in d})
    return float(np.mean([np.mean([v for (s, _), v in d.items() if s == q]) for q in subs])) if subs else None


def ttime_tables():
    out = {}
    for (ds, bb) in TABLE34:
        for bs, tag in (("32", ""), ("1", "bs1_")):
            # one batch size per table: B=1 files carry _bs1_ in their name
            acc = collections.defaultdict(dict)
            for f in sorted(glob.glob(os.path.join(RES, "7*", f"{DS[ds]}_*_tta_{BB[bb]}_ttime*strict.json"))):
                if ("_bs1_" in f) != (bs == "1"):
                    continue
                j = json.load(open(f)); k = (int(j["target"]), int(j["seed"]))
                for m, v in j["methods"].items():
                    acc[m].setdefault(k, 100 * float(v["acc"] if isinstance(v, dict) else v))
            if not acc.get("source"):
                continue
            cell = {"source_mean": smean(acc["source"])}
            for m in sorted(x for x in acc if x.startswith("ttime")):
                cell[m] = {"mean": smean(acc[m]), "vs_source": pair(acc[m], acc["source"])}
            out[f"{ds}_{bb}_B{bs}"] = cell
    return out


def nested():
    out = {}
    for (ds, bb), tpat in TABLE34.items():
        inner = collections.defaultdict(lambda: collections.defaultdict(list))   # (seed, fold) -> method -> [acc]
        for f in glob.glob(os.path.join(RES, "7[678]*", f"{DS[ds]}_*_tta_{BB[bb]}_inner_strict.json")):
            j = json.load(open(f))
            fi = int(re.search(r"_f(\d+)_", os.path.basename(f)).group(1))
            for m, v in j["methods"].items():
                inner[(int(j["seed"]), fi)][m].append(100 * float(v["acc"] if isinstance(v, dict) else v))
        if not inner:
            continue
        c1, c1fold = rows(C1[(ds, bb)])
        t34, t34fold = rows(f"{tpat}/{DS[ds]}_*_tta_{BB[bb]}_strict.json")
        tt = collections.defaultdict(dict)
        for f in sorted(glob.glob(os.path.join(RES, "7*", f"{DS[ds]}_*_tta_{BB[bb]}_ttime*strict.json"))):
            if "_bs1_" in f:
                continue
            j = json.load(open(f)); k = (int(j["target"]), int(j["seed"]))
            for m, v in j["methods"].items():
                tt[m].setdefault(k, 100 * float(v["acc"] if isinstance(v, dict) else v))

        def outer_gain(m, k):
            """gain of method m over source for outer target-seed k, from one set of source models."""
            if m == "source":
                return 0.0
            if m.startswith("ttime"):
                return tt[m][k] - tt["source"][k] if k in tt.get(m, {}) and k in tt.get("source", {}) else None
            return c1[m][k] - c1["source"][k] if k in c1.get(m, {}) and k in c1.get("source", {}) else None

        chosen, freq = {}, collections.Counter()
        for (seed, fi), ms in inner.items():
            means = {m: float(np.mean(v)) for m, v in ms.items()}
            best = max(means.values())
            pick = "source" if means.get("source", -1) >= best - 1e-9 else sorted(m for m, v in means.items() if v >= best - 1e-9)[0]
            chosen[(seed, fi)] = pick; freq[pick] += 1
        sel = {}
        for k, fi in c1fold.items():
            if (k[1], fi) in chosen:
                g = outer_gain(chosen[(k[1], fi)], k)
                if g is not None:
                    sel[k] = g
        zero = {k: 0.0 for k in sel}
        res = {"folds_selected": len(chosen), "selection_frequency": dict(freq.most_common()),
               "selected_vs_source": pair(sel, zero)}
        cands = sorted({m for ms in inner.values() for m in ms} - {"source"})
        orc = {}
        for m in cands:
            g = {k: outer_gain(m, k) for k in c1fold}
            g = {k: v for k, v in g.items() if v is not None}
            if g:
                orc[m] = pair(g, {k: 0.0 for k in g})
        if orc:
            bm = max(orc, key=lambda m: orc[m]["diff"])
            res["oracle_best_single_method"] = {"method": bm, **orc[bm]}
            res["every_method_vs_source"] = orc
        out[f"{ds}_{bb}"] = res
    return out


def controls():
    out = {}
    specs = {"noea": ("72[1-9]_*,73[0-9]_*,740_*,80[1-4]_*,81[1-6]_*", "_noea_strict"),
             "probe": ("74[1-5]_*,75[1-5]_*,80[56]_*,81[7-9]_*", "_probe_strict"),
             "random": ("74[6-9]_*,750_*,75[6-9]_*,760_*,80[78]_*,82[0-2]_*", "_random_strict")}
    for ds in DS:
        for bb in BB:
            std, _ = rows(f"{TABLE34[(ds, bb)]}/{DS[ds]}_*_tta_{BB[bb]}_strict.json")
            for name, (jobs, tag) in specs.items():
                if name != "noea" and bb == "eegnet":
                    continue
                acc = collections.defaultdict(dict)
                for jp in jobs.split(","):
                    a, _ = rows(f"{jp}/{DS[ds]}_*_tta_{BB[bb]}*{tag}.json")
                    for m, v in a.items():
                        for k, x in v.items():
                            acc[m].setdefault(k, x)
                if not acc.get("source"):
                    continue
                cell = {"source_mean": smean(acc["source"]), "standard_source_mean": smean(std["source"]),
                        "source_vs_standard": pair(acc["source"], std["source"])}
                for m in ("t3a", "lame"):
                    if m in acc:
                        cell[m] = {"mean": smean(acc[m]), "vs_own_source": pair(acc[m], acc["source"]),
                                   "vs_standard_same_method": pair(acc[m], std.get(m, {}))}
                if name == "random":
                    # architecture- and recipe-matched pretrained-vs-random contrast: the full fine-tuning source
                    # models (jobs 605-609, 630-634 and their retries) share architecture, recipe, data and seeds
                    ff, _ = rows(f"6[0-9]*/{DS[ds]}_*_tta_cbramod_fullft_c1_strict.json")
                    cell["fullft_source_mean"] = smean(ff["source"])
                    cell["source_vs_fullft"] = pair(acc["source"], ff["source"])
                out[f"{ds}_{bb}_{name}"] = cell
    return out


def timing():
    out = {}
    for f in sorted(glob.glob(os.path.join(RES, "78[12]_*", "*.json"))):
        try:
            out[os.path.relpath(f, RES)] = json.load(open(f))
        except Exception:
            pass
    return out


def timing_summary():
    """per dataset, backbone and batch size: median over targets and repeats of the per-trial compute (ms) of each
    method (per-batch time / B), its peak GPU memory, and the preprocessing and EA costs; plus stream latency."""
    out = {}
    for ds in DS:
        for bb in BB:
            for bs in ("32", "1"):
                per, mem, pre, ea, gpu = collections.defaultdict(list), collections.defaultdict(list), [], [], None
                for f in sorted(glob.glob(os.path.join(RES, "78[12]_*", f"{DS[ds]}_*_tta_{BB[bb]}_timing_bs{bs}_strict.json"))):
                    t = json.load(open(f))["timing"]; gpu = t["gpu"]
                    for m, v in t["methods"].items():
                        if v.get("per_batch_ms"):
                            per[m] += [x / int(bs) for x in v["per_batch_ms"]]
                        else:   # SHOT adapts offline on the whole target set: total time / number of trials
                            per[m + " (offline)"] += [1000 * x / t["n_trials"] for x in v["total_s"]]
                        mem[m].append(v["peak_gpu_mem_mb"])
                    pre.append(t.get("preproc_per_trial_ms")); ea.append(t.get("ea_per_batch_ms"))
                if not per:
                    continue
                out[f"{ds}_{bb}_B{bs}"] = {"gpu": gpu,
                    "per_trial_ms": {m: float(np.median(v)) for m, v in per.items()},
                    "peak_gpu_mem_mb": {m: float(max(v)) for m, v in mem.items()},
                    "preproc_per_trial_ms": float(np.median([x for x in pre if x is not None])),
                    "ea_per_batch_ms": float(np.median([x for x in ea if x is not None]))}
        lat = glob.glob(os.path.join(RES, "78[12]_*", f"latency_{DS[ds]}.json"))
        if lat:
            j = json.load(open(lat[0]))
            out[f"{ds}_latency"] = {k: j[k] for k in ("epoch_s", "iti_median_s", "iti_p5_p95_s", "batch_wait_s",
                                                      "warmup_recording_s_median", "warmup_recording_s_range")}
    return out


def main():
    out = {"ttime": ttime_tables(), "nested_selection": nested(), "controls": controls(), "timing_files": sorted(timing()),
           "timing": timing_summary()}
    os.makedirs(os.path.join(RES, "..", "paper", "revision3"), exist_ok=True)
    json.dump(out, open(os.path.join(RES, "..", "paper", "revision3", "optionA.json"), "w"), indent=1)
    f = lambda p: "n/a" if p is None else f"{p['diff']:+.2f} [{p['ci'][0]:+.2f},{p['ci'][1]:+.2f}] {p['W/T/L']} p={p['p'] if p['p'] is None else round(p['p'],6)} n={p['n_subjects']} seeds={p['seeds']}"
    print("== T-TIME (gain over source, pp) ==")
    for c, v in out["ttime"].items():
        print(c, f"source {v['source_mean']:.2f}", *[f"| {m} {v[m]['mean']:.2f} {f(v[m]['vs_source'])}" for m in v if m.startswith("ttime")])
    print("== Nested label-free selection ==")
    for c, v in out["nested_selection"].items():
        print(c, "folds", v["folds_selected"], v["selection_frequency"], "| selected", f(v["selected_vs_source"]),
              "| oracle", v.get("oracle_best_single_method", {}).get("method"), f(v.get("oracle_best_single_method")))
    print("== Controls (source-only) ==")
    for c, v in out["controls"].items():
        print(c, f"{v['source_mean']:.2f} vs standard {v['standard_source_mean']:.2f}", f(v["source_vs_standard"]),
              f"p={v['source_vs_standard']['p']:.2g}" if v["source_vs_standard"]["p"] is not None else "")
        if "source_vs_fullft" in v:
            print("   vs pretrained full fine-tuning", f"{v['fullft_source_mean']:.2f}", f(v["source_vs_fullft"]))
        for m in ("t3a", "lame"):
            if m in v:
                print(f"   {m} {v[m]['mean']:.2f} vs own source", f(v[m]["vs_own_source"]), "| vs standard same method", f(v[m]["vs_standard_same_method"]))
    print("== Timing: per-trial compute, ms (median) ==")
    for c, v in out["timing"].items():
        if "per_trial_ms" in v:
            print(c, v["gpu"], " ".join(f"{m}={x:.2f}" for m, x in v["per_trial_ms"].items()),
                  f"| preproc {v['preproc_per_trial_ms']:.2f} ms/trial, EA {v['ea_per_batch_ms']:.2f} ms/batch")
        else:
            print(c, "ITI", round(v["iti_median_s"], 2), "s; wait B=8", round(v["batch_wait_s"]["8"]["mean"], 1),
                  "s, B=32", round(v["batch_wait_s"]["32"]["mean"], 1), "s (mean)")


if __name__ == "__main__":
    main()
