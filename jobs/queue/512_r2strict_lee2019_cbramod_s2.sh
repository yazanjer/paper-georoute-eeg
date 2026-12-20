#!/usr/bin/env bash
# REVISION 2 (IJIES 20267270, Reviewer 3): strict prediction-before-update re-run.
# Same source model is evaluated under --order strict (pre-registered order) and --order batch
# (code path of the original benchmark), with per-trial predictions and stream-order metadata.
# Transductive SHOT-IM / RCTTA offline are not affected by the order and are not re-run here.
# worker: L8
set -e
cd "$(dirname "$0")/../.."
export OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 NUMEXPR_NUM_THREADS=8
bash scripts/setup_env.sh
# CBraMod weights: the Hugging Face download hung on two pods (L6, L7), so the identical file
# (sha256 a939ace9..., HF revision f97752d) is taken from a private mirror and the Hub is used offline.
C=$HOME/.cache/huggingface/hub/models--braindecode--cbramod-pretrained; R=f97752d786867c45e8da6a18c22d2ed542592b6e
mkdir -p "$C/snapshots/$R" "$C/refs"; echo -n $R > "$C/refs/main"
for f in model.safetensors config.json; do
  curl -fsSL -H "Authorization: Bearer $GITHUB_TOKEN" -H "Accept: application/vnd.github.raw" \
    "https://api.github.com/repos/yazanjer/cbramod-weights-mirror/contents/$f" -o "$C/snapshots/$R/$f"
done
( cd "$C/snapshots/$R" && echo "a939ace9aa1e229f08391ad8bb2d197b507ae2c519a50addf087f0151b2df5c3  model.safetensors" | sha256sum -c - )
export HF_HUB_OFFLINE=1
M=source,t3a,lame,tent,tent@1e-4,rctta,rctta+t3a,geo_src
for O in strict batch; do
  python scripts/run_tta.py --dataset lee2019_mi --seed 2 --cv kfold:6 --backbone cbramod --methods $M \
    --order $O --tag _$O --save-preds 1 --out "$RESULTS_DIR"
done
# secure the trained source models of this cell on the revision-2 Zenodo DRAFT (never published here)
bash scripts/r2_upload_ckpt.sh "lee2019_mi_cbramod_s2_" "$RESULTS_DIR"
