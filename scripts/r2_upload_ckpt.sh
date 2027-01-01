#!/usr/bin/env bash
# Revision 2: zip the checkpoints whose names contain PATTERN, record SHA-256, upload to the revision-2 Zenodo draft.
# usage: r2_upload_ckpt.sh PATTERN RESULTS_DIR
set -eo pipefail
# Jobs 600-653 (protocol-order re-run): when r2_pod.sh reaches MAX_HOURS ("_s" call), keep the pod up while this
# worker still has unfinished jobs, for at most R2_EXTEND_HOURS more hours, so a running job is not cut off.
if [ "${1:-}" = "_s" ] && [ -n "${GEOROUTE_WORKER:-}" ] && ls jobs/queue/6*_r2strict_*.sh >/dev/null 2>&1; then
  EXT=${R2_EXTEND_HOURS:-3}
  # revision 3: a per-worker override committed to the repo (runner/extend_hours_<worker>) replaces the pod's value
  [ -f "runner/extend_hours_${GEOROUTE_WORKER}" ] && EXT=$(tr -dc '0-9' < "runner/extend_hours_${GEOROUTE_WORKER}")
  END=$(( $(date +%s) + ${EXT:-3}*3600 ))
  while [ "$(date +%s)" -lt "$END" ]; do
    git pull -q --rebase -X theirs 2>/dev/null || true
    left=0
    for j in jobs/queue/*.sh; do
      w=$(grep -m1 '^# worker:' "$j" | awk '{print $3}' || true); [ "$w" = "$GEOROUTE_WORKER" ] || continue
      st="results/$(basename "$j" .sh)/status"; { [ -f "$st" ] && grep -qE 'done|failed' "$st"; } || left=$((left+1))
    done
    [ $left -eq 0 ] && break
    echo "[r2_upload_ckpt] $left job(s) left for $GEOROUTE_WORKER; extending"; sleep 120
  done
  sleep 90
  exit 0
fi
PAT=$1; OUT=$2; CK=${GEOROUTE_CKPT:-/workspace/ckpt}
STATE=${ZSTATE:-results/499_r2_zenodo_draft/deposition.json}   # revision 3 jobs set ZSTATE
for i in $(seq 1 90); do [ -f "$STATE" ] && break; git pull -q --rebase || true; sleep 20; done
[ -f "$STATE" ] || { echo "no Zenodo draft state"; exit 3; }
python -c "import requests" 2>/dev/null || pip install -q requests
cd "$CK"; ls | grep -F "$PAT" | grep '\.pt$' > /tmp/ck_$$.txt
[ -s /tmp/ck_$$.txt ] || { echo "no checkpoints for $PAT"; exit 4; }
sha256sum $(cat /tmp/ck_$$.txt) > "SHA256SUMS_${PAT%_}.txt"; cp "SHA256SUMS_${PAT%_}.txt" "$OUT/models_sha256.txt"
Z=/workspace/r2_models_${PAT%_}.zip; rm -f "$Z"; python3 -c "import sys,zipfile; z=zipfile.ZipFile(sys.argv[1],'w',zipfile.ZIP_STORED); [z.write(f) for f in sys.argv[2:]]; z.close()" "$Z" $(cat /tmp/ck_$$.txt) "SHA256SUMS_${PAT%_}.txt"
cd - >/dev/null
# revision 3: Zenodo answers 500 now and then; retry with backoff before giving up
for t in 1 2 3 4 5 6; do python scripts/zenodo_deposit.py upload --state "$STATE" "$Z" && break; [ $t -eq 6 ] && exit 5; sleep $((t*60)); done
echo "uploaded $(basename $Z)" | tee -a "$OUT/zenodo_upload.txt"
