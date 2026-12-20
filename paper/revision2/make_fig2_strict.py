"""Fig. 2 of revision 2: failure rates with the online methods in the strict prediction-before-update order.
Same drawing as paper/revision/make_rev_figs.py::fig_below, reading paper/revision2/summary_strict.json.
Run from the repository root:  python paper/revision2/make_fig2_strict.py [summary_strict.json] [outdir]"""
import json, os, sys
sys.argv = [sys.argv[0]] + sys.argv[1:]
SUMMARY = sys.argv[1] if len(sys.argv) > 1 else os.path.join('paper', 'revision2', 'summary_strict.json')
OUTDIR = sys.argv[2] if len(sys.argv) > 2 else os.path.join('paper', 'revision2', 'figures')
sys.argv = [sys.argv[0], OUTDIR]
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'revision'))
import make_rev_figs as F  # noqa: E402
import numpy as np  # noqa: E402
import matplotlib; matplotlib.rcParams['font.serif'] = ['Times New Roman', 'Liberation Serif', 'TeX Gyre Termes', 'DejaVu Serif']
import matplotlib.pyplot as plt  # noqa: E402

MM = [x for x in F.M if x[0] not in ('rctta', 'rctta_offline')]
S = json.load(open(SUMMARY))
fig, axes = plt.subplots(2, 1, figsize=(F.COL, 5.6), sharex=True)
x = np.arange(len(MM)); w = 0.38
for ax, ds in zip(axes, ['bci', 'lee']):
    for j, bb in enumerate(['cbramod', 'eegnet']):
        e = [S[f'{ds}_{bb}'][m] for m, _ in MM]
        v = np.array([100 * q['failure_rate'] for q in e])
        lo = v - np.array([100 * q['failure_rate_ci'][0] for q in e]); hi = np.array([100 * q['failure_rate_ci'][1] for q in e]) - v
        ax.bar(x + (j - 0.5) * w, v, w - 0.04, color=F.C[bb], label=F.NAME[bb], zorder=3)
        ax.errorbar(x + (j - 0.5) * w, v, yerr=[lo, hi], fmt='none', ecolor='#0b0b0b', lw=0.7, capsize=1.5, zorder=4)
    ax.axhline(50, color=F.INK2, lw=0.6, ls=(0, (3, 2)))
    ax.set_ylim(0, 105); ax.set_ylabel('Runs below source (%)')
    ax.set_title(f'{F.DSN[ds]} ({45 if ds == "bci" else 270} runs)', loc='left')
    ax.grid(axis='y', color=F.GRID, lw=0.5)
axes[1].set_xticks(x); axes[1].set_xticklabels([m[1] for m in MM], rotation=45, ha='right')
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc='upper center', ncol=1, bbox_to_anchor=(0.55, 1.07))
fig.tight_layout(rect=(0, 0, 1, 0.93)); F.save(fig, 'fig_below_strict', F.COL)
