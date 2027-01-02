#!/usr/bin/env bash
# REVISION 3 (IJIES 20268964): nested source-subject validation: pseudo-target streams from held-out source subjects, for method and learning-rate selection
# worker: B
set -e
cd "$(dirname "$0")/../.."
source scripts/r3_job_env.sh
python scripts/run_tta.py --dataset bnci2014_001 --cv loso --seed 1 --order strict --save-preds 1 --out "$RESULTS_DIR" --backbone cbramod --variant lora --inner-val 1 --bs 32 --methods source,t3a,lame,tent,tent@1e-4,shot_past,shot_past@1e-5,shot_im,shot_im@1e-5,ttime,ttime@1e-4,ttime@1e-5 --tag _inner_strict --ckpt-dir /workspace/ckpt_r3
GEOROUTE_CKPT=/workspace/ckpt_r3 bash scripts/r2_upload_ckpt.sh "bnci2014_001_cbramod_inner_s1_" "$RESULTS_DIR"
