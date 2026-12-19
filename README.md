# EEG foundation models vs compact decoders under test-time adaptation

Code, pre-registered protocol and all results for the paper
**"EEG Foundation Models vs Compact Decoders under Test-Time Adaptation: A Pre-Registered Cross-Subject Motor-Imagery Benchmark"** (Y. Aljeroudi, 2026).

Archive: Zenodo, DOI [10.5281/zenodo.22965131](https://doi.org/10.5281/zenodo.22965131) (published 2026-10-15, open access, version 1.1.0; metadata in `.zenodo.json`). The record holds a snapshot of this repository and the trained seed-0 source models for every fold, dataset and backbone (see [`MODELS.md`](MODELS.md)).

## What is benchmarked

| | |
|---|---|
| Datasets | BCI Competition IV-2a (BNCI2014-001, 9 subjects, 4 classes, LOSO) and Lee2019-MI (54 subjects, 2 classes, 6-fold) via MOABB |
| Backbones | CBraMod (pretrained, frozen) + rank-8 LoRA + MLP head; EEGNet trained from scratch; both with Euclidean alignment |
| TTA methods | source, T3A, LAME, Tent (lr 1e-3, 1e-4), SHOT-IM (lr 1e-4, 1e-5), geo_src (Riemannian MDM), RCTTA, RCTTA+T3A, RCTTA offline |
| Target stream | session 1 = unscored warm-up, last session = scored, batches of 32, online EA, predict-then-update, no target labels. The original benchmark runs (jobs 100–134, 400–414) used the batch-causal order (`--order batch`); revision-2 runs (jobs 500–519) repeat them with `--order strict`, which follows this row exactly. See [`docs/DEVIATIONS.md`](docs/DEVIATIONS.md). |
| Seeds / stats | 5 seeds; per-subject seed-averaged accuracy; Wilcoxon signed-rank, Holm within (dataset, backbone); runs below source |
| Baselines | CSP+LDA, MDM, TS+LR, EEGNet ±EA, ShallowConvNet, EEG-Conformer, CBraMod linear probe / full fine-tune |
| Rejected methods | GeoRoute (covariance-distance routing of subject LoRA adapters), RCTTA (Riemannian co-training) — see `docs/PRIOR_PILOTS.md` |

The protocol and hypotheses H1–H4 were frozen before any benchmark run: `docs/BENCHMARK_PROTOCOL.md`.

## Headline results (accuracy %, mean over subjects of seed-averaged accuracy)

| | BCI IV-2a CBraMod | BCI IV-2a EEGNet+EA | Lee2019 CBraMod | Lee2019 EEGNet+EA |
|---|---|---|---|---|
| Source | 60.3 | 64.4 | 80.7 | 83.6 |
| T3A | 64.0 | 65.1 | 82.5 | 82.5 |
| Tent, lr 1e-3 | 42.8 | 65.8 | 81.0 | 84.2 |
| SHOT-IM, lr 1e-4 | 49.7 | **68.6** | 76.9 | **85.5** |
| SHOT-IM, lr 1e-5 | 64.2 | 65.8 | 83.4 | 84.2 |
| RCTTA + T3A | 64.4 | 65.7 | 82.5 | 82.2 |

Full tables, statistics and figures are in the accompanying manuscript; `scripts/aggregate.py` recomputes them from `results/`.

## Layout

```
src/georoute/        data loading (MOABB), geometry (EA, Riemannian), LoRA, models, training, TTA, RCTTA
scripts/run_tta.py         online TTA benchmark (all methods, one backbone, one seed)
scripts/run_baselines.py   source-model baselines
scripts/run_georoute.py    GeoRoute (stage 1/2 adapters + routing and controls)
scripts/aggregate.py       summaries and paired statistics
scripts/zenodo_deposit.py  Zenodo draft deposition (create / upload / delete; never publishes)
scripts/release_assets.py  stage trained checkpoints on a GitHub release before Zenodo
paper/                     scripts regenerating every manuscript figure from results/ (see paper/README.md)
MODELS.md                  trained seed-0 model archives on Zenodo, checksums, how to load them
jobs/queue/*.sh            every job exactly as run (one file = one job)
results/<job>/             per-subject JSON results, logs, commit hash, start/finish times
runner/agent.sh            pull-based GPU worker used on RunPod
```

## Seed-0 re-run: convergence curves and trained models

Jobs `300`, `301`, `303` and `305`–`309` re-ran seed 0 of every cell with the frozen settings and `--save-preds 1`, logging
per-epoch training/validation loss and every per-trial prediction (used for the convergence figures). The re-run reproduces
the original seed-0 source accuracy to within 0.9 points. Jobs `302` and `304` were aborted because their pods' CPUs were
~50x slower and were replaced by `305`–`309`; their partial files are kept and marked `ABORTED.txt`. Jobs `310`–`319` exported
the trained checkpoints and job `320` deposited them on Zenodo.

## Reproducing

```bash
pip install -r requirements.txt
# e.g. BCI IV-2a, CBraMod, seed 0, frozen method set
python scripts/run_tta.py --dataset bnci2014_001 --backbone cbramod --seed 0 --cv loso --methods bench --out results/local
# Lee2019, EEGNet, seed 3
python scripts/run_tta.py --dataset lee2019_mi --backbone eegnet --seed 3 --cv kfold:6 --methods bench --out results/local
python scripts/aggregate.py
```

Each job in `jobs/queue/` lists the exact command, and each `results/<job>/commit` records the git commit that produced it.
Trained weights are not distributed; source models are re-trained by the scripts above (30 epochs for CBraMod-LoRA, 100 for EEGNet).

## Execution on RunPod

A pod started from the `georoute-agent` template clones this repository with the RunPod secret `github_token` and runs `runner/agent.sh`, which polls `main`, runs every `jobs/queue/<name>.sh` that has no `results/<name>/status` (optionally pinned with `# worker: X`), and pushes results back.

## License

MIT (code). Datasets are subject to their original licences (BNCI Horizon 2020; GigaScience OpenBMI).
