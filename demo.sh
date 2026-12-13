#!/usr/bin/env bash
# CocoonWeight demo - one full capture-to-report session, completely non-interactive.
#
#   bash demo.sh
#
# It builds a batch, expands three trays, records two cocoon harvests and two
# climate readings, prints the yield report and the newest-first climate log,
# then shows the local PIN gate turning write commands on and off.
# The store lives in a throwaway temp directory so the demo is safe to re-run;
# the full transcript is left in demo_output.txt next to this script.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON_BIN="${PYTHON:-python3}"
TRANSCRIPT="demo_output.txt"
WORKDIR="$(mktemp -d)"
DATA="${WORKDIR}/cocoonweight_demo.json"
start_a="$("$PYTHON_BIN" -c 'import datetime as d; print((d.date.today() - d.timedelta(days=28)).isoformat())')"
export NO_COLOR=1
: > "$TRANSCRIPT"

say() {
  printf '%s\n' "$*" | tee -a "$TRANSCRIPT"
}

run() {
  printf '$ cocoonweight %s\n' "$*" | tee -a "$TRANSCRIPT"
  "$PYTHON_BIN" cocoonweight.py --data "$DATA" "$@" 2>&1 | tee -a "$TRANSCRIPT"
}

# Expected one-line refusal: exit code 1 and nothing written.
run_expect_failure() {
  local output status
  printf '$ cocoonweight %s\n' "$*" | tee -a "$TRANSCRIPT"
  set +e
  output="$("$PYTHON_BIN" cocoonweight.py --data "$DATA" "$@" 2>&1)"
  status=$?
  set -e
  printf '%s\n' "$output" | tee -a "$TRANSCRIPT"
  if [ "$status" -eq 0 ]; then
    say "!! expected a non-zero exit, got 0 - demo aborted"
    exit 1
  fi
  say "   (exit ${status} - nothing written)"
}

say "CocoonWeight demo - rearing batch, trays, cocoon yield per tray, climate notes"
say "store for this demo: ${DATA}"
say "the real default is ./cocoonweight_data.json; --data picks a different file"
say ""

say "== 1. register a rearing batch =="
run batch add --name Spring-A --start "$start_a"
say ""

say "== 2. expand three trays from one label =="
run tray add --batch Spring-A --label T1 --count 3
run tray list --batch Spring-A
say ""

say "== 3. record cocoon harvest weights =="
run yield add --batch Spring-A --tray T1-1 --weight 118.5
run yield add --batch Spring-A --tray T1-2 --weight 132.0
say ""

say "== 4. refused input stays refused: one line, exit 1, nothing written =="
run_expect_failure yield add --batch Spring-A --tray T1-1 --weight abc
run_expect_failure yield add --batch Spring-A --tray T1-1 --weight -5
run_expect_failure tray add --batch Spring-A --label T2 --count 0
say ""

say "== 5. yield report: totals, the empty tray and the honest average =="
run yield report --batch Spring-A
say ""

say "== 6. climate notes: the heat spike warns but is still saved =="
run climate add --batch Spring-A --temp 24.5 --humidity 72 --note "morning check, leaf changed at 07:00"
run climate add --batch Spring-A --temp 33.5 --humidity 54 --note "afternoon heat spike, window opened"
run climate list --batch Spring-A
say ""

say "== 7. the local PIN gate protects writes only =="
run auth init --pin 4321
run_expect_failure tray add --batch Spring-A --label T2 --count 1
run_expect_failure tray add --batch Spring-A --label T2 --count 1 --pin 0000
run tray add --batch Spring-A --label T2 --count 1 --pin 4321
run tray list --batch Spring-A
run batch list
say ""

say "transcript: ${TRANSCRIPT}"
say "store: ${DATA} (temp directory, safe to delete)"
say "DEMO OK"
