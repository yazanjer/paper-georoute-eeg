#!/usr/bin/env bash
# Revision 2: zip the checkpoints whose names contain PATTERN, record SHA-256, upload to the revision-2 Zenodo draft.
# usage: r2_upload_ckpt.sh PATTERN RESULTS_DIR
set -eo pipefail
PAT=$1; OUT=$2; CK=${GEOROUTE_CKPT:-/workspace/ckpt}
STATE=results/499_r2_zenodo_draft/deposition.json
for i in $(seq 1 30); do [ -f "$STATE" ] && break; git pull -q --rebase || true; sleep 20; done
[ -f "$STATE" ] || { echo "no Zenodo draft state"; exit 3; }
python -c "import requests" 2>/dev/null || pip install -q requests
cd "$CK"; ls | grep -F "$PAT" | grep '\.pt$' > /tmp/ck_$$.txt
[ -s /tmp/ck_$$.txt ] || { echo "no checkpoints for $PAT"; exit 4; }
sha256sum $(cat /tmp/ck_$$.txt) > "SHA256SUMS_${PAT%_}.txt"; cp "SHA256SUMS_${PAT%_}.txt" "$OUT/models_sha256.txt"
Z=/workspace/r2_models_${PAT%_}.zip; rm -f "$Z"; python3 -c "import sys,zipfile; z=zipfile.ZipFile(sys.argv[1],'w',zipfile.ZIP_STORED); [z.write(f) for f in sys.argv[2:]]; z.close()" "$Z" $(cat /tmp/ck_$$.txt) "SHA256SUMS_${PAT%_}.txt"
cd - >/dev/null
python scripts/zenodo_deposit.py upload --state "$STATE" "$Z"
echo "uploaded $(basename $Z)" | tee -a "$OUT/zenodo_upload.txt"
