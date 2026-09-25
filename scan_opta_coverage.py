#!/usr/bin/env python3
"""Find competitions and seasons with Opta event data that are not in data/ yet.

    python3 scan_opta_coverage.py sample --from 2015-01 --to 2026-09 --out batches/opta-livescores-sample-YYYY-MM-DD.jsonl
    python3 scan_opta_coverage.py report batches/opta-livescores-sample-2026-09-24.jsonl.gz

`sample` reads /livescores/data (every match in the world on one day; each tournament block
carries an isOpta flag) on three days a month: the Wednesday before the second Saturday, the
second Saturday and the Sunday after. ~140 requests a year at the client's 1-2.5 s pacing;
resumable (dates already in --out are skipped); refuses while a batch unit is running (one
process per IP) unless --force. `report` groups the sample by tournament and season and
compares it with the seasons on disk.

The sample under-covers Thursday competitions (Europa League) and tournaments shorter than a
fortnight, and the flag has been wrong for one small stage before, so confirm every candidate
with `python3 list_stages.py REGION TOURNAMENT --from X --to Y` and one `match` call before
building a batch list. The 24 Sep 2026 scan is batches/opta-livescores-sample-2026-09-24.jsonl.gz.
"""
import argparse
import collections
import datetime as dt
import glob
import gzip
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def sample_dates(lo: str, hi: str) -> list[dt.date]:
    y, m = int(lo[:4]), int(lo[5:7])
    ey, em = int(hi[:4]), int(hi[5:7])
    out = []
    while (y, m) <= (ey, em):
        first = dt.date(y, m, 1)
        sat2 = first + dt.timedelta(days=(5 - first.weekday()) % 7 + 7)
        out += [sat2 - dt.timedelta(days=3), sat2, sat2 + dt.timedelta(days=1)]
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return [d for d in out if d <= dt.date.today()]


def cmd_sample(a) -> int:
    active = subprocess.run(["systemctl", "--user", "list-units", "--state=active", "--no-legend", "--plain", "whoscored-*"],
                            capture_output=True, text=True).stdout.strip()
    if active and not a.force:
        print(f"a WhoScored batch is running ({active.split()[0]}); one process per IP. Use --force to override.", file=sys.stderr)
        return 1
    sys.path.insert(0, str(ROOT))
    from whoscored import WhoScored
    out = Path(a.out)
    done = set()
    if out.exists():
        done = {json.loads(l)["date"] for l in out.read_text(encoding="utf-8").splitlines() if l.strip()}
    dates = [d for d in sample_dates(a.lo, a.hi) if d.isoformat() not in done]
    print(f"{len(dates)} days to fetch ({len(done)} already in {out})", flush=True)
    ws = WhoScored(cache_dir=None)
    t0 = time.time()
    with out.open("a", encoding="utf-8") as fh:
        for i, d in enumerate(dates, 1):
            rec = {"date": d.isoformat()}
            try:
                day = ws.livescores(d) or {}
                rec["tournaments"] = [
                    {k: t.get(k) for k in ("regionId", "regionName", "tournamentId", "tournamentName", "sex",
                                           "seasonId", "seasonName", "stageId", "stageName", "isOpta")}
                    | {"n": len(t.get("matches") or [])} for t in day.get("tournaments", [])]
            except Exception as exc:
                rec["error"] = repr(exc)[:300]
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
            if i % 25 == 0 or i == len(dates):
                print(f"{i}/{len(dates)} {time.time() - t0:.0f}s last={d}", flush=True)
    print(f"done; now: python3 scan_opta_coverage.py report {out}")
    return 0


def cmd_report(a) -> int:
    opener = gzip.open if a.sample.endswith(".gz") else open
    with opener(a.sample, "rt", encoding="utf-8") as fh:
        rows = [json.loads(l) for l in fh if l.strip()]
    on_disk = collections.defaultdict(set)
    for mp in glob.glob(str(ROOT / "data/*/*/*/meta.json")) + glob.glob(str(ROOT / "data/*/*/*/*/meta.json")):
        m = json.loads(Path(mp).read_text())
        on_disk[(m["regionId"], m["tournamentId"])].add(m["seasonName"])
    agg = collections.defaultdict(lambda: {"days": 0, "opta_days": 0, "matches": 0, "stages": set()})
    names = {}
    for r in rows:
        for t in r.get("tournaments", []):
            k = (t["regionId"], t["tournamentId"])
            names[k] = (t["regionName"] or "?", t["tournamentName"] or "?", t["sex"])
            g = agg[(k, t["seasonName"] or "?")]
            g["days"] += 1
            if t["isOpta"]:
                g["opta_days"] += 1
                g["matches"] += t["n"]
                g["stages"].add(t["stageName"])
    errors = sum(1 for r in rows if "error" in r)
    print(f"{len(rows)} sampled days ({errors} errors), {len(names)} tournaments seen, "
          f"{len({k for (k, s), g in agg.items() if g['opta_days']})} flagged Opta on some day\n")
    new, missing = [], []
    for (k, season), g in sorted(agg.items(), key=lambda kv: (names[kv[0][0]][0], names[kv[0][0]][1], kv[0][1])):
        if not g["opta_days"] or season in on_disk.get(k, set()):
            continue
        reg, tn, sex = names[k]
        line = (f"r{k[0]:<4} t{k[1]:<5} {reg[:16]:16} {tn[:40]:40} {season:10} Opta on {g['opta_days']}/{g['days']} days, "
                f"{g['matches']} matches seen{'  (women)' if sex == 2 else ''}")
        (missing if k in on_disk else new).append(line)
    print("Competitions not in data/ at all:" if new else "No competition missing entirely.")
    for l in new:
        print("  " + l)
    print("\nSeasons missing from competitions already in data/:" if missing else "\nNo season missing from the competitions in data/.")
    for l in missing:
        print("  " + l)
    print("\nConfirm each with list_stages.py before building a list; seasons still being played are listed too.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample", help="fetch the livescores sample")
    s.add_argument("--from", dest="lo", default="2015-01", help="first month YYYY-MM")
    s.add_argument("--to", dest="hi", default=dt.date.today().strftime("%Y-%m"), help="last month YYYY-MM")
    s.add_argument("--out", required=True, help="JSONL file (appended to; resumable)")
    s.add_argument("--force", action="store_true", help="run even while a batch unit is active")
    r = sub.add_parser("report", help="compare a sample with data/")
    r.add_argument("sample", help=".jsonl or .jsonl.gz from `sample`")
    a = ap.parse_args()
    return cmd_sample(a) if a.cmd == "sample" else cmd_report(a)


if __name__ == "__main__":
    sys.exit(main())
