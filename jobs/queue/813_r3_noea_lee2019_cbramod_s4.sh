#!/usr/bin/env bash
# REVISION 3 (IJIES 20268964): alignment control: source model and stream without Euclidean alignment
# worker: hold_L4   (deferred: runs only if the budget allows)
set -e
cd "$(dirname "$0")/../.."
source scripts/r3_job_env.sh
python scripts/run_tta.py --dataset lee2019_mi --cv kfold:6 --seed 4 --order strict --save-preds 1 --out "$RESULTS_DIR" --backbone cbramod --variant lora --no-ea 1 --methods source,t3a,lame --tag _noea_strict --ckpt-dir /workspace/ckpt_r3
GEOROUTE_CKPT=/workspace/ckpt_r3 bash scripts/r2_upload_ckpt.sh "lee2019_mi_cbramod_noea_s4_" "$RESULTS_DIR"
