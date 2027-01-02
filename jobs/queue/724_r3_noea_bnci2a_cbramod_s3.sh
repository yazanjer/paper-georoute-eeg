#!/usr/bin/env bash
# REVISION 3 (IJIES 20268964): alignment control: source model and stream without Euclidean alignment
# worker: B
set -e
cd "$(dirname "$0")/../.."
source scripts/r3_job_env.sh
python scripts/run_tta.py --dataset bnci2014_001 --cv loso --seed 3 --order strict --save-preds 1 --out "$RESULTS_DIR" --backbone cbramod --variant lora --no-ea 1 --methods source,t3a,lame --tag _noea_strict --ckpt-dir /workspace/ckpt_r3
GEOROUTE_CKPT=/workspace/ckpt_r3 bash scripts/r2_upload_ckpt.sh "bnci2014_001_cbramod_noea_s3_" "$RESULTS_DIR"
