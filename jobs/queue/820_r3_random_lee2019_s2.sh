#!/usr/bin/env bash
# REVISION 3 (IJIES 20268964): architecture-matched control: CBraMod from random initialisation, full fine-tuning recipe
# worker: hold_L2   (deferred: runs only if the budget allows)
set -e
cd "$(dirname "$0")/../.."
source scripts/r3_job_env.sh
python scripts/run_tta.py --dataset lee2019_mi --cv kfold:6 --seed 2 --order strict --save-preds 1 --out "$RESULTS_DIR" --backbone cbramod --variant random --methods source,t3a,lame --tag _random_strict --ckpt-dir /workspace/ckpt_r3
GEOROUTE_CKPT=/workspace/ckpt_r3 bash scripts/r2_upload_ckpt.sh "lee2019_mi_cbramod_random_s2_" "$RESULTS_DIR"
