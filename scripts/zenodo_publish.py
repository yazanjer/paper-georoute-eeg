"""Publish the revision-2 Zenodo draft (run only after the owner's explicit approval).
Checks that all 20 model archives are in the draft first; writes the published record (no token) to the state folder.
usage: python scripts/zenodo_publish.py results/499_r2_zenodo_draft/deposition.json
"""
import json, os, sys, requests
API = "https://zenodo.org/api"
H = {"Authorization": f"Bearer {os.environ['ZENODO_TOKEN']}"}
st = json.load(open(sys.argv[1])); did = st["id"]
d = requests.get(f"{API}/deposit/depositions/{did}", headers=H, timeout=60).json()
names = sorted(f["filename"] for f in d.get("files", []))
need = sorted(f"r2_models_{ds}_{bb}_s{s}.zip" for ds in ("bnci2014_001", "lee2019_mi") for bb in ("cbramod", "eegnet") for s in range(5))
out = os.path.join(os.path.dirname(sys.argv[1]), "published.json")
if d.get("submitted"):
    print("already published"); rec = d
else:
    missing = [n for n in need if n not in names]
    if missing:
        json.dump({"error": "missing files", "missing": missing}, open(out, "w"), indent=1); sys.exit(f"missing: {missing}")
    r = requests.post(f"{API}/deposit/depositions/{did}/actions/publish", headers=H, timeout=300)
    if r.status_code >= 300:
        json.dump({"error": r.status_code, "text": r.text[:2000]}, open(out, "w"), indent=1); sys.exit(f"publish failed {r.status_code}")
    rec = r.json()
json.dump({"id": rec.get("id"), "doi": rec.get("doi"), "state": rec.get("state"), "submitted": rec.get("submitted"),
           "html": rec.get("links", {}).get("html"), "record": rec.get("links", {}).get("record_html"),
           "files": sorted(f["filename"] for f in rec.get("files", []))}, open(out, "w"), indent=1)
print("published", rec.get("doi"))
