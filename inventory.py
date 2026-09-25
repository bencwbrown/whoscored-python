#!/usr/bin/env python3
"""Inventory of the corpus under data/: one row per competition (Markdown) or per stage folder (CSV).

    python3 inventory.py                                   # Markdown table per competition
    python3 inventory.py --check-log batches/check-dump-YYYYMMDD.log   # adds events per competition
    python3 inventory.py --csv inventory.csv               # one row per stage folder

Reads meta.json, fixtures.json and summary.json and counts files; it does not parse match
files, so it takes seconds (event counts come from a check_dump.py log if given).
A season is "in progress" while its fixtures.json lists scheduled matches (status 1) that
kick off after the day it was saved; scheduled rows dated before that are "stale": fixtures the
site never updated (postponed and never replayed, or a result it never recorded).
"""
import argparse
import csv
import datetime as dt
import glob
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHECK = re.compile(r"^OK\s+(\S+)\s+.* player_rows=(\d+) events=(\d+) ")


def stage_rows(check: dict) -> list[dict]:
    rows = []
    for mp in sorted(glob.glob(str(ROOT / "data/*/*/*/meta.json")) + glob.glob(str(ROOT / "data/*/*/*/*/meta.json"))):
        d = Path(mp).parent
        meta = json.loads(Path(mp).read_text())
        fx = json.loads((d / "fixtures.json").read_text()) if (d / "fixtures.json").exists() else []
        saved = (dt.datetime.fromtimestamp((d / "fixtures.json").stat().st_mtime, dt.timezone.utc)
                 .strftime("%Y-%m-%dT%H:%M:%SZ") if (d / "fixtures.json").exists() else "")
        summ = json.loads((d / "summary.json").read_text()) if (d / "summary.json").exists() else {}
        mdir = d / "matches"
        mc = list(mdir.glob("*_matchcentre.json")) if mdir.exists() else []
        pl = list(mdir.glob("*_players.json")) if mdir.exists() else []
        files = [p for p in d.iterdir() if p.is_file()] + (list(mdir.iterdir()) if mdir.exists() else [])
        rel = str(d.relative_to(ROOT))
        c = check.get(rel, {})
        rows.append(OrderedDict(
            dir=rel, region_code=meta.get("regionCode"), region_id=meta["regionId"], tournament_id=meta["tournamentId"],
            tournament=meta["tournamentName"], season_id=meta["seasonId"], season=meta["seasonName"],
            stage_id=meta["stageId"], stage=meta.get("stageName"), is_opta=meta.get("isOpta"),
            fixtures=len(fx), finished=sum(1 for m in fx if m.get("status") == 6),
            scheduled=sum(1 for m in fx if m.get("status") == 1 and (m.get("startTimeUtc") or "") >= saved),
            stale=sum(1 for m in fx if m.get("status") == 1 and (m.get("startTimeUtc") or "") < saved),
            matchcentres=len(mc), player_files=len(pl), no_data=len(summ.get("no_data", [])),
            events=c.get("events"), player_rows=c.get("player_rows"),
            bytes=sum(p.stat().st_size for p in files),
            newest_file=dt.datetime.fromtimestamp(max((p.stat().st_mtime for p in files), default=0)).strftime("%Y-%m-%d")))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", metavar="FILE", help="write one row per stage folder to FILE instead")
    ap.add_argument("--check-log", metavar="LOG", help="a check_dump.py log to take event counts from")
    a = ap.parse_args()
    check = {}
    if a.check_log:
        for line in Path(a.check_log).read_text().splitlines():
            m = CHECK.match(line)
            if m:
                check[m.group(1)] = {"player_rows": int(m.group(2)), "events": int(m.group(3))}
    rows = stage_rows(check)
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader(); w.writerows(rows)
        print(f"wrote {len(rows)} stage folders to {a.csv}")
        return 0
    comps: "OrderedDict[tuple, list]" = OrderedDict()
    for r in sorted(rows, key=lambda r: (r["dir"].split("/")[1], r["dir"].split("/")[2], r["season"])):
        comps.setdefault((r["region_id"], r["tournament_id"]), []).append(r)
    has_ev = bool(check)
    print("| competition | ids `r / t` | folder | seasons | stage folders | finished | match centres | no-data |"
          + (" events |" if has_ev else "") + " in progress | stale scheduled | GB |")
    print("|---|---|---|---|---|---|---|---|" + ("---|" if has_ev else "") + "---|---|---|")
    tot = dict(stages=0, finished=0, mc=0, nd=0, ev=0, b=0)
    for (rid, tid), rs in comps.items():
        seasons = sorted({r["season"] for r in rs})
        live = sorted({r["season"] for r in rs if r["scheduled"]})
        stale = sum(r["stale"] for r in rs)
        folder = "/".join(rs[0]["dir"].split("/")[:3])
        span = seasons[0] if len(seasons) == 1 else f"{seasons[0]} – {seasons[-1]} ({len(seasons)})"
        f, mc, nd = (sum(r[k] for r in rs) for k in ("finished", "matchcentres", "no_data"))
        ev = sum(r["events"] or 0 for r in rs)
        b = sum(r["bytes"] for r in rs)
        name = f"{rs[0]['tournament']}" + (f" ({rs[0]['region_code']})" if rs[0]["tournament"] == "Premier League" and rid != 252 else "")
        print(f"| {name} | {rid} / {tid} | `{folder}` | {span} | {len(rs)} | {f:,} | {mc:,} | {nd} |"
              + (f" {ev / 1e6:.2f} M |" if has_ev else "") + f" {', '.join(live) or '—'} | {stale or '—'} | {b / 1e9:.1f} |")
        tot.update(stages=tot["stages"] + len(rs), finished=tot["finished"] + f, mc=tot["mc"] + mc, nd=tot["nd"] + nd,
                   ev=tot["ev"] + ev, b=tot["b"] + b)
    print(f"\n{len(comps)} competitions, {tot['stages']} stage folders, {tot['finished']:,} finished matches, "
          f"{tot['mc']:,} match centres, {tot['nd']} no-data"
          + (f", {tot['ev'] / 1e6:.1f} M events" if has_ev else "") + f", {tot['b'] / 1e9:.1f} GB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
