#!/usr/bin/env bash
# REVISION 2: create a Zenodo DRAFT for the revision-2 source models (seeds 0-4). Never publishes.
# worker: S1
set -eo pipefail
cd "$(dirname "$0")/../.."
python -c "import requests" 2>/dev/null || pip install -q requests
python scripts/zenodo_deposit.py create --state "$RESULTS_DIR/deposition.json"
cat "$RESULTS_DIR/deposition.json"
