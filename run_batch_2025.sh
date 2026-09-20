#!/bin/bash
# Sequential dump of Bundesliga, Ligue 1, Serie A 2025/26 (never parallel: one IP, one process)
cd "$(dirname "$0")"
while read stage region tourn season name; do
  echo "=== $(date -Is) start $name (stage $stage)"
  python3 whoscored.py -v --no-cache dump-stage $stage --region $region --tournament $tourn --season $season --dir data > "$name-2025.log" 2>&1
  echo "=== $(date -Is) done $name exit=$?"
done <<'LIST'
24478 81 3 10720 bundesliga
24609 74 22 10792 ligue1
24500 108 5 10732 seriea
LIST
