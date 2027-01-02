#!/usr/bin/env bash
# Revision 3: fetch the archived source models of one cell (jobs 500-519) from the published Zenodo record
# 10.5281/zenodo.25554316 and verify every file against the SHA-256 list recorded by the job that trained it.
# usage: r3_fetch_ckpt.sh PREFIX JOBDIR      e.g. r3_fetch_ckpt.sh bnci2014_001_cbramod_s0 results/500_r2strict_bnci2a_cbramod_s0
set -eo pipefail
PFX=$1; JD=$2; CK=${GEOROUTE_CKPT:-/workspace/ckpt}; mkdir -p "$CK"
if (cd "$CK" && sha256sum -c --quiet "$OLDPWD/$JD/models_sha256.txt" 2>/dev/null); then echo "[fetch] $PFX present"; exit 0; fi
Z=/workspace/r2_models_${PFX}.zip
for i in 1 2 3 4 5 6 7 8; do
  # the anonymous file URL returns 403 from some data-centre addresses: use the authenticated API endpoint first
  curl -fsSL --retry 2 --retry-delay 20 -H "Authorization: Bearer ${ZENODO_TOKEN}" -o "$Z" \
    "https://zenodo.org/api/records/25554316/files/r2_models_${PFX}.zip/content" && break
  curl -fsSL --retry 2 --retry-delay 20 -A "Mozilla/5.0 (X11; Linux x86_64)" -o "$Z" \
    "https://zenodo.org/records/25554316/files/r2_models_${PFX}.zip?download=1" && break
  echo "[fetch] attempt $i failed"; sleep $((i*30))
done
python3 -c "import sys,zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$Z" "$CK"
(cd "$CK" && sha256sum -c "$OLDPWD/$JD/models_sha256.txt")
rm -f "$Z"
echo "[fetch] $PFX verified"
