#!/usr/bin/env python3
"""Write a batch list of the seasons in progress for every competition already in data/.

    python3 build_current_list.py --from 2026 --to 2027 --out batches/current-2026.txt
    python3 build_current_list.py --from 2027 --to 2028 --out batches/current-2027.txt   # next rollover

For each competition in data/ (from the meta.json files) it reads the tournament's seasons
whose name falls in [--from, --to] as strings ("2026" and "2026/2027" both pass 2026..2027)
and every stage of those seasons with its Opta flag and calendar, live (no page cache: a
cached page can hide a stage drawn since, e.g. a knockout round). An Opta stage that is not a
"Grp. Stages" umbrella (that aggregate repeats every group match) goes into the list when
  - it is already in data/ and its saved fixtures.json still had matches to come (status 1,
    2 or 3), i.e. it needs topping up; a stage complete on disk is left out; or
  - it is not in data/ yet and has started (calendar min <= today; --include-unstarted adds
    the rest).
Labels are <region>-<tournament>-<first year>[-<stage>], unique by construction.
About one request per competition, one per season and one per extra stage (~100 in all);
refuses while a batch unit is running (one process per IP) unless --force.
Run the list with ./start_batch.sh; re-running it later tops the seasons up.
"""
import argparse
import datetime as dt
import glob
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def slug(v: str) -> str:
    import unicodedata
    v = unicodedata.normalize("NFKD", str(v)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", v.lower()).strip("-")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="lo", required=True, help="first season name, e.g. 2026")
    ap.add_argument("--to", dest="hi", required=True, help="last season name, e.g. 2027")
    ap.add_argument("--out", required=True, help="batch list to write")
    ap.add_argument("--include-unstarted", action="store_true", help="also list stages whose first match is in the future")
    ap.add_argument("--force", action="store_true", help="run even while a batch unit is active")
    a = ap.parse_args()
    active = subprocess.run(["systemctl", "--user", "list-units", "--state=active", "--no-legend", "--plain", "whoscored-*"],
                            capture_output=True, text=True).stdout.strip()
    if active and not a.force:
        print(f"a WhoScored batch is running ({active.split()[0]}); one process per IP. Use --force to override.", file=sys.stderr)
        return 1
    from whoscored import WhoScored
    ws = WhoScored(cache_dir=None)

    comps, on_disk = {}, {}
    for mp in sorted(glob.glob(str(ROOT / "data/*/*/*/meta.json")) + glob.glob(str(ROOT / "data/*/*/*/*/meta.json"))):
        m = json.loads(Path(mp).read_text())
        comps.setdefault((m["regionId"], m["tournamentId"]), (m["regionCode"], m["tournamentName"]))
        on_disk[m["stageId"]] = Path(mp).parent
    today = dt.date.today().isoformat()
    lines, skipped, labels = [], [], set()
    for (r, t), (rcode, tname) in sorted(comps.items(), key=lambda kv: (kv[1][0], slug(kv[1][1]))):
        try:
            tp = ws.tournament_page((r, t))
        except Exception as exc:
            skipped.append(f"{rcode} {tname}: tournament page failed ({exc!r:.80})")
            continue
        for s in sorted((s for s in tp["seasons"] if a.lo <= s["name"] <= a.hi), key=lambda s: s["name"]):
            sp = ws.tournament_page((r, t), season_id=s["seasonId"])
            stages = sp["stages"] or [{"stageId": sp["stageId"], "name": ""}]
            for st in stages:
                d = sp if st["stageId"] == sp["stageId"] else ws.tournament_page((r, t), season_id=s["seasonId"], stage_id=st["stageId"])
                cal = d.get("calendar") or {}
                name = st.get("name") or ""
                what = f"{rcode} {tname} {s['name']} {name or '(single stage)'} (stage {st['stageId']})"
                if not d.get("isOptaStage"):
                    skipped.append(f"{what}: not Opta"); continue
                if name.endswith("Grp. Stages"):
                    skipped.append(f"{what}: umbrella over the group stages"); continue
                if st["stageId"] in on_disk:
                    fx = on_disk[st["stageId"]] / "fixtures.json"
                    saved = json.loads(fx.read_text()) if fx.exists() else []
                    if saved and not any(m.get("status") in (1, 2, 3) for m in saved):
                        skipped.append(f"{what}: complete on disk"); continue
                elif (cal.get("min") or "9999")[:10] > today and not a.include_unstarted:
                    skipped.append(f"{what}: starts {cal.get('min', '?')[:10]}"); continue
                suffix = slug(name)
                tslug = slug(tname)
                if suffix.startswith(tslug + "-"):
                    suffix = suffix[len(tslug) + 1:]
                elif suffix == tslug:
                    suffix = ""
                label = f"{rcode}-{tslug}-{s['name'][:4]}" + (f"-{suffix}" if suffix else "")
                base, k = label, 2
                while label in labels:
                    label, k = f"{base}-{k}", k + 1
                labels.add(label)
                lines.append(f"{st['stageId']} {r} {t} {s['seasonId']} {label}  # {tname} {s['name']} "
                             f"{name or '(single stage)'} | {cal.get('min', '?')[:10]}..{cal.get('max', '?')[:10]}")
                print(lines[-1], flush=True)
    head = [f"# Seasons {a.lo}..{a.hi} in progress of every competition in data/ that is Opta (build_current_list.py, {today}).",
            "# Opta stages with matches still to come (on disk) or started (not yet on disk); no umbrellas. Re-running it tops",
            "# the seasons up; rebuild it when knockout rounds or new seasons appear. stage region tournament season label"]
    Path(a.out).write_text("\n".join(head + lines) + "\n", encoding="utf-8")
    print(f"\nwrote {len(lines)} stages to {a.out}; skipped {len(skipped)}:")
    for sk in skipped:
        print("  " + sk)
    return 0


if __name__ == "__main__":
    sys.exit(main())
