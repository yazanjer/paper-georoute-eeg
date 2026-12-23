#!/usr/bin/env bash
# REVISION 2 full re-run: new-version DRAFT of Zenodo record 25414976 with the code snapshot and all R2 result files.
# Never publishes (publishing needs the owner's explicit approval).
# worker: Z2
set -eo pipefail
cd "$(dirname "$0")/../.."
python -c "import requests" 2>/dev/null || pip install -q requests
T=$(mktemp -d)
git archive --format=zip -o "$T/r2_code_snapshot.zip" HEAD -- . ':(exclude)results'
python - "$T/r2_full_rerun_results.zip" <<'PY'
import glob, os, re, sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w", zipfile.ZIP_DEFLATED) as z:
    for d in sorted(glob.glob("results/*")):
        if re.match(r"results/(499|5[0-2]\d|6[0-5]\d)_", d):
            for f in sorted(glob.glob(d + "/**", recursive=True)):
                if os.path.isfile(f) and not f.endswith("log_live.txt"):
                    z.write(f)
PY
ls -l "$T"
python scripts/zenodo_newversion.py 25414976 "$RESULTS_DIR/deposition.json" "$T/r2_code_snapshot.zip" "$T/r2_full_rerun_results.zip"
