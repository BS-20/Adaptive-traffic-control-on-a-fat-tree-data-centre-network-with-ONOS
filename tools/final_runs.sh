#!/usr/bin/env bash
# Every live result in RESULTS.md and the slides, from the current code, 3 repeats each.
# Resumable: a stage whose folder has summary.md is skipped. A half-finished folder is moved
# to _archive/partial_runs/ and that stage starts again. Needs ONOS running (./start.sh onos).
#
#   setsid nohup tools/final_runs.sh > results/logs/final_runs.log 2>&1 &
#   tail -f results/logs/final_runs.log
#
# About 2 h 45 min in all (about 2 h 10 min once final_tcp is done). Ends by rebuilding
# RESULTS.md, the slides and ../DCN_Task2.zip. Order: the new tests first (TCP, TC14), then the UDP set.
cd "$(dirname "$0")/.."
R=3
stage() {
  local tag=$1; shift
  local d=results/runs/$tag
  if [ -f "$d/summary.md" ]; then echo "=== $(date +%T) skip $tag (done)"; return; fi
  if [ -d "$d" ]; then
    mkdir -p _archive/partial_runs && mv "$d" "_archive/partial_runs/${tag}_$(date +%H%M%S)"
    echo "=== moved half-finished $tag to _archive/partial_runs"
  fi
  echo "=== $(date +%T) start $tag: $*"
  ./run.sh experiment --tag "$tag" --repeats $R "$@" 2>&1 | grep -v "quantum of class"
  echo "=== $(date +%T) end $tag, exit ${PIPESTATUS[0]}"
}
stage final_tcp  --transport tcp --scenario te,police,ddos,linkfail,ddos+te+police
stage tc14_pulse --scenario pulse --duration 75
stage final      --scenario te,police,te+police,ddos,ddos+te,ddos+police,ddos+te+police,linkfail,burst,hard
stage final_old  --scenario hard,burst --police-mode fixed --detect-mode rule
stage tc13_hping --scenario hping
stage k6         --config configs/k6.json --scenario te,ddos,ddos+te+police
./run.sh report_tables
slides/build_task2.sh
tools/package.sh
echo "=== $(date +%T) ALL DONE"
