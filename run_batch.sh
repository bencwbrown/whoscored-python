#!/bin/bash
# Sequential dump-stage runs (never parallel: one IP, one process).
# usage: nohup ./run_batch.sh batches/<list>.txt > batches/<list>.log 2>&1 &
# list file: one run per line, "stage region tournament season label"; '#' comments ok.
cd "$(dirname "$0")"
list=${1:?list file}
grep -v '^\s*#' "$list" | sed 's/[[:space:]]*#.*$//' | while read stage region tourn season label; do
  [ -z "$stage" ] && continue
  echo "=== $(date -Is) start $label (stage $stage)"
  python3 whoscored.py -v --no-cache dump-stage $stage --region $region --tournament $tourn --season $season --dir data > "run-$label.log" 2>&1
  rc=$?  # capture now: the $(date) below would reset $? to 0
  echo "=== $(date -Is) done $label exit=$rc"
done
