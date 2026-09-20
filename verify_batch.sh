#!/bin/bash
# Companion to run_batch.sh: follow its log and run check_dump.py on each season as it finishes.
# usage: nohup ./verify_batch.sh batches/<list>.log [batch_pid] > batches/<list>-verify.log 2>&1 &
# Prints one "<label> exit=N warnings=W errors=E" line plus check_dump's OK/BAD line per season;
# act on BAD (delete the files it names, re-run that season's dump-stage). Stops when the batch pid is gone.
cd "$(dirname "$0")"
log=${1:?batch log}; pid=$2
tail -n +1 -F "$log" | while read -r line; do
  case "$line" in
    *" start "*)
      stage=$(echo "$line" | sed -n 's/.*(stage \([0-9]*\)).*/\1/p') ;;
    *" done "*)
      label=$(echo "$line" | awk '{print $4}'); status=$(echo "$line" | awk '{print $5}')
      w=$(grep -c ^WARNING "run-$label.log"); e=$(grep -c ^ERROR "run-$label.log")
      echo "$(date -Is) $label $status warnings=$w errors=$e"
      # the season dir is wherever dump-stage put this stage's meta.json
      season=$(grep -ls "\"stageId\": *$stage\b" data/*/*/*/meta.json data/*/*/*/*/meta.json 2>/dev/null | head -1 | xargs -r dirname)
      [ -n "$season" ] && python3 check_dump.py "$season" 2>&1 | grep -v "seasons complete" \
                       || echo "BAD  no season dir found for stage $stage ($label)"
      ;;
  esac
  if [ -n "$pid" ] && ! kill -0 "$pid" 2>/dev/null; then echo "$(date -Is) batch process gone"; break; fi
done
