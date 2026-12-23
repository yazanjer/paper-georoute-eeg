#!/usr/bin/env bash
# Publish the revision-2 Zenodo draft 25414976 (approved by the owner on 21 December 2026).
# worker: Z1
set -e
cd "$(dirname "$0")/../.."
python -c "import requests" 2>/dev/null || pip install -q requests
python scripts/zenodo_publish.py results/499_r2_zenodo_draft/deposition.json
cp results/499_r2_zenodo_draft/published.json "$RESULTS_DIR/"
