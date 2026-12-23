#!/usr/bin/env bash
# Publish Zenodo new-version draft 25554316 (revision 2 full re-run). Approved by the owner on 23 December 2026.
# worker: Z3
set -e
cd "$(dirname "$0")/../.."
python -c "import requests" 2>/dev/null || pip install -q requests
python - <<'PY'
import json, os, requests
H = {"Authorization": f"Bearer {os.environ['ZENODO_TOKEN'].strip()}"}
r = requests.post("https://zenodo.org/api/deposit/depositions/25554316/actions/publish", headers=H, timeout=300)
print(r.status_code); d = r.json() if r.text else {}
json.dump({"status": r.status_code, "doi": d.get("doi"), "state": d.get("state"), "submitted": d.get("submitted"),
           "html": d.get("links", {}).get("html")}, open(os.environ["RESULTS_DIR"] + "/published.json", "w"), indent=1)
assert r.status_code < 300
PY
