"""Revision 3 analyses from EXISTING per-trial results (no new training).

1. Matched-checkpoint information-access table: every row of a (dataset, backbone) cell uses the SAME source
   models (jobs 600-656, --order strict, B=32, full warm-up session, "c1" runs): source, online methods,
   SHOT-IM-W (adapted on the unscored warm-up session only) and transductive SHOT-IM (adapted on the scored
   session), each at both pre-specified learning rates. Paired contrasts with 95 % bootstrap CI, W/T/L, Wilcoxon p.
2. Equivalence / non-inferiority against the pre-specified 1.5 pp margin (two one-sided tests via the 90 % CI).
3. Per-user reliability: per-subject SD across seeds, share of subjects whose seed-mean gain is negative,
   cold-start and cross-session spread.
Output: paper/revision3/matched.json and tables on stdout.
Run:  python scripts/revision3_stats.py
"""
from __future__ import annotations
import collections, glob, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from revision_stats import boot_mean_ci, wil, wtl, holm  # noqa: E402

RES = os.path.join(os.path.dirname(__file__), "..", "results")
CELLS = {("bci", "lora"): "60[0-4]_*/bnci*_cbramod_c1_strict.json",
         ("bci", "fullft"): "6[05]*/bnci*_cbramod_fullft_c1_strict.json",
         ("bci", "eegnet"): "60[0-4]_*/bnci*_eegnet_c1_strict.json",
         ("lee", "lora"): "6[15]*/lee*_cbramod_c1_strict.json",
         ("lee", "fullft"): "6[35]*/lee*_cbramod_fullft_c1_strict.json",
         ("lee", "eegnet"): "62*/lee*_eegnet_c1_strict.json"}
ONLINE = ["t3a", "lame", "tent", "tent@1e-4"]
WARM = ["shot_past", "shot_past@1e-5"]          # SHOT-IM-W
TRANS = ["shot_im", "shot_im@1e-5"]             # SHOT-IM (T)
LRS = {"shot_past": "1e-4", "shot_past@1e-5": "1e-5", "shot_im": "1e-4", "shot_im@1e-5": "1e-5"}
MARGIN = 1.5


def load(pat):
    acc = collections.defaultdict(dict)
    seen = set()   # as revision_new_stats.py: the first job directory holding a file name wins (retries)
    for f in sorted(glob.glob(os.path.join(RES, pat))):
        if os.path.basename(f) in seen:
            continue
        seen.add(os.path.basename(f))
        j = json.load(open(f))
        for m, v in j["methods"].items():
            acc[m][(int(j["target"]), int(j["seed"]))] = 100 * float(v["acc"])
    return acc


def smean(d):
    subs = sorted({s for s, _ in d})
    return np.array([np.mean([v for (s, _), v in d.items() if s == q]) for q in subs])


def pair(a, b):
    keys = sorted(set(a) & set(b)); subs = sorted({s for s, _ in keys})
    d = np.array([np.mean([a[k] - b[k] for k in keys if k[0] == s]) for s in subs])
    ci90 = boot_mean_ci(d) if False else None
    rng = np.random.default_rng(0)
    bs = np.array([d[rng.integers(0, len(d), len(d))].mean() for _ in range(10000)])
    lo90, hi90 = np.percentile(bs, [5, 95])
    return {"diff": float(d.mean()), "ci": [float(x) for x in boot_mean_ci(d)], "ci90": [float(lo90), float(hi90)],
            "W/T/L": wtl(d), "p": float(wil(d)), "n_subjects": len(subs), "seeds": sorted({k for _, k in keys}),
            "equivalent_1.5": bool(lo90 > -MARGIN and hi90 < MARGIN),
            "noninferior_1.5": bool(lo90 > -MARGIN)}


def reliability(acc, m):
    """Per-user spread of the gain of method m over source."""
    keys = sorted(set(acc[m]) & set(acc["source"])); subs = sorted({s for s, _ in keys})
    g = {s: np.array([acc[m][k] - acc["source"][k] for k in keys if k[0] == s]) for s in subs}
    gm = np.array([g[s].mean() for s in subs]); sd = np.array([g[s].std(ddof=1) for s in subs if len(g[s]) > 1])
    allg = np.concatenate(list(g.values()))
    return {"subject_gain_p10_p50_p90": [float(x) for x in np.percentile(gm, [10, 50, 90])],
            "share_subjects_negative": float((gm < 0).mean()),
            "share_runs_negative": float((allg < 0).mean()), "share_runs_le_-5": float((allg <= -5).mean()),
            "median_seed_sd_of_gain": float(np.median(sd)) if len(sd) else None,
            "seed_sign_agreement": float(np.mean([np.all(g[s] >= 0) or np.all(g[s] <= 0) for s in subs]))}


def main():
    out = {}
    for (ds, bb), pat in CELLS.items():
        acc = load(pat)
        cell = {"means": {m: float(smean(v).mean()) for m, v in acc.items()},
                "seeds": sorted({k for _, k in acc["source"]}), "n_subjects": len(smean(acc["source"]))}
        con = {}
        for m in ONLINE + WARM + TRANS:
            con[f"{m}-source"] = pair(acc[m], acc["source"])
        for w, t in zip(WARM, TRANS):                  # matched increment of seeing the scored session
            con[f"{t}-{w}"] = pair(acc[t], acc[w])
        best_on = max(ONLINE + WARM, key=lambda m: cell["means"][m])
        best_tr = max(TRANS, key=lambda m: cell["means"][m])
        cell["best_online"], cell["best_trans"] = best_on, best_tr
        con["best_trans-best_online"] = pair(acc[best_tr], acc[best_on])
        fam = [k for k in con if k.endswith("-source")]          # one Holm family per cell
        for k, ph in zip(fam, holm([con[k]["p"] for k in fam])):
            con[k]["p_holm"] = float(ph)
        cell["contrasts"] = con
        cell["reliability"] = {m: reliability(acc, m) for m in ONLINE + WARM + TRANS}
        out[f"{ds}|{bb}"] = cell
        print(f"\n== {ds} {bb}  seeds={cell['seeds']}  n={cell['n_subjects']}")
        print("  means:", {m: round(v, 1) for m, v in cell["means"].items()})
        for k, c in con.items():
            print(f"  {k:28s} {c['diff']:+5.1f} [{c['ci'][0]:+.1f},{c['ci'][1]:+.1f}] 90%[{c['ci90'][0]:+.1f},{c['ci90'][1]:+.1f}]"
                  f" W/T/L {c['W/T/L']} p={c['p']:.2g} holm={c.get('p_holm', float('nan')):.2g} eq={c['equivalent_1.5']}")
    # backbone contrasts on matched seeds (different source models, same stream)
    bbc = {}
    for ds in ("bci", "lee"):
        A = {bb: load(CELLS[(ds, bb)]) for bb in ("lora", "fullft", "eegnet")}
        for other in ("lora", "fullft"):
            for m in ["source"] + ONLINE + WARM + TRANS:
                bbc[f"{ds}|eegnet-{other}|{m}"] = pair(A["eegnet"][m], A[other][m])
    out["backbone_contrasts"] = bbc
    for k, c in bbc.items():
        if k.endswith("|source") or "shot" in k:
            print(f"  {k:36s} {c['diff']:+5.1f} [{c['ci'][0]:+.1f},{c['ci'][1]:+.1f}] 90%[{c['ci90'][0]:+.1f},{c['ci90'][1]:+.1f}] p={c['p']:.2g} eq={c['equivalent_1.5']}")
    os.makedirs(os.path.join(RES, "..", "paper", "revision3"), exist_ok=True)
    json.dump(out, open(os.path.join(RES, "..", "paper", "revision3", "matched.json"), "w"), indent=1)


if __name__ == "__main__":
    main()


# ---------------------------------------------------------------- additions
def valsubj_per_seed():
    """Source accuracy per seed: trial-level vs subject-level validation split (same seeds, same stream)."""
    pats = {("bci", "lora"): ("60[0-4]_*/bnci*_cbramod_c1_strict.json", "60[0-4]_*/bnci*_cbramod_valsubj_c1_strict.json"),
            ("bci", "eegnet"): ("60[0-4]_*/bnci*_eegnet_c1_strict.json", "60[0-4]_*/bnci*_eegnet_valsubj_c1_strict.json"),
            ("lee", "lora"): ("6[15]*/lee*_cbramod_c1_strict.json", "64*/lee*_cbramod_valsubj_c1_strict.json"),
            ("lee", "eegnet"): ("62*/lee*_eegnet_c1_strict.json", "64*/lee*_eegnet_valsubj_c1_strict.json")}
    out = {}
    for (ds, bb), (pt, pv) in pats.items():
        t, v = load(pt)["source"], load(pv)["source"]
        seeds = sorted({k for _, k in v})
        row = {}
        for s in seeds:
            ts = {k: x for k, x in t.items() if k[1] == s}; vs = {k: x for k, x in v.items() if k[1] == s}
            row[s] = {"trial_split": float(smean(ts).mean()), "subject_split": float(smean(vs).mean()),
                      "diff": pair(vs, ts)}
        row["all"] = pair(v, {k: x for k, x in t.items() if k[1] in seeds})
        out[f"{ds}|{bb}"] = row
        print(f"valsubj {ds} {bb}: " + "; ".join(f"s{s} {row[s]['trial_split']:.1f}->{row[s]['subject_split']:.1f}" for s in seeds)
              + f"; pooled {row['all']['diff']:+.1f} [{row['all']['ci'][0]:+.1f},{row['all']['ci'][1]:+.1f}]")
    return out


def georoute_variants():
    """Every GeoRoute variant against its matched geometry-free control (merge -> shared-only adapter,
    output ensemble -> uniform ensemble), paired over subjects on matched seeds."""
    from revision_stats import load_geo, geo_contrast
    g = load_geo(); out = {}
    for ds in ("bci", "lee"):
        ms = sorted({m for (d, m) in g if d == ds and m.startswith("georoute") and m != "georoute+t3a"})
        rows = {}
        for m in ms:
            c = "uniform_ens" if m.startswith("georoute_ens") else "shared_only"
            x = geo_contrast(g, ds, m, c)
            rows[m] = {"control": c, "diff": float(x["diff"]), "ci": [float(y) for y in x["ci"]],
                       "W/T/L": x["W/T/L"], "p": float(x["p"]), "seeds": x["seeds"]}
        ps = holm([r["p"] for r in rows.values()])
        for r, ph in zip(rows.values(), ps):
            r["p_holm"] = float(ph)
        out[ds] = rows
        d = [r["diff"] for r in rows.values()]
        print(f"georoute variants {ds}: n={len(rows)} range {min(d):+.2f}..{max(d):+.2f}; "
              f"max upper CI {max(r['ci'][1] for r in rows.values()):+.2f}; min Holm p {min(ps):.2g}")
    return out


if __name__ == "__main__" and os.environ.get("R3_EXTRA", "1") == "1":
    p = os.path.join(RES, "..", "paper", "revision3", "matched.json")
    o = json.load(open(p))
    o["valsubj_per_seed"] = valsubj_per_seed()
    o["georoute_variants"] = georoute_variants()
    json.dump(o, open(p, "w"), indent=1)


def timing_summary():
    """Hardware, memory and cost per method from the timing jobs 490/491 (B=32, fp32, CUDA-synchronised)."""
    out = {}
    for f in sorted(glob.glob(os.path.join(RES, "49[01]_rev_timing_*", "*_timing.json"))):
        j = json.load(open(f)); t = j["timing"]
        ds = "bci" if j["dataset"].startswith("bnci") else "lee"
        cell = out.setdefault(f"{ds}|{j['backbone']}", {"gpu": t["gpu"], "cpu": t["cpu"], "bs": t["bs"],
                                                          "n_trials": [], "methods": collections.defaultdict(list)})
        cell["n_trials"].append(t["n_trials"])
        for m, v in t["methods"].items():
            cell["methods"][m].append((np.median(v["total_s"]), v["peak_gpu_mem_mb"],
                                       np.median(v["per_batch_ms"]) if v["per_batch_ms"] else None))
    for k, c in out.items():
        c["methods"] = {m: {"total_s_median": float(np.median([x[0] for x in v])),
                            "peak_gpu_mem_mb": float(max(x[1] for x in v)),
                            "per_batch_ms_median": (float(np.median([x[2] for x in v])) if v[0][2] is not None else None)}
                        for m, v in c["methods"].items()}
        c["n_trials"] = sorted(set(c["n_trials"]))
        print("timing", k, c["gpu"], {m: (round(v["per_batch_ms_median"] or 0), round(v["total_s_median"], 1), round(v["peak_gpu_mem_mb"]))
                                       for m, v in c["methods"].items()})
    return out


if __name__ == "__main__" and os.environ.get("R3_EXTRA", "1") == "1":
    p = os.path.join(RES, "..", "paper", "revision3", "matched.json")
    o = json.load(open(p)); o["timing"] = timing_summary(); json.dump(o, open(p, "w"), indent=1)


def temporal_blocks(n_blocks=4):
    """Gain over source within consecutive blocks of the scored session (per-trial predictions, identical models)."""
    out = {}
    for (ds, bb), pat in CELLS.items():
        seen, rows = set(), collections.defaultdict(lambda: collections.defaultdict(list))
        for f in sorted(glob.glob(os.path.join(RES, pat))):
            if os.path.basename(f) in seen:
                continue
            seen.add(os.path.basename(f)); j = json.load(open(f))
            y = np.array(j["y_stream"]); sc = np.array(j["stream_meta"]["scored"], bool)
            idx = np.where(sc)[0]; blocks = np.array_split(idx, n_blocks)
            src = np.array(j["preds"]["source"]) == y
            for m, p in j["preds"].items():
                if m == "source":
                    continue
                c = np.array(p) == y
                for b, ib in enumerate(blocks):
                    rows[m][(int(j["target"]), b)].append(100 * (c[ib].mean() - src[ib].mean()))
        cell = {}
        for m, d in rows.items():
            subs = sorted({s for s, _ in d})
            cell[m] = []
            for b in range(n_blocks):
                g = np.array([np.mean(d[(s, b)]) for s in subs])
                cell[m].append({"block": b + 1, "gain": float(g.mean()), "ci": [float(x) for x in boot_mean_ci(g)]})
        out[f"{ds}|{bb}"] = cell
        for m in ("t3a", "shot_past", "shot_past@1e-5", "shot_im"):
            if m in cell:
                print("blocks", ds, bb, m, [f"{x['gain']:+.1f} [{x['ci'][0]:+.1f},{x['ci'][1]:+.1f}]" for x in cell[m]])
    return out


if __name__ == "__main__" and os.environ.get("R3_EXTRA", "1") == "1":
    p = os.path.join(RES, "..", "paper", "revision3", "matched.json")
    o = json.load(open(p)); o["temporal_blocks"] = temporal_blocks(); json.dump(o, open(p, "w"), indent=1)
