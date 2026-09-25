"""Verify dump-stage output: every fixture has its match centre + both player
files, every JSON parses, and print size/event statistics.

    python3 check_dump.py data                      # every season under data/
    python3 check_dump.py data/es/laliga/2025-2026  # one season

Exit status 1 if any season is incomplete or has a corrupt file, so it can gate
a re-run:  python3 check_dump.py data || python3 whoscored.py dump-stage ...
"""
import json, os, sys, statistics as st
from pathlib import Path

SEASON_TABLES = ["teams_summaryteam_all.json", "teams_summaryteam_offensive.json", "teams_summaryteam_defensive.json",
                 "teams_xg-teamstats_summary.json", "players_summary_all.json", "players_summary_offensive.json",
                 "players_summary_defensive.json", "players_summary_passing.json"]


def check_season(d: Path) -> bool:
    fixtures = json.loads((d / "fixtures.json").read_text())
    finished = [m for m in fixtures if m.get("status") == 6]
    # Matches WhoScored has no data for (feed answers ``null``; 3 in PL 2021/22): the
    # dump records them in summary.json and writes no files, so none are expected.
    summary = json.loads((d / "summary.json").read_text()) if (d / "summary.json").exists() else {}
    no_data = set(summary.get("no_data", []))
    mdir = d / "matches"
    missing, bad, events, prow = [], [], [], 0
    for m in finished:
        mid = m["id"]
        if mid in no_data:
            continue
        want = [mdir / f"{mid}_matchcentre.json"] + [mdir / f"{mid}_{m[k]}_players.json" for k in ("homeTeamId", "awayTeamId")]
        for p in want:
            if not p.exists():
                missing.append(p.name)
                continue
            try:
                obj = json.loads(p.read_text())
            except Exception as ex:
                bad.append(f"{p.name}: {ex}")
                continue
            if not isinstance(obj, dict):
                bad.append(f"{p.name}: not a JSON object ({obj!r})")
                continue
            if p.name.endswith("_matchcentre.json"):
                events.append(len(obj.get("events", [])))
            else:
                prow += len(obj.get("playerTableStats", []))
    for p in d.glob("*.json"):
        try:
            json.loads(p.read_text())
        except Exception as ex:
            bad.append(f"{p.name}: {ex}")
    if not fixtures:
        bad.append("no fixtures at all (empty dump — the fixtures feed failed; delete the dir and re-run)")
    # The season tables are written by every dump-stage run; a request that failed is only
    # recorded in summary.json "errors", so check that each file is there (re-run to refetch).
    for name in SEASON_TABLES:
        if not (d / name).exists():
            missing.append(name)
    size = sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) / 1e6
    ok = not missing and not bad
    print(f"{'OK ' if ok else 'BAD'} {d}  fixtures={len(fixtures)} finished={len(finished)} "
          f"matchcentre={len(events)}{f' (+{len(no_data)} no-data)' if no_data else ''} player_rows={prow} "
          f"events={sum(events)} (min {min(events) if events else 0}, median {int(st.median(events)) if events else 0}) "
          f"{size:.0f} MB")
    if no_data:
        print(f"    no data on WhoScored for {sorted(no_data)}")
    if missing:
        print(f"    missing {len(missing)}: {missing[:6]}{' ...' if len(missing) > 6 else ''}")
    for b in bad[:10]:
        print(f"    corrupt: {b}")
    if bad and not ok:
        print("    (delete the corrupt files and re-run dump-stage; it skips files that exist)")
    return ok


def main(root: str) -> int:
    root = Path(root)
    seasons = [root] if (root / "fixtures.json").exists() else sorted(p.parent for p in root.rglob("fixtures.json"))
    if not seasons:
        print(f"no fixtures.json under {root}")
        return 1
    results = [check_season(d) for d in seasons]
    print(f"{sum(results)}/{len(results)} seasons complete")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "data"))
