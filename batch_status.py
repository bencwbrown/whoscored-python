#!/usr/bin/env python3
"""Progress and problems of a batch started with start_batch.sh (running or finished).

    python3 batch_status.py batches/<name>.txt

Prints whether the units are running, how many runs are done, the run in progress with its
file count so far, back-offs, and every failed check with its cause: 'transient' failures
(5xx after all back-offs, an empty fixtures response) are fixed by re-running the stage
after the batch (wrapup_batch.py writes that list); 'other' ones need a look.
Read-only; makes no requests.
"""
import datetime as dt
import json
import subprocess
import sys

import batchlib as bl


def unit_state(unit: str) -> str:
    r = subprocess.run(["systemctl", "--user", "is-active", unit], capture_output=True, text=True)
    return r.stdout.strip() or "unknown"


def main(list_path: str) -> int:
    name = bl.batch_name(list_path)
    runs = bl.read_list(list_path)
    blog = bl.read_batch_log(bl.ROOT / f"batches/{name}.log")
    vlog = bl.read_verify_log(bl.ROOT / f"batches/{name}-verify.log")
    dirs = bl.stage_dirs()
    now = dt.datetime.now().astimezone()
    print(f"{name}: batch unit {unit_state(f'whoscored-{name}')}, verifier {unit_state(f'whoscored-{name}-verify')}")
    done = [r for r in runs if blog.get(r["label"], {}).get("done")]
    print(f"runs done {len(done)} of {len(runs)}")
    for r in runs:
        rec = blog.get(r["label"], {})
        if rec.get("start") and not rec.get("done"):
            d = dirs.get(r["stage"])
            line = f"in progress: {r['label']} (stage {r['stage']}) for {int((now - rec['start']).total_seconds() // 60)} min"
            if d is not None:
                fx = json.loads((bl.ROOT / d / "fixtures.json").read_text()) if (bl.ROOT / d / "fixtures.json").exists() else []
                have = sum(1 for p in (bl.ROOT / d / "matches").glob("*_matchcentre.json")) if (bl.ROOT / d / "matches").exists() else 0
                line += f", {have} of {sum(1 for m in fx if m.get('status') == 6)} match centres in {d}"
            print(line)
    backoffs = sum(sum(1 for l in p.read_text(errors="replace").splitlines() if "backing off" in l)
                   for p in bl.ROOT.glob("run-*.log"))
    exits = [(r["label"], blog[r["label"]]["exit"]) for r in done if blog[r["label"]].get("exit")]
    ok = sum(1 for v in vlog.values() if v.get("status") == "OK")
    bad = {k: v for k, v in vlog.items() if v.get("status") == "BAD"}
    print(f"checks OK {ok}, BAD {len(bad)}; back-offs in the unfiled run logs {backoffs}")
    for label, code in exits:
        print(f"  non-zero exit: {label} exit={code}")
    for label, v in bad.items():
        kind, lines = bl.classify(bl.run_log(label))
        where = "crashed before writing (no stage folder)" if v.get("no_dir") else f"{v.get('matchcentre')}/{v.get('finished')} in {v.get('dir')}"
        print(f"  BAD {label}: {where}; cause {kind}")
        for l in lines[:3]:
            print(f"      {l[:160]}")
    if bad:
        print("re-run the BAD stages after the batch: python3 wrapup_batch.py", list_path)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
