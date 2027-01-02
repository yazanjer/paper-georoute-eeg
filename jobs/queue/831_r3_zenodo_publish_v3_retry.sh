#!/usr/bin/env bash
# Retry of job 830 after it stopped on the version field (1.1.0): set version 3.0.0 and the revision-3 note, then publish.
# Publish Zenodo new-version draft 25867434 (revision 3 source models). Approved by the owner on 2 January 2027.
# Publishes only if the draft is unsubmitted, version 3.0.0, and holds all 20 revision-2 and 60 revision-3 model archives.
# worker: Z4
set -e
cd "$(dirname "$0")/../.."
python -c "import requests" 2>/dev/null || pip install -q requests
python - <<'PY'
import json, os, sys, requests
API = "https://zenodo.org/api"; DID = 25867434
H = {"Authorization": f"Bearer {os.environ['ZENODO_TOKEN'].strip()}"}
out = os.environ["RESULTS_DIR"]
d = requests.get(f"{API}/deposit/depositions/{DID}", headers=H, timeout=120).json()
md = d.get("metadata", {})
NOTE = ("<p>Version 3.0.0 (revision 3): adds the source models trained for the revision-3 controls (no Euclidean alignment, "
        "linear probing, random initialisation, nested source-subject validation), each archive with its SHA-256 list.</p>")
if not d.get("submitted") and md.get("version") != "3.0.0":
    md["version"] = "3.0.0"
    if NOTE[:40] not in md.get("description", ""):
        md["description"] = md.get("description", "") + NOTE
    u = requests.put(f"{API}/deposit/depositions/{DID}", headers={**H, "Content-Type": "application/json"},
                     data=json.dumps({"metadata": md}), timeout=120)
    print("metadata update", u.status_code, u.text[:300] if u.status_code >= 300 else "")
    d = requests.get(f"{API}/deposit/depositions/{DID}", headers=H, timeout=120).json(); md = d.get("metadata", {})
names = sorted(f["filename"] for f in d.get("files", []))
need = [f"r2_models_{ds}_{bb}_s{s}.zip" for ds in ("bnci2014_001", "lee2019_mi") for bb in ("cbramod", "eegnet") for s in range(5)]
need += [f"r2_models_bnci2014_001_{v}_s{s}.zip" for v in ("cbramod_inner", "cbramod_noea", "cbramod_probe", "cbramod_random", "eegnet_inner", "eegnet_noea") for s in range(5)]
need += [f"r2_models_lee2019_mi_{v}_s{s}.zip" for v in ("cbramod_inner", "cbramod_noea", "cbramod_probe", "cbramod_random", "eegnet_inner", "eegnet_noea") for s in range(5)]
missing = [n for n in need if n not in names]
check = {"id": DID, "submitted": d.get("submitted"), "state": d.get("state"), "title": md.get("title"), "version": md.get("version"),
         "creators": md.get("creators"), "license": md.get("license"), "access_right": md.get("access_right"),
         "n_files": len(names), "missing": missing, "files": names}
json.dump(check, open(out + "/check.json", "w"), indent=1)
print(json.dumps({k: v for k, v in check.items() if k != "files"}, indent=1))
if d.get("submitted"):
    print("already published"); sys.exit(0)
if missing or md.get("version") != "3.0.0":
    sys.exit("check failed, not publishing")
r = requests.post(f"{API}/deposit/depositions/{DID}/actions/publish", headers=H, timeout=300)
rec = r.json() if r.text else {}
json.dump({"status": r.status_code, "doi": rec.get("doi"), "state": rec.get("state"), "submitted": rec.get("submitted"),
           "html": rec.get("links", {}).get("html"), "error": None if r.status_code < 300 else r.text[:2000]},
          open(out + "/published.json", "w"), indent=1)
print("publish", r.status_code, rec.get("doi"))
assert r.status_code < 300
PY
