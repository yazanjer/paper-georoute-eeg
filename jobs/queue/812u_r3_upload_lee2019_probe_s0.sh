#!/usr/bin/env bash
# REVISION 3: retry the Zenodo upload of job 805 (its run finished; the upload got Zenodo error 500). Checkpoints are still on this pod's disk.
# worker: L3
set -e
cd "$(dirname "$0")/../.."
source scripts/r3_job_env.sh
ls /workspace/ckpt_r3 | grep -F "lee2019_mi_cbramod_probe_s0_" | head -3
GEOROUTE_CKPT=/workspace/ckpt_r3 bash scripts/r2_upload_ckpt.sh "lee2019_mi_cbramod_probe_s0_" "$RESULTS_DIR"
