#!/usr/bin/env bash
# REVISION 2 (IJIES 20267270): protocol-order (--order strict) re-run of revision-1 job 407.
# Retry of job 607 (mirror download failed with a transient HTTP/2 error).
# Retry of job 650 (its pod stopped at the time limit before the job finished).
# Original: BCI IV-2a seed 2, CBraMod matched full fine-tuning (re-queued: the first queue overwrote names)
# worker: T2
set -e
cd "$(dirname "$0")/../.."
export OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 NUMEXPR_NUM_THREADS=8
bash scripts/setup_env.sh
# CBraMod weights: the Hugging Face download hung on two pods (L6, L7), so the identical file
# (sha256 a939ace9..., HF revision f97752d) is taken from a private mirror and the Hub is used offline.
C=$HOME/.cache/huggingface/hub/models--braindecode--cbramod-pretrained; R=f97752d786867c45e8da6a18c22d2ed542592b6e
mkdir -p "$C/snapshots/$R" "$C/refs"; echo -n $R > "$C/refs/main"
for f in model.safetensors config.json; do
  [ -s "$C/snapshots/$R/$f" ] && [ "$f" = config.json ] && continue
  curl -fsSL --retry 6 --retry-delay 10 --retry-all-errors --http1.1 -H "Authorization: Bearer $GITHUB_TOKEN" -H "Accept: application/vnd.github.raw" \
    "https://api.github.com/repos/yazanjer/cbramod-weights-mirror/contents/$f" -o "$C/snapshots/$R/$f"
done
( cd "$C/snapshots/$R" && echo "a939ace9aa1e229f08391ad8bb2d197b507ae2c519a50addf087f0151b2df5c3  model.safetensors" | sha256sum -c - )
export HF_HUB_OFFLINE=1
export ORDER=strict
bash scripts/run_revision.sh bnci2014_001 loso 2 fullft
