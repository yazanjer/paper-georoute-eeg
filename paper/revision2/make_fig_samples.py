"""Data-sample figure: one real trial per class from each dataset (subject 1, first session, first trial of
each class), channels C3, Cz and C4, loaded exactly as in the benchmark (MOABB MotorImagery paradigm,
0.5-45 Hz, 200 Hz, 0-4 s after the cue) and band-passed to 8-30 Hz for display only.
Run from the repository root:  python paper/revision2/make_fig_samples.py [outdir]"""
import os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.signal import butter, sosfiltfilt

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join("paper", "revision2", "figures")
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
                     "font.size": 8, "axes.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False})
CH = ["C3", "Cz", "C4"]
COL = {"C3": "#2a78d6", "Cz": "#444444", "C4": "#e8663a"}
NICE = {"left_hand": "Left hand", "right_hand": "Right hand", "feet": "Feet", "tongue": "Tongue"}


def trials(name, cls_name, n_classes):
    import moabb.datasets as mds
    from moabb.paradigms import MotorImagery
    ds = getattr(mds, cls_name)()
    par = MotorImagery(n_classes=n_classes, fmin=0.5, fmax=45.0, tmin=0.0, tmax=4.0, resample=200)
    ep, y, meta = par.get_data(dataset=ds, subjects=[1], return_epochs=True)
    X = ep.get_data(copy=True)
    if np.median(X.std(axis=-1)) < 1e-2:
        X = X * 1e6
    idx = [ep.ch_names.index(c) for c in CH]
    s1 = meta["session"].astype(str).values == sorted(set(meta["session"].astype(str)))[0]
    sos = butter(4, [8, 30], btype="band", fs=200, output="sos")
    out = []
    for c in sorted(set(y)):
        i = np.where((y == c) & s1)[0][0]
        out.append((c, sosfiltfilt(sos, X[i][idx][:, :800], axis=-1)))
    return out


rows = [("BCI IV-2a, subject 1", trials("bnci", "BNCI2014_001", 4)),
        ("Lee2019-MI, subject 1", trials("lee", "Lee2019_MI", 2))]
fig, axes = plt.subplots(2, 4, figsize=(17.0 / 2.54, 6.4 / 2.54), sharex=True)
t = np.arange(800) / 200
for r, (title, tr) in enumerate(rows):
    for k in range(4):
        ax = axes[r, k]
        if k >= len(tr):
            ax.axis("off"); continue
        c, x = tr[k]
        off = 3.5 * np.abs(x).max()
        for j, ch in enumerate(CH):
            ax.plot(t, x[j] - j * off, color=COL[ch], lw=0.5)
        ax.set_yticks([-j * off for j in range(3)]); ax.set_yticklabels(CH)
        ax.set_title(f"{title.split(',')[0]}: {NICE.get(c, c)}", fontsize=8, loc="left")
        ax.text(1.0, 1.0, f"peak {off / 3.5:.0f} µV", transform=ax.transAxes, ha="right", va="bottom", fontsize=6, color="#666666")
        if r == 1 or (r == 0 and k >= len(rows[1][1])):
            ax.set_xlabel("Time after cue (s)"); ax.tick_params(labelbottom=True)
        ax.tick_params(length=2, width=0.5)
fig.tight_layout(w_pad=0.6, h_pad=0.8)
for ext in ("png", "pdf"):
    fig.savefig(os.path.join(OUT, f"fig_samples.{ext}"), dpi=600)
print("fig_samples written to", OUT)
