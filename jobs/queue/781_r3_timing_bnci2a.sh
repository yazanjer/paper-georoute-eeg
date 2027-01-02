#!/usr/bin/env bash
# REVISION 3 (IJIES 20268964): compute for B=32 and B=1 (strict order, fp32, CUDA-synchronised, 3 repeats), preprocessing and alignment cost, feedback latency and warm-up recording time
# worker: A
set -e
cd "$(dirname "$0")/../.."
source scripts/r3_job_env.sh
bash scripts/r3_fetch_ckpt.sh bnci2014_001_cbramod_s0 results/500_r2strict_bnci2a_cbramod_s0
bash scripts/r3_fetch_ckpt.sh bnci2014_001_eegnet_s0 results/505_r2strict_bnci2a_eegnet_s0
for B in cbramod eegnet; do for BS in 32 1; do
  python scripts/run_tta.py --dataset bnci2014_001 --cv loso --seed 0 --fold-ids 0,1,2 --backbone $B --order strict --bs $BS --tag _timing_bs${BS}_strict --methods source,t3a,lame,tent,tent@1e-4,shot_past,shot_im,rctta,rctta+t3a,geo_src,ttime --timing 1 --timing-repeats 3 --out "$RESULTS_DIR"
done; done
python scripts/stream_latency.py bnci2014_001 "$RESULTS_DIR/latency_bnci2014_001.json" 
