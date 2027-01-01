#!/usr/bin/env bash
# REVISION 3 (IJIES 20268964): new-version DRAFT of Zenodo record 25554316 for the revision-3 source models (never published)
# worker: A
set -e
cd "$(dirname "$0")/../.."
source scripts/r3_job_env.sh
python -c "import requests" 2>/dev/null || pip install -q requests
R_VERSION=3.0.0 R_NOTE="<p>Version 3.0.0 (revision 3): adds the source models trained for the revision-3 controls (no Euclidean alignment, linear probing, random initialisation, nested source-subject validation), each archive with its SHA-256 list.</p>" python scripts/zenodo_newversion.py 25554316 "$RESULTS_DIR/deposition.json"
