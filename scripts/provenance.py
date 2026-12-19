"""Revision 2 (Reviewer 3): link every result job to the exact code that produced it.

For each results/<job>/commit, prints the git blob hashes of the files that determine the TTA results,
plus the job's start/finish times and the command in jobs/queue/<job>.sh. Writes results/PROVENANCE.csv.
Run from the repository root:  python scripts/provenance.py
"""
import csv
import glob
import os
import subprocess

FILES = ["scripts/run_tta.py", "src/georoute/rctta.py", "src/georoute/train.py",
         "src/georoute/data.py", "src/georoute/geometry.py", "src/georoute/models.py", "src/georoute/lora.py"]


def blob(commit, path):
    r = subprocess.run(["git", "rev-parse", f"{commit}:{path}"], capture_output=True, text=True)
    return r.stdout.strip()[:8] if r.returncode == 0 else ""


def read(p):
    try:
        return open(p).read().strip()
    except OSError:
        return ""


def main():
    rows = []
    for d in sorted(glob.glob("results/*/")):
        job = os.path.basename(d.rstrip("/"))
        c = read(os.path.join(d, "commit"))
        if not c:
            continue
        cmd = [l.strip() for l in read(f"jobs/queue/{job}.sh").splitlines()
               if "scripts/run_" in l or "run_revision.sh" in l]
        rows.append({"job": job, "commit": c, "started": read(os.path.join(d, "started")),
                     "finished": read(os.path.join(d, "finished")),
                     **{os.path.basename(f): blob(c, f) for f in FILES},
                     "command": " | ".join(cmd)})
    with open("results/PROVENANCE.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} jobs -> results/PROVENANCE.csv")


if __name__ == "__main__":
    main()
