"""Create a NEW-VERSION draft of the published revision-2 Zenodo record and add the full strict re-run
(code snapshot + per-subject result files of jobs 499-656). Never publishes.
usage: python scripts/zenodo_newversion.py <published record id> <state.json> FILE [FILE ...]
The state file stores only ids, DOIs and links - never the token.
"""
import datetime, json, os, sys, requests
API = "https://zenodo.org/api"
H = {"Authorization": f"Bearer {os.environ['ZENODO_TOKEN'].strip()}"}


def chk(r):
    if r.status_code >= 400:
        sys.exit(f"Zenodo error {r.status_code}: {r.text[:800]}")
    return r.json() if r.text else {}


rid, state, files = sys.argv[1], sys.argv[2], sys.argv[3:]
if os.path.exists(state):
    did = json.load(open(state))["id"]
else:
    rec = chk(requests.post(f"{API}/deposit/depositions/{rid}/actions/newversion", headers=H, timeout=120))
    did = rec["links"]["latest_draft"].rstrip("/").split("/")[-1]
d = chk(requests.get(f"{API}/deposit/depositions/{did}", headers=H, timeout=60))
if d.get("submitted"):
    sys.exit("draft already published; refusing to modify")
meta = d["metadata"]
meta["version"] = os.environ.get("R_VERSION", "2.0.0")
meta["publication_date"] = datetime.date.today().isoformat()
add = ("<p>Version 2.0.0 (revision 2, full strict re-run): every online analysis was re-run in the frozen protocol order "
       "(prediction before update). This version adds <code>r2_full_rerun_results.zip</code> (per-subject, per-seed and "
       "per-trial result files of jobs 499-656 with their job scripts, logs and environments) and "
       "<code>r2_code_snapshot.zip</code> (the repository at the commit that produced them). The 20 source-model "
       "archives of version 1 are unchanged.</p>")
if os.environ.get("R_NOTE"):   # revision 3 and later: the calling job supplies the version note
    add = os.environ["R_NOTE"]
if add[:40] not in meta.get("description", ""):
    meta["description"] = meta.get("description", "") + add
meta.pop("doi", None)
d = chk(requests.put(f"{API}/deposit/depositions/{did}", json={"metadata": meta}, headers=H, timeout=60))
bucket = d["links"]["bucket"]
have = {f["filename"] for f in d.get("files", [])}
for fn in files:
    b = os.path.basename(fn)
    if b in have:
        for f in d["files"]:
            if f["filename"] == b:
                requests.delete(f"{API}/deposit/depositions/{did}/files/{f['id']}", headers=H, timeout=60)
    with open(fn, "rb") as fh:
        r = chk(requests.put(f"{bucket}/{b}", data=fh, headers=H, timeout=3600))
    print("uploaded", b, r.get("size"), r.get("checksum"))
d = chk(requests.get(f"{API}/deposit/depositions/{did}", headers=H, timeout=60))
s = {"id": d["id"], "doi": (d["metadata"].get("prereserve_doi") or {}).get("doi"), "conceptdoi": d.get("conceptdoi"),
     "conceptrecid": d.get("conceptrecid"), "state": d.get("state"), "submitted": d.get("submitted"),
     "html": d["links"].get("html"), "files": sorted(f["filename"] for f in d.get("files", []))}
json.dump(s, open(state, "w"), indent=1)
print(json.dumps(s, indent=1)); print("NOT published")
