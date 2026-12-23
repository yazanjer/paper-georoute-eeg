#!/usr/bin/env bash
# Revision-2 pod entry: run the agent for worker $GEOROUTE_WORKER, stop the pod when every job pinned to this
# worker has finished, or at MAX_HOURS (after uploading any checkpoints left on disk to the Zenodo draft).
set -u
WORK=${GEOROUTE_WORK:-/workspace/georoute-eeg}
nohup bash "$WORK/runner/agent.sh" > /workspace/agent.log 2>&1 &
T0=$(date +%s); LIM=$(python3 -c "print(int(float('${MAX_HOURS:-6}')*3600))")
while true; do
  sleep 120
  cd "$WORK" || continue
  left=0
  for j in jobs/queue/*.sh; do
    w=$(grep -m1 '^# worker:' "$j" | awk '{print $3}'); [ "$w" = "$GEOROUTE_WORKER" ] || continue
    s="results/$(basename "$j" .sh)/status"; { [ -f "$s" ] && grep -qE 'done|failed' "$s"; } || left=$((left+1))
  done
  if [ $left -eq 0 ]; then sleep 90; runpodctl stop pod "$RUNPOD_POD_ID"; sleep infinity; fi
  if [ $(( $(date +%s) - T0 )) -ge $LIM ]; then
    bash scripts/r2_upload_ckpt.sh "_s" "/workspace" || true
    runpodctl stop pod "$RUNPOD_POD_ID"; sleep infinity
  fi
done
