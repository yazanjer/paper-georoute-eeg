#!/usr/bin/env bash
# REVISION 3 (IJIES 20268964): T-TIME (EEG-specific online TTA) on the archived source models of job 512, B=32 and B=1
# worker: L3
set -e
cd "$(dirname "$0")/../.."
source scripts/r3_job_env.sh
bash scripts/r3_fetch_ckpt.sh lee2019_mi_cbramod_s2 results/512_r2strict_lee2019_cbramod_s2
python scripts/run_tta.py --dataset lee2019_mi --cv kfold:6 --seed 2 --order strict --save-preds 1 --out "$RESULTS_DIR" --backbone cbramod --bs 32 --methods source,ttime,ttime@1e-4 --tag _ttime_strict
python scripts/run_tta.py --dataset lee2019_mi --cv kfold:6 --seed 2 --order strict --save-preds 1 --out "$RESULTS_DIR" --backbone cbramod --bs 1 --methods source,ttime,ttime@1e-4 --tag _ttime_bs1_strict
