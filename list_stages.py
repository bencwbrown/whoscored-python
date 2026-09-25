#!/usr/bin/env python3
"""List every stage of a tournament over a range of seasons, with its Opta flag.

    python3 list_stages.py REGION TOURNAMENT [--from 2015/2016] [--to 2025/2026] [--label eredivisie] [--no-cache]

Prints one "stage region tournament season label  # stage name | opta | dates" line per
stage, ready to paste into a run_batch.sh list (comment out the non-Opta stages).
Roughly one page request per season plus one per stage (~1.5 s each).
"""
import argparse, re, sys
from whoscored import WhoScored

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("region", type=int); ap.add_argument("tournament", type=int)
    ap.add_argument("--from", dest="lo", default="2015/2016"); ap.add_argument("--to", dest="hi", default="2025/2026")
    ap.add_argument("--label", default=None)
    ap.add_argument("--no-cache", action="store_true",
                    help="fetch every page live; the default reuses cache/ (entries never expire), which can hide "
                         "stages created since, so use this for seasons still being played")
    a = ap.parse_args()
    ws = WhoScored(cache_dir=None) if a.no_cache else WhoScored()
    tp = ws.tournament_page((a.region, a.tournament))
    label = a.label or f"t{a.tournament}"
    seasons = [s for s in tp["seasons"] if a.lo <= s["name"] <= a.hi]
    for s in sorted(seasons, key=lambda s: s["name"], reverse=True):
        sp = ws.tournament_page((a.region, a.tournament), season_id=s["seasonId"])
        stages = sp["stages"] or [{"stageId": sp["stageId"], "name": "(single stage)"}]
        y = s["name"][:4]
        for st in stages:
            if st["stageId"] == sp["stageId"]:
                d = sp
            else:
                d = ws.tournament_page((a.region, a.tournament), season_id=s["seasonId"], stage_id=st["stageId"])
            cal = d.get("calendar") or {}
            days = sum(len(v) for yy in (cal.get("mask") or {}).values() for v in yy.values())
            suffix = "" if len(stages) == 1 or st is stages[0] else "-" + re.sub(r"[^a-z0-9]+", "-", st["name"].lower()).strip("-")[:30]
            opta = d.get("isOptaStage")
            line = f"{st['stageId']} {a.region} {a.tournament} {s['seasonId']} {label}-{y}{suffix}"
            print(f"{'' if opta else '# '}{line:48} # {st['name']} | opta={opta} | {cal.get('min')}..{cal.get('max')} ({days} match days)", flush=True)

if __name__ == "__main__":
    main()
