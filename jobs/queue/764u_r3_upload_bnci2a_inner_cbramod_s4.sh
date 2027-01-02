#!/usr/bin/env bash
# REVISION 3: retry the Zenodo upload of job 765 (its run finished; the upload got Zenodo error 500). Checkpoints are still on this pod's disk.
# worker: A
set -e
cd "$(dirname "$0")/../.."
source scripts/r3_job_env.sh
ls /workspace/ckpt_r3 | grep -F "bnci2014_001_cbramod_inner_s4_" | head -3
GEOROUTE_CKPT=/workspace/ckpt_r3 bash scripts/r2_upload_ckpt.sh "bnci2014_001_cbramod_inner_s4_" "$RESULTS_DIR"
