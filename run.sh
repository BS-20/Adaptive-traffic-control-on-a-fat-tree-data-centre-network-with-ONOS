#!/usr/bin/env bash
# Runs a Task 2 script. Mininet scripts run inside the mininet-studio image (no sudo needed,
# your user is in the docker group). Every config.py flag passes straight through.
#   ./run.sh bringup                              fat-tree up, ONOS discovery, pingall, meter probe
#   ./run.sh bringup --cli                        same, then the Mininet CLI
#   ./run.sh experiment --scenario te             one scenario: te | police | ddos | all
#   ./run.sh experiment --scenario all --repeats 3 --tag final
#   ./run.sh experiment --help                    list every parameter
#   ./run.sh analyse results/runs/<tag>           tables + figures from raw logs (host Python)
#   ./run.sh analyse --legacy results             figures from the 16 Nov single runs
#   ./run.sh collect --gen-runs 40 --tag data1     labelled detector data (Mininet, about 2 h)
#   ./run.sh train results/datasets/data1          TC10: train + compare detectors (host venv)
#   ./run.sh dashboard --dir results/runs/<tag>    dashboard on http://127.0.0.1:8080: live view of a run, replay, results
#   ./run.sh demo [--port 8080] [config flags]     live demo: fat-tree + app.py + demo.py in Mininet, dashboard on the host
#   ./run.sh demo-driver [config flags]           the live network alone, in the background (the dashboard's Setup tab)
#   ./run.sh demo-stop                            stop that network
#   ./run.sh test                                 offline unit tests (host Python, no ONOS)
#   ./run.sh NAME [args]                          any other script by name, host Python: report_tables, budget,
#                                                 fattree --summary, cic2019, make_pdf ...
# Scripts live in controller/ network/ analysis/ dashboard/ tools/. This file finds them and puts
# those folders on PYTHONPATH, so modules import each other by plain name.
# ONOS must already be running (docker start onos). Do not run two at once: it runs mn -c.
# No Docker / no mininet-studio image? Mininet scripts then run natively with sudo (Mininet and
# Open vSwitch installed on the machine). Force either way with DCN_NATIVE=1 or DCN_NATIVE=0.
set -euo pipefail
cd "$(dirname "$0")"
script="${1:?usage: run.sh bringup|experiment|collect|train|dashboard|demo|analyse|test|NAME [args]}"; shift
export PYTHONPATH=controller:network:analysis:dashboard   # relative: every script runs with task2/ as cwd
find_py() { local f; for f in {controller,network,analysis,dashboard,tools}/"$1".py; do [ -f "$f" ] && { echo "$f"; return; }; done
            echo "no script $1.py in controller/ network/ analysis/ dashboard/ tools/" >&2; exit 2; }
RUNNING="python3 -u [^ ]*(bringup|experiment|collect|demo)\.py"
HOSTPY=/usr/bin/python3          # has matplotlib and pytest; the Mininet image has neither
MLPY="${MLPY:-$HOME/.venvs/dcn-task2/bin/python}"   # xgboost + scikit-learn, on /home
if [ -z "${DCN_NATIVE:-}" ]; then
  if command -v docker >/dev/null 2>&1 && docker image inspect mininet-studio >/dev/null 2>&1; then DCN_NATIVE=0; else DCN_NATIVE=1; fi
fi
need_native() {   # native mode: Mininet on this machine, run as root through sudo
  command -v mn >/dev/null 2>&1 || { echo "No mininet-studio image and no native Mininet. Install: sudo apt install mininet openvswitch-switch iperf" >&2; exit 1; }
  echo "native mode (no Docker image): Mininet runs with sudo on this machine" >&2
  sudo -v || exit 1
}
case "$script" in
  test)    exec "$HOSTPY" -m pytest -q -p no:cacheprovider tests "$@" ;;
  train)   exec "$MLPY" analysis/train.py "$@" ;;
  demo-driver)
    # The live network in the background (container dcn-demo). Prints its log until it is ready, then exits;
    # the network keeps running. The dashboard's Setup tab runs this.
    code=$(curl -s -o /dev/null -w '%{http_code}' -u onos:rocks http://127.0.0.1:8181/onos/v1/devices || true)
    [ "$code" = 200 ] || { echo "ONOS does not answer on 8181 (got '$code'). Start it first: ./start.sh onos" >&2; exit 1; }
    if pgrep -f "$RUNNING" >/dev/null || docker ps -q -f name=^dcn-demo$ 2>/dev/null | grep -q .; then
      echo "a network or experiment is already running, stop it first (./run.sh demo-stop)" >&2; exit 1
    fi
    out="results/runs/demo_live/$(date +%Y-%m-%d_%H%M%S)"
    mkdir -p "$out" && : > "$out/demo_cmds.jsonl" && : > "$out/commands.jsonl" && : > "$out/driver.log"
    echo "run folder: $out"
    if [ "$DCN_NATIVE" = 1 ]; then
      sudo -n true 2>/dev/null || { echo "native Mininet needs sudo, which cannot ask for a password here. Run './run.sh demo' in a terminal" >&2; exit 1; }
      sudo -n mn -c >/dev/null 2>&1 || true
      setsid sudo -n env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PYTHONPATH" /usr/bin/python3 -u dashboard/demo.py --out "$out" "$@" > "$out/driver.log" 2>&1 < /dev/null &
      alive() { pgrep -f "dashboard/demo.py --out $out" >/dev/null; }
    else
      docker run -d --rm --name dcn-demo --privileged --net=host \
        -v /var/run/openvswitch:/var/run/openvswitch -v /lib/modules:/lib/modules:ro \
        -v "$PWD":/task2 -w /task2 -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH \
        mininet-studio sh -c 'mn -c >/dev/null 2>&1; python3 -u dashboard/demo.py "$@" & p=$!; trap "kill -TERM $p" TERM INT; wait $p; s=$?; [ $s -gt 128 ] && { wait $p; s=$?; }; chmod -R a+rwX results 2>/dev/null; mn -c >/dev/null 2>&1; exit $s' \
        demo --out "$out" "$@" >/dev/null
      (setsid docker logs -f dcn-demo > "$out/driver.log" 2>&1 < /dev/null &)
      alive() { docker ps -q -f name=^dcn-demo$ | grep -q .; }
    fi
    off=0
    for _ in $(seq 240); do
      sleep 1
      size=$(stat -c %s "$out/driver.log" 2>/dev/null || echo 0)
      [ "$size" -gt "$off" ] && { tail -c +$((off + 1)) "$out/driver.log" | head -c $((size - off)) | grep -v "quantum of class" || true; off=$size; }
      grep -q "demo ready:" "$out/driver.log" && { echo; echo "network is up. Open the Network tab."; exit 0; }
      grep -qE "demo (error|stopped):" "$out/driver.log" && { echo "the network did not come up, see $out/driver.log" >&2; exit 3; }
      alive || { echo "the driver exited, see $out/driver.log" >&2; exit 3; }
    done
    echo "not ready after 240 s, see $out/driver.log" >&2; exit 3 ;;
  demo-stop)
    d=$(ls -1dt results/runs/demo_live/*/ 2>/dev/null | head -1); d="${d%/}"
    [ -n "$d" ] && echo '{"id": "exit", "action": "shutdown"}' >> "$d/demo_cmds.jsonl" && echo "asked $d to shut down"
    if docker ps -q -f name=^dcn-demo$ 2>/dev/null | grep -q .; then
      echo "waiting for dcn-demo to stop (up to 60 s)..."
      timeout 60 docker wait dcn-demo >/dev/null 2>&1 || docker stop -t 20 dcn-demo >/dev/null 2>&1 || true
    else
      for _ in $(seq 60); do pgrep -f "dashboard/demo.py" >/dev/null || break; sleep 1; done
    fi
    [ -n "$d" ] && tail -n 4 "$d/driver.log" 2>/dev/null
    echo "network stopped"; exit 0 ;;
  demo)
    # Live demo. demo.py runs in a background Mininet container (fat-tree, app.py, the buttons' commands),
    # the dashboard runs here. Ctrl-C stops both: the driver stops flows, brings links up, cleans app rules.
    port=8080; pass=()
    while [ $# -gt 0 ]; do
      if [ "$1" = "--port" ]; then port="$2"; shift 2; else pass+=("$1"); shift; fi
    done
    code=$(curl -s -o /dev/null -w '%{http_code}' -u onos:rocks http://127.0.0.1:8181/onos/v1/devices || true)
    [ "$code" = 200 ] || { echo "ONOS does not answer on 8181 (got '$code'). Run: docker start onos" >&2; exit 1; }
    if pgrep -f "$RUNNING" >/dev/null || { [ "$DCN_NATIVE" = 0 ] && docker ps -q -f name=^dcn-demo$ | grep -q .; }; then
      echo "another Task 2 run or demo is active, stop it first" >&2; exit 1
    fi
    out="results/runs/demo_live/$(date +%Y-%m-%d_%H%M%S)"
    mkdir -p "$out" && : > "$out/demo_cmds.jsonl" && : > "$out/commands.jsonl"
    if [ "$DCN_NATIVE" = 1 ]; then
      need_native
      sudo mn -c >/dev/null 2>&1 || true
      sudo -E env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PYTHONPATH" /usr/bin/python3 -u dashboard/demo.py --out "$out" "${pass[@]}" > "$out/driver.log" 2>&1 &
      dpid=$!
      stop_native() {
        trap - EXIT INT TERM
        echo; echo "stopping the demo network (up to 60 s)..."
        echo '{"id": "exit", "action": "shutdown"}' >> "$out/demo_cmds.jsonl"
        for _ in $(seq 60); do kill -0 "$dpid" 2>/dev/null || break; sleep 1; done
        kill -0 "$dpid" 2>/dev/null && sudo kill -TERM "$dpid" 2>/dev/null
        sudo mn -c >/dev/null 2>&1 || true
        sudo chown -R "$(id -u):$(id -g)" results 2>/dev/null || true
        echo "demo stopped. Logs: $out/driver.log, $out/app.log"
      }
      trap stop_native EXIT INT TERM
      echo "demo driver starting natively (pid $dpid), run folder $out (fat-tree up in about 30 s)"
      "$HOSTPY" dashboard/dashboard.py --dir "$out" --port "$port" || true
      exit 0
    fi
    docker run -d --rm --name dcn-demo --privileged --net=host \
      -v /var/run/openvswitch:/var/run/openvswitch -v /lib/modules:/lib/modules:ro \
      -v "$PWD":/task2 -w /task2 -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH \
      mininet-studio sh -c 'mn -c >/dev/null 2>&1; python3 -u dashboard/demo.py "$@" & p=$!; trap "kill -TERM $p" TERM INT; wait $p; s=$?; [ $s -gt 128 ] && { wait $p; s=$?; }; chmod -R a+rwX results 2>/dev/null; mn -c >/dev/null 2>&1; exit $s' \
      demo --out "$out" "${pass[@]}" >/dev/null
    (docker logs -f dcn-demo > "$out/driver.log" 2>&1 &)
    stop_demo() {
      trap - EXIT INT TERM
      echo; echo "stopping the demo network (up to 60 s)..."
      echo '{"id": "exit", "action": "shutdown"}' >> "$out/demo_cmds.jsonl"
      timeout 60 docker wait dcn-demo >/dev/null 2>&1 || docker stop -t 30 dcn-demo >/dev/null 2>&1 || true
      echo "demo stopped. Logs: $out/driver.log, $out/app.log"
    }
    trap stop_demo EXIT INT TERM
    echo "demo driver starting in container dcn-demo, run folder $out (fat-tree up in about 30 s)"
    "$HOSTPY" dashboard/dashboard.py --dir "$out" --port "$port" || true
    exit 0 ;;
  bringup|experiment|collect) script=network/$script ;;      # Mininet scripts: Docker or native below
  *) f=$(find_py "$script"); exec "$HOSTPY" "$f" "$@" ;;    # everything else: host Python
esac
if pgrep -f "$RUNNING" >/dev/null; then
  echo "another Task 2 run is active, stop it first" >&2; exit 1
fi
tty=(); [ -t 0 ] && tty=(-it)
filter() { if [ -t 1 ]; then cat; else grep -v "quantum of class" || true; fi; }
if [ "$DCN_NATIVE" = 1 ]; then
  need_native
  sudo mn -c >/dev/null 2>&1 || true
  set +e
  sudo -E env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PYTHONPATH" /usr/bin/python3 -u "$script.py" "$@" 2>&1 | filter
  s=${PIPESTATUS[0]}
  sudo mn -c >/dev/null 2>&1; sudo chown -R "$(id -u):$(id -g)" results 2>/dev/null
  exit "$s"
fi
docker run --rm "${tty[@]}" --privileged --net=host \
  -v /var/run/openvswitch:/var/run/openvswitch -v /lib/modules:/lib/modules:ro \
  -v "$PWD":/task2 -w /task2 -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH \
  mininet-studio sh -c 'mn -c >/dev/null 2>&1; python3 -u "$0.py" "$@"; s=$?; chmod -R a+rwX results 2>/dev/null; mn -c >/dev/null 2>&1; exit $s' \
  "$script" "$@" 2>&1 | filter
