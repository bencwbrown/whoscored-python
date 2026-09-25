#!/usr/bin/env python3
"""Wrap up a finished batch: re-run list, run logs, runs-table rows. Dry run unless --execute.

    python3 wrapup_batch.py batches/<name>.txt                       # after the batch
    python3 wrapup_batch.py batches/<name>.txt batches/<name>-rerun.txt  # after its re-run

1. Every stage whose latest check is BAD (or that never finished) goes into a re-run list,
   batches/<name>-rerun.txt (then -rerun2, …), with "-rerun" appended to its label. Start it
   with ./start_batch.sh; dump-stage skips the files already on disk. When several lists are
   given, later results win, so pass the original list and its re-run list(s) together.
2. Every run-<label>.log in the project root is filed into its stage folder as run.log, or the
   next free runN.log (first pass first, then re-runs). A stage that crashed before writing
   has no folder yet; its log stays in the root until the re-run has made one.
3. One Markdown row per competition-season for CLAUDE.md "Runs so far", plus totals.
Afterwards run `python3 check_dump.py data` (must end "N/N seasons complete").
Makes no requests; refuses while any of the batches is still running.
"""
import argparse
import json
import subprocess
import sys
from collections import Counter, OrderedDict
from pathlib import Path

import batchlib as bl


def active(unit: str) -> bool:
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", unit]).returncode == 0


def next_free_log(d: Path, taken: set) -> Path:
    n = 1
    while True:
        p = d / ("run.log" if n == 1 else f"run{n}.log")
        if not (bl.ROOT / p).exists() and p not in taken:
            return p
        n += 1


def fmt_season(s: str) -> str:
    return f"{s[:4]}/{s[7:9]}" if "/" in s else s


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lists", nargs="+", help="the batch list, then its re-run list(s), in order")
    ap.add_argument("--execute", action="store_true", help="write the re-run list and move the logs")
    a = ap.parse_args()

    names = [bl.batch_name(p) for p in a.lists]
    busy = [n for n in names if active(f"whoscored-{n}")]
    if busy:
        print(f"still running: {', '.join('whoscored-' + n for n in busy)}; wait for it to finish", file=sys.stderr)
        return 1

    lists = [(p, n, bl.read_list(p), bl.read_batch_log(bl.ROOT / f"batches/{n}.log"),
              bl.read_verify_log(bl.ROOT / f"batches/{n}-verify.log")) for p, n in zip(a.lists, names)]
    main_runs = lists[0][2]
    base_label = {r["stage"]: r["label"] for r in main_runs}

    # latest check per stage, time spent per stage (all passes)
    latest, secs = {}, Counter()
    for _, _, runs, blog, vlog in lists:
        for r in runs:
            rec = blog.get(r["label"], {})
            if rec.get("start") and rec.get("done"):
                secs[r["stage"]] += (rec["done"] - rec["start"]).total_seconds()
            if r["label"] in vlog and "status" in vlog[r["label"]]:
                latest[r["stage"]] = vlog[r["label"]] | {"label": r["label"]}

    # 1. re-run list
    todo = [r for r in main_runs if latest.get(r["stage"], {}).get("status") != "OK"]
    if todo:
        k = 1
        while True:
            suffix = "rerun" if k == 1 else f"rerun{k}"
            path = bl.ROOT / f"batches/{names[0]}-{suffix}.txt"
            if not path.exists():
                break
            k += 1
        lines = [f"# Re-run of the stages of {a.lists[0]} whose latest check was not OK (wrapup_batch.py).",
                 "# dump-stage skips files already on disk. stage region tournament season label"]
        for r in todo:
            why = latest.get(r["stage"], {})
            cause = "never finished" if not why else ("crashed before writing" if why.get("no_dir") else
                                                      f"{why.get('matchcentre')}/{why.get('finished')} match centres")
            lines.append(f"{r['stage']} {r['region']} {r['tournament']} {r['season']} "
                         f"{base_label[r['stage']]}-{suffix}  # {cause}")
        print(f"1. {len(todo)} stage(s) need a re-run -> {path.relative_to(bl.ROOT)}")
        for l in lines[2:]:
            print("   " + l)
        if a.execute:
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            print(f"   written; start it with: ./start_batch.sh {path.relative_to(bl.ROOT)}")
    else:
        print("1. every stage's latest check is OK: nothing to re-run")

    # 2. file the run logs
    dirs = bl.stage_dirs()
    moves, stay, taken, backoffs = [], [], set(), Counter()
    for _, _, runs, _, _ in lists:
        for r in runs:
            src = bl.ROOT / f"run-{r['label']}.log"
            if not src.exists():
                continue
            backoffs[r["stage"]] += sum(1 for l in src.read_text(errors="replace").splitlines() if "backing off" in l)
            d = dirs.get(r["stage"])
            if d is None:
                stay.append(src.name)
                continue
            dst = next_free_log(d, taken)
            taken.add(dst)
            moves.append((src, dst))
    print(f"2. {len(moves)} run log(s) to file into stage folders" + (f", {len(stay)} to leave in the root (no folder yet)" if stay else ""))
    for s, d in moves[:3] + ([("…", "…")] if len(moves) > 6 else []) + (moves[-3:] if len(moves) > 3 else []):
        print(f"   {getattr(s, 'name', s)} -> {d}")
    for s in stay:
        print(f"   stays: {s}")
    if a.execute:
        for s, d in moves:
            s.rename(bl.ROOT / d)
        if moves:
            print(f"   moved {len(moves)}")

    # 3. runs-table rows, one per competition-season of the main list
    groups: "OrderedDict[tuple, list]" = OrderedDict()
    for r in main_runs:
        d = dirs.get(r["stage"])
        if d is None:
            continue
        meta = json.loads((bl.ROOT / d / "meta.json").read_text())
        groups.setdefault((meta["regionId"], meta["tournamentId"], meta["seasonId"]), []).append((r, d, meta))
    print("3. runs-table rows (CLAUDE.md \"Runs so far\"):")
    tot = Counter()
    for (region, tournament, season), items in groups.items():
        g = Counter(); notes = []
        for r, d, meta in items:
            c = latest.get(r["stage"], {})
            for k in ("finished", "matchcentre", "player_rows", "events", "mb", "no_data"):
                g[k] += c.get(k) or 0
            if c.get("status") != "OK":
                notes.append(f"{meta['stageName']}: check {c.get('status', 'missing')}")
            if c.get("matchcentre") and (c.get("min_events") or 0) < 1000:
                notes.append(f"shortest stream {c['min_events']} events in {d}")
            summ = bl.ROOT / d / "summary.json"
            nd = json.loads(summ.read_text()).get("no_data", []) if summ.exists() else []
            if nd:
                notes.append(f"no data: {', '.join(map(str, nd[:6]))}{' …' if len(nd) > 6 else ''}")
        g["secs"] = sum(secs[r["stage"]] for r, _, _ in items)
        bo = sum(backoffs[r["stage"]] for r, _, _ in items)
        if bo:
            notes.append(f"{bo} backoffs")
        reruns = [meta["stageName"] for r, _, meta in items
                  if any(r["stage"] in {x["stage"] for x in runs} for _, _, runs, _, _ in lists[1:])]
        if reruns:
            notes.append(f"re-run: {', '.join(reruns)}")
        stages = sorted(r["stage"] for r, _, _ in items)
        ids = f"{len(stages)} stages {stages[0]}–{stages[-1]}" if len(stages) > 2 else " + ".join(map(str, stages))
        m0 = items[0][2]
        folder = Path(*items[0][1].parts[:4])
        nd = f" + {g['no_data']} no-data" if g["no_data"] else ""
        print(f"| {m0['tournamentName']} {fmt_season(m0['seasonName'])} | {ids} / {season} / {region} / {tournament} "
              f"| `{folder}` | {g['matchcentre']}/{g['finished']}{nd}, {g['events']:,} events, {g['player_rows']:,} player rows, "
              f"{g['mb']:,} MB, {max(1, round(g['secs'] / 60))} min | {'; '.join(notes) or 'clean'} |")
        tot.update(g); tot["stages"] += len(items); tot["backoffs"] += bo
    print(f"   total: {tot['stages']} stages, {tot['matchcentre']:,} match centres of {tot['finished']:,} finished"
          f" (+{tot['no_data']} no-data), {tot['events']:,} events, {tot['mb']:,} MB, {tot['secs'] / 3600:.1f} h, {tot['backoffs']} backoffs")
    print("next: " + ("run the re-run list, then this script again with both lists" if todo else
                      "python3 check_dump.py data   (must end with N/N seasons complete)"))
    if not a.execute:
        print("(dry run: nothing written or moved; add --execute)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
