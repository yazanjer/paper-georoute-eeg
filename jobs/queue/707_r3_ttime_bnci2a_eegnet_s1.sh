#!/usr/bin/env bash
# REVISION 3 (IJIES 20268964): T-TIME (EEG-specific online TTA) on the archived source models of job 506, B=32 and B=1
# worker: A
set -e
cd "$(dirname "$0")/../.."
source scripts/r3_job_env.sh
bash scripts/r3_fetch_ckpt.sh bnci2014_001_eegnet_s1 results/506_r2strict_bnci2a_eegnet_s1
python scripts/run_tta.py --dataset bnci2014_001 --cv loso --seed 1 --order strict --save-preds 1 --out "$RESULTS_DIR" --backbone eegnet --bs 32 --methods source,ttime,ttime@1e-4 --tag _ttime_strict
python scripts/run_tta.py --dataset bnci2014_001 --cv loso --seed 1 --order strict --save-preds 1 --out "$RESULTS_DIR" --backbone eegnet --bs 1 --methods source,ttime,ttime@1e-4 --tag _ttime_bs1_strict
