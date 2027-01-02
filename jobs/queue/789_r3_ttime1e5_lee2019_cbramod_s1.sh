#!/usr/bin/env bash
# REVISION 3 (IJIES 20268964): T-TIME at the third pre-specified learning rate (1e-5, as for the other CBraMod gradient methods) on the archived source models of job 511, B=32 and B=1
# worker: L2
set -e
cd "$(dirname "$0")/../.."
source scripts/r3_job_env.sh
bash scripts/r3_fetch_ckpt.sh lee2019_mi_cbramod_s1 results/511_r2strict_lee2019_cbramod_s1
python scripts/run_tta.py --dataset lee2019_mi --cv kfold:6 --seed 1 --order strict --save-preds 1 --out "$RESULTS_DIR" --backbone cbramod --bs 32 --methods source,ttime@1e-5 --tag _ttime1e5_strict
python scripts/run_tta.py --dataset lee2019_mi --cv kfold:6 --seed 1 --order strict --save-preds 1 --out "$RESULTS_DIR" --backbone cbramod --bs 1 --methods source,ttime@1e-5 --tag _ttime1e5_bs1_strict
