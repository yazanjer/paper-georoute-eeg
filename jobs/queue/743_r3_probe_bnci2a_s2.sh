#!/usr/bin/env bash
# REVISION 3 (IJIES 20268964): alternative recipe: linear probing of the frozen pretrained CBraMod
# worker: B
set -e
cd "$(dirname "$0")/../.."
source scripts/r3_job_env.sh
python scripts/run_tta.py --dataset bnci2014_001 --cv loso --seed 2 --order strict --save-preds 1 --out "$RESULTS_DIR" --backbone cbramod --variant probe --methods source,t3a,lame --tag _probe_strict --ckpt-dir /workspace/ckpt_r3
GEOROUTE_CKPT=/workspace/ckpt_r3 bash scripts/r2_upload_ckpt.sh "bnci2014_001_cbramod_probe_s2_" "$RESULTS_DIR"
