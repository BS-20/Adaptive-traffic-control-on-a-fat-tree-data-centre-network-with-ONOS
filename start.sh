#!/usr/bin/env bash
# DCN Task 2: one command to start everything.
#
#   ./start.sh            opens the dashboard (http://127.0.0.1:8080). Its Setup tab runs every
#                         step from there: ONOS, the k=2 intro network, MiniEdit, Mininet Studio,
#                         the k=4 network, test cases, file transfers, compare.
#   ./start.sh check      what is installed, what is missing
#   ./start.sh setup      build the Mininet image, start ONOS (asks before anything big)
#   ./start.sh onos       start ONOS and wait until it answers
#   ./start.sh test       143 offline tests (no network needed)
#   ./start.sh run SCEN   one experiment, app off then on (te police ddos linkfail burst hard hping ...)
#   ./start.sh all        every experiment, 3 repeats (about 2 h)
#   ./start.sh results    rebuild results/RESULTS.md and the PDF report from the raw logs
#   ./start.sh menu       the old text menu
#
# Read README.md first. Nothing here needs sudo; when a step does, it prints the command.
set -uo pipefail
cd "$(dirname "$0")"

export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$( [ -d /opt/dev-sdks/playwright-browsers ] && echo /opt/dev-sdks/playwright-browsers)}"
[ -z "$PLAYWRIGHT_BROWSERS_PATH" ] && unset PLAYWRIGHT_BROWSERS_PATH
ONOS_URL=http://127.0.0.1:8181/onos/v1/devices
ONOS_RUN="docker run -d --name onos -p 8181:8181 -p 6653:6653 -p 8101:8101 -e ONOS_APPS=drivers,openflow,fwd,gui2 onosproject/onos:2.7.0"
ok()   { printf '  \033[32mok\033[0m    %s\n' "$*"; }
miss() { printf '  \033[31mmissing\033[0m %s\n' "$*"; }
say()  { printf '\n\033[1m%s\033[0m\n' "$*"; }
have() { command -v "$1" >/dev/null 2>&1; }
pyhas() { /usr/bin/python3 -c "import $1" >/dev/null 2>&1; }
onos_code() { curl -s -o /dev/null -w '%{http_code}' -u onos:rocks "$ONOS_URL" 2>/dev/null || true; }

ONOS_TAR_URL=https://repo1.maven.org/maven2/org/onosproject/onos-releases/2.7.0/onos-2.7.0.tar.gz
ONOS_HOME="${ONOS_HOME:-$(cd .. && pwd)/onos-2.7.0}"     # no-Docker ONOS lives next to task2/
docker_ok() { have docker && docker info >/dev/null 2>&1; }
image_ok()  { docker_ok && docker image inspect mininet-studio >/dev/null 2>&1; }
native_mn() { have mn; }
java11()    { have java && java -version 2>&1 | grep -q 'version "11'; }

check() {
  say "Checking this machine"
  [ -x /usr/bin/python3 ] && ok "python3 $(/usr/bin/python3 -V 2>&1 | cut -d' ' -f2)" || miss "python3: sudo apt install python3"
  pyhas pytest     && ok "pytest"     || miss "pytest (tests): sudo apt install python3-pytest"
  pyhas matplotlib && ok "matplotlib" || miss "matplotlib (figures only): sudo apt install python3-matplotlib"
  pyhas markdown && pyhas playwright && ok "markdown + playwright (PDF rebuild)" || miss "PDF rebuild only: pip install markdown playwright && python3 -m playwright install chromium"
  say "Mininet (one of the two is enough)"
  if image_ok; then ok "Docker image mininet-studio (Docker mode)"
  elif docker_ok; then miss "image mininet-studio: ./start.sh setup builds it"
  else echo "  --    no usable Docker"; fi
  native_mn && ok "Mininet installed on this machine (native mode, runs with sudo)" \
    || echo "  --    no native Mininet (for no-Docker mode: sudo apt install mininet openvswitch-switch iperf)"
  [ -S /var/run/openvswitch/db.sock ] && ok "Open vSwitch running" || miss "Open vSwitch: sudo apt install openvswitch-switch && sudo systemctl start openvswitch-switch"
  say "ONOS controller"
  if [ "$(onos_code)" = 200 ]; then ok "ONOS answers on 8181"
  elif docker_ok; then miss "ONOS not answering: ./start.sh setup starts the Docker container"
  elif [ -x "$ONOS_HOME/bin/onos-service" ]; then miss "ONOS not answering: ./start.sh setup starts $ONOS_HOME"
  else miss "ONOS: no Docker, so ./start.sh setup downloads the ONOS 2.7.0 tarball (380 MB, needs Java 11)"; fi
  [ -x "${MLPY:-$HOME/.venvs/dcn-task2/bin/python}" ] && ok "ML venv (train only)" \
    || echo "  note  retraining needs: python3 -m venv ~/.venvs/dcn-task2 && ~/.venvs/dcn-task2/bin/pip install xgboost scikit-learn numpy"
  echo
  echo "  test and replay need only python3 + pytest. demo and experiments need Mininet (Docker image or native), Open vSwitch and ONOS."
}

wait_onos() {
  printf "  waiting for ONOS (up to 3 min)"
  for _ in $(seq 90); do
    [ "$(onos_code)" = 200 ] && { echo; ok "ONOS up"; return 0; }
    printf "."; sleep 2
  done
  echo; miss "ONOS did not answer. Logs: $1"; return 1
}

start_onos() {
  if [ "$(onos_code)" = 200 ]; then ok "ONOS already up"; return 0; fi
  if docker_ok; then
    if docker ps -a --format '{{.Names}}' | grep -qx onos; then
      echo "  starting the onos container"; docker start onos >/dev/null
    else
      echo "  creating the onos container (first pull is 1.5 GB)"; $ONOS_RUN >/dev/null || return 1
    fi
    wait_onos "docker logs onos" || return 1
    # A broken ONOS store answers 200 but never shows switches. Fix: recreate the container.
    if docker logs onos 2>&1 | grep -q "Class is not registered"; then
      echo "  ONOS store is broken, recreating the container"
      docker rm -f onos >/dev/null && $ONOS_RUN >/dev/null && start_onos
    fi
    return
  fi
  # No Docker: run ONOS from its release tarball (needs Java 11).
  java11 || { miss "ONOS without Docker needs Java 11: sudo apt install openjdk-11-jdk"
    echo "  (if java shows another version: export JAVA_HOME=/usr/lib/jvm/java-11-openjdk-amd64 PATH=\$JAVA_HOME/bin:\$PATH)"; return 1; }
  if [ ! -x "$ONOS_HOME/bin/onos-service" ]; then
    read -rp "Download ONOS 2.7.0 (380 MB) to $ONOS_HOME? [y/N] " a
    [[ "$a" =~ ^[Yy] ]] || return 1
    curl -fL "$ONOS_TAR_URL" | tar -xz -C "$(dirname "$ONOS_HOME")" || return 1
  fi
  echo "  starting ONOS from $ONOS_HOME"
  ONOS_APPS=drivers,openflow,fwd,gui2 "$ONOS_HOME/bin/onos-service" start
  wait_onos "$ONOS_HOME/apache-karaf-*/data/log/karaf.log"
}

setup() {
  if docker_ok; then
    if ! image_ok; then
      read -rp "Build the Mininet image now (about 600 MB download, 5-10 min)? [y/N] " a
      [[ "$a" =~ ^[Yy] ]] && docker build -t mininet-studio -f tools/Dockerfile.mininet . || return 1
    fi
  elif native_mn; then
    ok "no Docker: using Mininet installed on this machine (runs with sudo)"
  else
    miss "neither Docker nor Mininet. Easiest: sudo apt install mininet openvswitch-switch iperf openjdk-11-jdk"; return 1
  fi
  [ -S /var/run/openvswitch/db.sock ] || { miss "Open vSwitch is not running on this machine."
    echo "  run: sudo apt install openvswitch-switch && sudo systemctl start openvswitch-switch"; return 1; }
  start_onos
}

dashboard() {
  port="${DCN_PORT:-8080}"; url="http://127.0.0.1:$port"
  mkdir -p results/runs/demo_live
  if curl -s -o /dev/null "$url/api/runs"; then
    echo "dashboard already running: $url"; xdg-open "$url" >/dev/null 2>&1 || true; return 0
  fi
  echo "dashboard: $url   (Ctrl-C here stops it; a running network keeps going until you stop it)"
  ( for _ in $(seq 40); do curl -s -o /dev/null "$url/" && break; sleep 0.25; done
    xdg-open "$url" >/dev/null 2>&1 || true ) &
  exec ./run.sh dashboard --dir results/runs/demo_live --port "$port" "$@"
}

need_net() {
  { image_ok || native_mn; } && [ -S /var/run/openvswitch/db.sock ] \
    || { echo "No Mininet (Docker image or native) or Open vSwitch not running. Run ./start.sh check."; exit 1; }
  start_onos || exit 1
}

menu() {
  cat <<'EOF'

DCN Task 2: SDN congestion, bandwidth and DDoS control on a fat-tree

  1) check     what is installed
  2) setup     Mininet (Docker image or native) + ONOS
  3) test      143 offline tests                         (no network needed)
  4) replay    dashboard with recorded runs              (no network needed)
  5) demo      live demo with attack and failure buttons (needs setup)
  6) run       one experiment, app off then on           (needs setup)
  7) all       every experiment, 3 repeats, about 2 h    (needs setup, mains power)
  8) results   rebuild RESULTS.md and the PDF report
  q) quit
EOF
  read -rp "choose: " c
  case "$c" in
    1) check ;; 2) setup ;; 3) main test ;; 4) main replay ;; 5) main demo ;;
    6) read -rp "scenario (te police te+police ddos ddos+te ddos+police ddos+te+police linkfail burst hard): " s; main run "$s" ;;
    7) main all ;; 8) main results ;; *) exit 0 ;;
  esac
}

main() {
  cmd="${1:-dashboard}"; shift || true
  case "$cmd" in
    menu)    menu ;;
    dashboard) dashboard "$@" ;;
    onos)    start_onos ;;
    check)   check ;;
    setup)   setup ;;
    test)    ./run.sh test ;;
    replay)  echo "Ctrl-C to stop"; ./run.sh dashboard "$@" ;;
    demo)    need_net; echo "open http://127.0.0.1:8080 in about 30 s  (Ctrl-C stops and cleans up)"; ./run.sh demo "$@" ;;
    run)     need_net; ./run.sh experiment --scenario "${1:?give a scenario, e.g. ./start.sh run ddos}" "${@:2}" ;;
    all)     need_net; ./run.sh experiment --scenario all --repeats 3 "$@" ;;
    results) ./run.sh report_tables && ./run.sh make_pdf docs/PROJECT_EXPLAINED.md docs/PROJECT_EXPLAINED.pdf \
               && echo "rebuilt RESULTS.md and docs/PROJECT_EXPLAINED.pdf" ;;
    -h|--help|help) sed -n 2,18p "$0" ;;
    *) echo "unknown: $cmd"; sed -n 2,18p "$0"; exit 2 ;;
  esac
}
main "$@"
