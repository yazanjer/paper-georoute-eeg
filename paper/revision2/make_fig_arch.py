"""System-architecture figure of the benchmark (main text, revision 2): data, source training, target stream with
prediction before update, transductive branch and evaluation. Run:  python paper/revision2/make_fig_arch.py [outdir]"""
import os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join("paper", "revision2", "figures")
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
                     "font.size": 6.1, "mathtext.fontset": "stix"})
W, H = 17.0, 7.4  # cm
fig = plt.figure(figsize=(W / 2.54, H / 2.54))
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
GREY, BLUE, ORANGE, GREEN, INK = "#eeeeea", "#dde9f7", "#fbe3d6", "#e3f1e0", "#222222"


def box(x, y, w, h, text, fc="white", bold_first=True, ec="#555555"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12", fc=fc, ec=ec, lw=0.6))
    lines = text.split("\n")
    s = "\n".join(lines)
    if bold_first:
        ax.text(x + w / 2, y + h - 0.22, lines[0], ha="center", va="top", fontweight="bold", color=INK)
        ax.text(x + w / 2, y + h - 0.62, "\n".join(lines[1:]), ha="center", va="top", color=INK, linespacing=1.25)
    else:
        ax.text(x + w / 2, y + h / 2, s, ha="center", va="center", color=INK, linespacing=1.25)


def arrow(x0, y0, x1, y1, txt=None, style="-|>", dy=0.15, ls="-"):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle=style, mutation_scale=7, lw=0.7, color="#444444",
                                 linestyle=ls))
    if txt:
        ax.text((x0 + x1) / 2, (y0 + y1) / 2 + dy, txt, ha="center", va="bottom", fontsize=6.5, style="italic",
                color="#444444")


def label(x, y, t):
    ax.text(x, y, t, ha="left", va="bottom", fontsize=6.4, style="italic", color="#555555")


# column 1: data and preprocessing
label(0.2, 6.95, "(a) Data")
box(0.2, 4.55, 3.3, 2.25, "Datasets (MOABB)\nBCI IV-2a: 9 subjects, 4 classes,\n22 channels, 2 sessions\nLee2019-MI: 54 subjects,\n2 classes, 62 channels, 2 sessions", fc=GREY)
box(0.2, 2.35, 3.3, 1.9, "Preprocessing\n0.5–45 Hz band-pass,\nresampling to 200 Hz,\n0–4 s after the cue (800 samples)", fc=GREY)
box(0.2, 0.25, 3.3, 1.8, "Subject-wise split\nleave-one-subject-out (BCI IV-2a),\n6-fold by subject (Lee2019-MI);\n5 seeds per cell", fc=GREY)
arrow(1.85, 4.55, 1.85, 4.25); arrow(1.85, 2.35, 1.85, 2.05)

# column 2: source training
label(3.9, 6.95, "(b) Source training (source labels only)")
box(3.9, 5.05, 3.7, 1.75, "Per-subject Euclidean alignment\n$\\tilde X = R^{-1/2} X$, $R$ = mean covariance\nof the subject's trials (Eq. 1)", fc=BLUE)
box(3.9, 2.35, 1.75, 2.4, "CBraMod-LoRA\nfrozen pretrained\nencoder, rank-8\nLoRA, 2-layer\nhead (≤30 ep.)", fc=BLUE)
box(5.85, 2.35, 1.75, 2.4, "EEGNet\n≈3 k parameters,\ntrained from\nscratch\n(≤100 ep.)", fc=ORANGE)
box(3.9, 0.25, 3.7, 1.8, "Source model $f_\\theta$\nAdamW, early stopping on a 10 %\nvalidation split; checkpoint archived", fc="white")
arrow(5.75, 5.05, 4.78, 4.75); arrow(5.75, 5.05, 6.72, 4.75)
arrow(4.78, 2.35, 5.3, 2.05); arrow(6.72, 2.35, 6.2, 2.05)
arrow(1.85 + 1.65, 1.15, 3.9, 1.15)

# column 3: target stream (Algorithm 1 and 2)
label(8.0, 6.95, "(c) Unlabelled target stream (Alg. 1, 2)")
box(8.0, 5.55, 2.1, 1.25, "Session 1\nwarm-up, not scored", fc=GREY)
box(10.3, 5.55, 2.4, 1.25, "Last session\nscored, chronological", fc=GREY)
arrow(10.1, 6.17, 10.3, 6.17)
box(8.0, 3.85, 4.7, 1.4, "Batch $b$ of 32 trials, in recording order\naligned with the reference of earlier trials only", fc="white")
box(8.0, 2.1, 2.25, 1.45, "1. Predict\nsource, T3A, LAME,\nTent, RCTTA, MDM-RC,\nstate before batch $b$", fc=GREEN)
box(10.45, 2.1, 2.25, 1.45, "2. Store\npredictions of the\nscored trials of $b$", fc=GREEN)
box(8.0, 0.25, 4.7, 1.55, "3. Update after the prediction\nT3A supports, LAME window, Tent step,\nRCTTA prototypes, EA reference; next batch", fc=GREEN)
arrow(9.15, 5.55, 9.15, 5.25); arrow(11.5, 5.55, 11.5, 5.25)
arrow(9.12, 3.85, 9.12, 3.55); arrow(10.25, 2.82, 10.45, 2.82)
arrow(11.57, 2.1, 11.57, 1.8)
arrow(7.6, 1.6, 8.0, 2.5)
ax.text(7.62, 2.0, "$f_\\theta$", fontsize=6.5, color="#444444", ha="right")

# column 4: transductive reference and evaluation
label(13.1, 6.95, "(d) Reference and evaluation")
box(13.1, 4.3, 3.7, 2.5, "Transductive (T), reference only\nSHOT-IM and RCTTA offline adapt\non both whole sessions, then\nre-predict the scored session;\nSHOT-IM-W: warm-up session only", fc=ORANGE)
box(13.1, 0.25, 3.7, 3.75, "Evaluation (scored session)\naccuracy per subject and seed;\nΔ vs the same backbone's source\nmodel, 95 % bootstrap CI, W/T/L;\nWilcoxon + Holm per dataset and\nbackbone; failure rate (runs below\nsource) with subject resampling;\nH1–H4 fixed in advance", fc="white")
arrow(12.7, 2.82, 13.1, 2.82)
arrow(14.95, 4.3, 14.95, 4.0)
arrow(12.7, 6.17, 13.1, 6.0, ls="--")

for ext in ("png", "pdf"):
    fig.savefig(os.path.join(OUT, f"fig_arch.{ext}"), dpi=600)
print("fig_arch written")
