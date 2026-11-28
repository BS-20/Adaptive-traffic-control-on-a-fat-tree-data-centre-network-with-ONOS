#!/usr/bin/env bash
# Task 2 pipeline, 24-25 Nov. Runs every remaining live job in order, one Mininet job at a time.
# Load shedding safe:
#  - before each step: wait for AC, or battery >= 50 % (ONOS is stopped while waiting)
#  - during a step on battery: under 20 % the step is killed, so the laptop never dies mid-run
#  - every step is short (one repeat, about 25 min max) and leaves a marker in results/logs/pipeline_done/,
#    so a rerun of this script skips finished steps. The collection resumes at its last run.
#  - repeat r of a tag runs as its own tag <tag>_s<r> with --seed r --repeats 1. That is the same
#    random stream as rep r of --seed 1 --repeats 3 (config.rng_for: seed + rep), and merge_reps
#    joins them into results/runs/<tag>/rep1..3.
# Status lines: results/logs/pipeline_status.txt. Full output: results/logs/pipeline.log.
cd "$(dirname "$0")/.."
mkdir -p results/logs/pipeline_done
ML=$HOME/.venvs/dcn-task2/bin/python
log() { echo "$(date '+%F %T') $*" | tee -a results/logs/pipeline_status.txt; }
ac() { [ "$(cat /sys/class/power_supply/A*/online 2>/dev/null | head -1)" = 1 ]; }
bat() { cat /sys/class/power_supply/BAT*/capacity 2>/dev/null | head -1; }
power_ok() { ac || [ "$(bat)" -ge 50 ]; }
wait_power() {
  power_ok && return
  log "waiting for power (battery $(bat) %)"; docker stop onos >/dev/null 2>&1
  until power_ok; do sleep 30; done; log "power ok"
}
onos_up() {
  [ "$(curl -s -o /dev/null -w '%{http_code}' -u onos:rocks http://127.0.0.1:8181/onos/v1/devices)" = 200 ] && return 0
  log "starting ONOS"; docker start onos >/dev/null
  for i in $(seq 1 60); do
    [ "$(curl -s -o /dev/null -w '%{http_code}' -u onos:rocks http://127.0.0.1:8181/onos/v1/devices)" = 200 ] && { sleep 30; log "ONOS up"; return 0; }
    sleep 5
  done
  log "ONOS did not answer"; return 1
}
kill_mininet() { docker ps -q --filter ancestor=mininet-studio | xargs -r docker kill >/dev/null 2>&1; }
# run CMD... in the background; kill it if on battery under 20 %. Returns its exit code, 99 when killed.
guarded() {
  "$@" >> results/logs/pipeline.log 2>&1 &
  local pid=$!
  while kill -0 $pid 2>/dev/null; do
    if ! ac && [ "$(bat)" -lt 20 ]; then
      log "battery $(bat) % on battery: stopping the step"; kill_mininet; kill $pid 2>/dev/null; wait $pid; return 99
    fi
    sleep 20
  done
  wait $pid
}
# step NAME DIR CMD...   DIR = output folder the command creates (moved aside on failure), or -
step() {
  local name=$1 dir=$2 fails=0 rc; shift 2
  [ -f "results/logs/pipeline_done/$name" ] && return 0
  while :; do
    wait_power
    onos_up || return 1
    log "start $name: $*"
    guarded "$@"; rc=$?
    [ $rc = 0 ] && { touch "results/logs/pipeline_done/$name"; log "ok $name"; return 0; }
    log "FAIL $name (exit $rc)"
    [ "$dir" != - ] && [ -d "$dir" ] && mv "$dir" "${dir}_failed_$(date +%H%M%S)"
    [ $rc = 99 ] && continue          # battery stop: retry when power is back, does not count
    fails=$((fails + 1)); [ $fails -ge 2 ] && return 1
  done
}
# The collection resumes: move the newest (maybe partial) run aside and start from its number.
collect_resume() {
  local d=results/datasets/data_full last n
  last=$(ls -d $d/run[0-9][0-9] 2>/dev/null | sort | tail -1)
  if [ -z "$last" ]; then n=1; else
    n=$((10#${last##*run})); mkdir -p $d/partial; mv "$last" "$d/partial/run$(printf %02d $n)_$(date +%H%M%S)"
  fi
  log "collect from run $n"
  ./run.sh collect --gen-runs 40 --gen-duration 120 --tag data_full --gen-start $n
}
# merge_reps TAG: results/runs/TAG_s1..3/rep1 -> results/runs/TAG/rep1..3 (meta.json rep rewritten)
merge_reps() {
  local tag=$1
  [ -f "results/logs/pipeline_done/merge_$tag" ] && return 0
  for s in 1 2 3; do [ -f "results/logs/pipeline_done/${tag}_s$s" ] || { log "merge $tag waits: ${tag}_s$s not done"; return 1; }; done
  python3 - "$tag" <<'EOF' && touch "results/logs/pipeline_done/merge_$1" && log "merged $1" && ./run.sh analyse "results/runs/$1" >> results/logs/pipeline.log 2>&1 && log "analysed $1"
import glob, json, os, shutil, sys
tag = sys.argv[1]; root = f"results/runs/{tag}"
os.makedirs(root, exist_ok=True)
for s in (1, 2, 3):
    src = f"results/runs/{tag}_s{s}"
    shutil.move(f"{src}/rep1", f"{root}/rep{s}")
    for m in glob.glob(f"{root}/rep{s}/*/meta.json"):
        d = json.load(open(m)); d["rep"] = s; json.dump(d, open(m, "w"), indent=1)
    with open(f"{root}/run_log.txt", "a") as out, open(f"{src}/run_log.txt") as f:
        out.write(f"=== chunk {src} (--seed {s} --repeats 1 = rep {s} of --seed 1 --repeats 3)\n" + f.read())
cfg = json.load(open(f"results/runs/{tag}_s1/config.json")); cfg["seed"], cfg["repeats"] = 1, 3
json.dump(cfg, open(f"{root}/config.json", "w"), indent=1)
EOF
}

# 1. Detector data: 40 labelled runs of 120 s. Runs 1-30 done before the 01:00 power cut.
step collect - collect_resume

# 2. TC10: train and compare detectors on our data. Keep the 24 Nov model trained on p2_data1.
[ -d models_p2_data1 ] || cp -r models models_p2_data1
if [ ! -f results/logs/pipeline_done/train ] && [ -f results/logs/pipeline_done/collect ]; then
  log "start train"
  if nice -n 5 ./run.sh train results/datasets/data_full --out models >> results/logs/pipeline.log 2>&1; then
    touch results/logs/pipeline_done/train; log "ok train"; else log "FAIL train, live runs keep the p2_data1 model"; cp models_p2_data1/* models/; fi
fi

# 3. TC8 probe: the app moves h1 and h2 onto e1-a2, so fail that link to exercise REPATH.
step probe_linkfail results/runs/probe_linkfail_e1a2 ./run.sh experiment --scenario linkfail --link-fail e1:a2 --tag probe_linkfail_e1a2
LF=e1:a1
grep -q ",REPATH," results/runs/probe_linkfail_e1a2/rep1/linkfail_after/events.csv 2>/dev/null && LF=e1:a2
log "TC8 link to fail: $LF"

# 4. TC1-TC9, TC11: the full matrix plus the new scenarios, new algorithms, 3 repeats.
for s in 1 2 3; do
  step final_s$s results/runs/final_s$s ./run.sh experiment \
    --scenario te,police,te+police,ddos,ddos+te,ddos+police,ddos+te+police,linkfail,burst,hard \
    --link-fail "$LF" --seed $s --repeats 1 --tag final_s$s
done
merge_reps final

# 5. TC9 and TC11 old versus new: the same traffic with the 16 Nov algorithms (fixed cap, fixed rule).
for s in 1 2 3; do
  step final_old_s$s results/runs/final_old_s$s ./run.sh experiment --scenario hard,burst \
    --police-mode fixed --detect-mode rule --seed $s --repeats 1 --tag final_old_s$s
done
merge_reps final_old

# 6. TC12: k=6 (45 switches, 54 hosts) on TC1, TC4, TC7. Needs 4 GB RAM free, or it is skipped.
for s in 1 2 3; do
  avail=$(awk '/MemAvailable/ {print int($2/1048576)}' /proc/meminfo)
  if [ "$avail" -lt 4 ]; then log "skip k6_s$s: only $avail GB RAM available"; continue; fi
  step k6_s$s results/runs/k6_s$s ./run.sh experiment --config configs/k6.json \
    --scenario te,ddos,ddos+te+police --seed $s --repeats 1 --tag k6_s$s
done
merge_reps k6

docker stop onos >/dev/null 2>&1
log "pipeline finished"
