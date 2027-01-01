"""Revision 3 (Reviewer 1, comment 9): feedback latency versus computational throughput.
Reads the cue onsets of every run from the raw MOABB recordings and reports, per dataset:
  * the inter-trial interval (ITI, cue-to-cue, within runs);
  * for a batch of B trials, how long a trial waits for the batch to be complete after its own 4-s epoch ends:
    (B-1-k) x ITI for the k-th trial of the batch (mean (B-1)/2 x ITI, worst (B-1) x ITI; breaks between runs
    would add to this), to which the decoder's computation time is added;
  * the recording time of the unscored warm-up session (first cue to end of last epoch, summed over its runs,
    breaks between runs excluded), i.e. how long SHOT-IM-W must wait before it can be adapted.
usage: python scripts/stream_latency.py DATASET OUT.json [SUBJECT ...]"""
import json, sys
import numpy as np
import mne
import moabb.datasets as mds

name, out = sys.argv[1], sys.argv[2]
subs = [int(s) for s in sys.argv[3:]]
ds = {"bnci2014_001": mds.BNCI2014_001, "lee2019_mi": mds.Lee2019_MI}[name]()
subs = subs or ds.subject_list
EP = 4.0
codes = set(ds.event_id.values())
iti, per_run, warm = [], [], {}
for s in subs:
    data = ds.get_data(subjects=[s])[s]
    sessions = sorted(data)
    for si, ses in enumerate(sessions):
        tot = 0.0
        for run in sorted(data[ses]):
            raw = data[ses][run]
            stim = [c for c, t in zip(raw.ch_names, raw.get_channel_types()) if t == "stim"]
            if stim:
                ev = mne.find_events(raw, stim_channel=stim[0], shortest_event=0, verbose=False)
            else:
                ev, _ = mne.events_from_annotations(raw, verbose=False)
            ev = ev[np.isin(ev[:, 2], list(codes))]
            if len(ev) < 2:
                continue
            t = (ev[:, 0] - raw.first_samp) / raw.info["sfreq"]
            d = np.diff(t)
            iti += d.tolist()
            dur = float(t[-1] + EP - t[0])
            per_run.append({"subject": s, "session": ses, "run": run, "n_trials": int(len(t)), "duration_s": dur,
                            "iti_median_s": float(np.median(d))})
            if si == 0:
                tot += dur
        if si == 0:
            warm[s] = tot
iti = np.array(iti)
m = float(np.median(iti))
res = {"dataset": name, "subjects": subs, "epoch_s": EP, "iti_median_s": m,
       "iti_p5_p95_s": [float(np.percentile(iti, 5)), float(np.percentile(iti, 95))],
       "batch_wait_s": {str(B): {"mean": (B - 1) / 2 * m, "worst": (B - 1) * m} for B in (1, 8, 32)},
       "warmup_recording_s_median": float(np.median(list(warm.values()))),
       "warmup_recording_s_range": [float(min(warm.values())), float(max(warm.values()))],
       "runs": per_run}
json.dump(res, open(out, "w"), indent=1)
print(json.dumps({k: v for k, v in res.items() if k != "runs"}, indent=1))
