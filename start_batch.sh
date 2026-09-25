#!/bin/bash
# Start a batch list as two systemd user units: run_batch.sh (the dumps) and
# verify_batch.sh (check_dump.py on each stage as it finishes). User units survive
# logout (Linger=yes) and the end of the terminal/Claude Code session that started them.
#
#   ./start_batch.sh batches/<name>.txt            start it
#   ./start_batch.sh batches/<name>.txt --dry-run  only run the checks and print the commands
#
# Units:  whoscored-<name>  and  whoscored-<name>-verify   (gone when they end: --collect)
# Logs:   batches/<name>.log  and  batches/<name>-verify.log   (older ones are rotated to
#         batches/<name>.<timestamp>.log first, so a re-run of the same list starts clean)
#
# Refuses to start when another whoscored-* unit is active (one process per IP), when a
# label repeats (run logs are named run-<label>.log), when a run-<label>.log of one of its
# labels is still in the project root (wrap that batch up first), or when the interpreter
# lacks curl_cffi. A user unit's default PATH finds Debian's /usr/bin/python3, which has no
# curl_cffi, so the pyenv interpreter is pinned (override with WHOSCORED_PYTHON_BIN).
set -euo pipefail
cd "$(dirname "$0")"
list=${1:?usage: ./start_batch.sh batches/<name>.txt [--dry-run]}
dry=${2:-}
[ -f "$list" ] || { echo "no such list: $list" >&2; exit 1; }
name=$(basename "$list" .txt)
bin=${WHOSCORED_PYTHON_BIN:-/home/benjamin/.pyenv/versions/3.14.5/bin}
path="$bin:/usr/local/bin:/usr/bin:/bin"

"$bin/python3" -c "import curl_cffi" 2>/dev/null \
  || { echo "$bin/python3 cannot import curl_cffi; set WHOSCORED_PYTHON_BIN to a bin dir whose python3 can" >&2; exit 1; }
lines=$(grep -v '^\s*#' "$list" | sed 's/[[:space:]]*#.*$//' | awk 'NF')
n=$(printf '%s\n' "$lines" | awk 'NF' | wc -l)
[ "$n" -gt 0 ] || { echo "$list has no runs" >&2; exit 1; }
bad=$(printf '%s\n' "$lines" | awk 'NF && NF != 5')
[ -z "$bad" ] || { echo "lines without 5 fields (stage region tournament season label):" >&2; echo "$bad" >&2; exit 1; }
dups=$(printf '%s\n' "$lines" | awk '{print $5}' | sort | uniq -d)
[ -z "$dups" ] || { echo "duplicate labels in $list (run logs would overwrite each other):" >&2; echo "$dups" >&2; exit 1; }
active=$(systemctl --user list-units --state=active --no-legend --plain 'whoscored-*' | awk '{print $1}')
[ -z "$active" ] || { echo "a WhoScored unit is already running (one process per IP): $active" >&2; exit 1; }
clash=$(printf '%s\n' "$lines" | awk '{print "run-" $5 ".log"}' | while read -r f; do [ -e "$f" ] && echo "$f"; done || true)
[ -z "$clash" ] || { echo "run logs with this list's labels are still in the project root (wrap the earlier batch up first):" >&2; echo "$clash" | head >&2; exit 1; }
other=$(find . -maxdepth 1 -name 'run-*.log' | wc -l)
[ "$other" -eq 0 ] || echo "note: $other run log(s) of an earlier batch are still in the project root (stages that crashed before writing are filed once their re-run has made the folder)"

echo "list $list: $n runs; units whoscored-$name(-verify); logs batches/$name.log, batches/$name-verify.log"
if [ "$dry" = "--dry-run" ]; then
  echo "dry run: checks passed, nothing started"
  exit 0
fi

stamp=$(date +%Y%m%d-%H%M%S)
for f in "batches/$name.log" "batches/$name-verify.log"; do
  [ -e "$f" ] && mv "$f" "${f%.log}.$stamp.log" && echo "rotated $f -> ${f%.log}.$stamp.log"
done

systemd-run --user --unit="whoscored-$name" --collect -p WorkingDirectory="$PWD" -E PATH="$path" \
  -p StandardOutput="append:$PWD/batches/$name.log" -p StandardError="append:$PWD/batches/$name.log" \
  /bin/bash ./run_batch.sh "$list"
pid=$(systemctl --user show -p MainPID --value "whoscored-$name")
[ "${pid:-0}" -gt 0 ] || { echo "batch unit did not start (MainPID=$pid)" >&2; exit 1; }
systemd-run --user --unit="whoscored-$name-verify" --collect -p WorkingDirectory="$PWD" -E PATH="$path" \
  -p StandardOutput="append:$PWD/batches/$name-verify.log" -p StandardError="append:$PWD/batches/$name-verify.log" \
  /bin/bash ./verify_batch.sh "batches/$name.log" "$pid"
echo "started. progress: python3 batch_status.py $list   when done: python3 wrapup_batch.py $list"
