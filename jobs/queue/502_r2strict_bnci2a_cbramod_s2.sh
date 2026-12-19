#!/usr/bin/env bash
# REVISION 2 (IJIES 20267270, Reviewer 3): strict prediction-before-update re-run.
# Same source model is evaluated under --order strict (pre-registered order) and --order batch
# (code path of the original benchmark), with per-trial predictions and stream-order metadata.
# Transductive SHOT-IM / RCTTA offline are not affected by the order and are not re-run here.
# worker: S5
set -e
cd "$(dirname "$0")/../.."
export OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 NUMEXPR_NUM_THREADS=8
bash scripts/setup_env.sh
M=source,t3a,lame,tent,tent@1e-4,rctta,rctta+t3a,geo_src
for O in strict batch; do
  python scripts/run_tta.py --dataset bnci2014_001 --seed 2 --cv loso --backbone cbramod --methods $M \
    --order $O --tag _$O --save-preds 1 --out "$RESULTS_DIR"
done
# secure the trained source models of this cell on the revision-2 Zenodo DRAFT (never published here)
bash scripts/r2_upload_ckpt.sh "bnci2014_001_cbramod_s2_" "$RESULTS_DIR"
