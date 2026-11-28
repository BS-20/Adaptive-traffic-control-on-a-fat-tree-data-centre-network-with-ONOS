"""Setup steps the dashboard can run, in viva order, and the jobs that run them.

Each step is a fixed command. The browser only ever sends a step id: it cannot
send a command line. Every job runs from task2/ with its output in
results/logs/steps/<id>.log, which the Setup view tails like a terminal.
"""
import os, signal, subprocess, threading, time, urllib.request
from base64 import b64encode

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS = os.path.join(ROOT, "results", "logs", "steps")
ONOS_DEVICES = "http://127.0.0.1:8181/onos/v1/devices"
ONOS_GUI = "http://127.0.0.1:8181/onos/ui"
STUDIO_URL = "http://127.0.0.1:8000"

# Each step shows the one command its button runs ("show"), then the bash that command runs ("code"),
# copied from start.sh / run.sh and trimmed to the lines that matter.
NET_CODE = lambda k: [
    "# run.sh demo-driver",
    "curl -u onos:rocks http://127.0.0.1:8181/onos/v1/devices || exit 1   # ONOS must answer",
    "docker ps -q -f name=^dcn-demo$ | grep -q . && exit 1               # one network at a time",
    "out=results/runs/demo_live/$(date +%Y-%m-%d_%H%M%S)",
    "docker run -d --rm --name dcn-demo --privileged --net=host \\",
    "    -v /var/run/openvswitch:/var/run/openvswitch -v \"$PWD\":/task2 -w /task2 \\",
    f"    mininet-studio python3 -u dashboard/demo.py --out \"$out\"{' --k 2' if k == 2 else ''}",
    "docker logs -f dcn-demo > \"$out/driver.log\" &",
    "# prints driver.log here until 'demo ready', then exits. The network keeps running.",
    "",
    "# dashboard/demo.py, inside container dcn-demo:",
    "#   push netcfg to ONOS -> build the fat-tree in Mininet -> wait until ONOS sees every",
    "#   switch and link -> pingall -> python3 controller/app.py --features te,police,ddos",
]

STEPS = [
    {"id": "check", "group": "Prepare", "title": "Check the machine",
     "what": "Lists what is installed. Nothing is started or changed.",
     "show": ["./start.sh check"],
     "code": ["# start.sh check(): one ok / missing line per test",
              "/usr/bin/python3 -V",
              "python3 -c 'import pytest'; python3 -c 'import matplotlib'",
              "python3 -c 'import markdown, playwright'           # PDF rebuild only",
              "docker image inspect mininet-studio                # Mininet in Docker",
              "command -v mn                                      # or Mininet on this machine",
              "test -S /var/run/openvswitch/db.sock               # Open vSwitch running",
              "curl -u onos:rocks http://127.0.0.1:8181/onos/v1/devices   # ONOS answers 200",
              "test -x ~/.venvs/dcn-task2/bin/python              # ML venv, ./run.sh train only"],
     "argv": ["./start.sh", "check"]},
    {"id": "onos", "group": "Prepare", "title": "Start the ONOS controller", "url": ONOS_GUI, "url_label": "Open the ONOS GUI",
     "what": "ONOS 2.7.0 is the SDN controller. It runs in a Docker container named onos. When it is up, "
             "'Open the ONOS GUI' shows its own topology view (log in with onos / rocks).",
     "show": ["./start.sh onos"],
     "code": ["# start.sh start_onos()",
              "if curl -u onos:rocks http://127.0.0.1:8181/onos/v1/devices; then",
              "  echo 'ONOS already up'; exit 0",
              "fi",
              "if docker ps -a --format '{{.Names}}' | grep -qx onos; then",
              "  docker start onos                     # every time after the first",
              "else",
              "  # first time only: create the container",
              "  # 8181 = GUI + REST, 6653 = OpenFlow (switches connect here), 8101 = ONOS shell",
              "  docker run -d --name onos -p 8181:8181 -p 6653:6653 -p 8101:8101 \\",
              "      -e ONOS_APPS=drivers,openflow,fwd,gui2 onosproject/onos:2.7.0",
              "fi",
              "until curl -u onos:rocks http://127.0.0.1:8181/onos/v1/devices; do sleep 2; done   # up to 3 min",
              "",
              "# Ctrl-C on the dashboard later runs: docker stop onos   (the container stays)"],
     "argv": ["./start.sh", "onos"]},
    {"id": "intro", "group": "Intro: k=2", "title": "Start a small k=2 fat-tree", "kind": "net", "k": 2,
     "what": "A tiny fat-tree to show the moving parts: 1 core switch, 2 aggregation, 2 edge switches and 8 "
             "hosts. Mininet builds it, the switches connect to ONOS over OpenFlow 1.3, then our controller "
             "app starts.",
     "show": ["./run.sh demo-driver --k 2"], "code": NET_CODE(2),
     "argv": ["./run.sh", "demo-driver", "--k", "2"]},
    {"id": "miniedit", "group": "Look at the topology", "title": "Open it in MiniEdit (Mininet's GUI)",
     "optional": True, "follow_k": True,       # --k follows the running network (k=2 or k=4), 4 when none is up
     "what": "Mininet's own editor with the fat-tree drawn in it: the same k as the network that is running, "
             "k=4 when none is. It only draws: nothing is started. Close the window when you are done.",
     "show": ["./run.sh miniedit_open --k 4"],
     "code": ["# tools/miniedit_open.py",
              "# 1. network/fattree.py builds the k=4 fat-tree and saves it as results/fattree_k4.mn",  # k rewritten per request
              "# 2. opens that file in tools/miniedit.py (Mininet's editor, Tk window)"],
     "argv": ["./run.sh", "miniedit_open", "--k", "4"]},
    {"id": "studio", "group": "Look at the topology", "title": "Open Mininet Studio", "optional": True,
     "what": "The web GUI for Mininet (github.com/Kio-pon/mininet-studio), on port 8000. It cleans Open "
             "vSwitch when it starts and stops, so it only runs while no network is up here.",
     "show": ["mininet-studio start", STUDIO_URL, "mininet-studio stop     # before starting a network here"],
     "argv": ["mininet-studio", "start"], "url": STUDIO_URL},
    {"id": "live", "group": "The real network: k=4", "title": "Start the k=4 fat-tree with our app",
     "kind": "net", "k": 4,
     "what": "The network every test case runs on: 4 core, 8 aggregation and 8 edge switches, 32 hosts, "
             "10 Mbit/s fabric links. Same steps as the k=2 network. After this, open Network or Test cases.",
     "show": ["./run.sh demo-driver"], "code": NET_CODE(4),
     "argv": ["./run.sh", "demo-driver"]},
    {"id": "stop", "group": "Finish", "title": "Stop the network",
     "what": "Stops every flow, brings links back up, stops the app and removes its rules from ONOS, then "
             "stops Mininet. ONOS keeps running. Closing the dashboard (Ctrl-C) does this too, and stops ONOS.",
     "show": ["./run.sh demo-stop"],
     "code": ["# run.sh demo-stop",
              "d=$(ls -1dt results/runs/demo_live/*/ | head -1)            # newest network run",
              "echo '{\"id\": \"exit\", \"action\": \"shutdown\"}' >> \"$d/demo_cmds.jsonl\"",
              "# demo.py reads that line: stops flows, links up, stops app.py, removes its rules, stops Mininet",
              "timeout 60 docker wait dcn-demo || docker stop -t 20 dcn-demo"],
     "argv": ["./run.sh", "demo-stop"]},
]

BY_ID = {s["id"]: s for s in STEPS}


def onos_up(timeout=1.5):
    req = urllib.request.Request(ONOS_DEVICES, headers={"Authorization": "Basic " + b64encode(b"onos:rocks").decode()})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200
    except OSError:
        return False


def container_running(name):
    try:
        out = subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", name],
                             capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return False
    return out == "true"


def network_up():
    """A network from this project is up: container dcn-demo (Docker mode), or demo.py running on this
    machine (native mode, no Docker image: run.sh starts it with sudo)."""
    if container_running("dcn-demo"):
        return True
    try:
        return subprocess.run(["pgrep", "-f", r"^\S*python3 -u dashboard/demo\.py --out"], capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def facts():
    """What is up right now. Cheap enough to poll every couple of seconds."""
    return {"onos": onos_up(), "network": network_up(), "studio": container_running("mininet-studio")}


def refuse(step, f):
    """Why a step must not start now, or None."""
    sid = step["id"]
    if step.get("kind") == "net":
        if not f["onos"]:
            return "ONOS is not answering yet. Run 'Start the ONOS controller' first"
        if f["studio"]:
            return "Mininet Studio is running and would wipe this network. Stop it first (mininet-studio stop)"
        if f["network"]:
            return "a network is already up. Stop it first"
    if sid == "studio" and f["network"]:
        return "a network is up here. Mininet Studio would wipe it, so stop the network first"
    return None


def with_k(step, k):
    """A follow_k step with --k set to the running network's k (4 when none is up)."""
    if not step.get("follow_k"):
        return step
    k = str(k or 4)
    sub = lambda x: x.replace("k=4", f"k={k}").replace("--k 4", f"--k {k}").replace("fattree_k4", f"fattree_k{k}")
    return dict(step, argv=[*step["argv"][:-1], k], show=[sub(x) for x in step["show"]],
                code=[sub(x).split("  # k rewritten")[0] for x in step.get("code", [])])


class Jobs:
    def __init__(self):
        self.jobs, self.lock = {}, threading.Lock()
        os.makedirs(LOGS, exist_ok=True)
        for f in os.listdir(LOGS):                  # a fresh dashboard starts clean: no output from last time
            if f.endswith(".log"):
                os.remove(os.path.join(LOGS, f))

    def state(self, sid):
        j = self.jobs.get(sid)
        if not j:
            return {"status": "idle"}
        rc = j["proc"].poll() if j.get("proc") else j.get("rc")
        if rc is None:
            status = "running"
        else:
            status = "done" if rc == 0 else "failed"
            j.setdefault("ended", time.time())
        return {"status": status, "rc": rc, "started": j["started"], "ended": j.get("ended"),
                "log": os.path.relpath(j["log"], ROOT)}

    def start(self, sid, k=None):
        step = BY_ID.get(sid)
        if not step:
            raise ValueError(f"no step {sid!r}")
        with self.lock:
            if self.state(sid)["status"] == "running":
                raise ValueError(f"'{step['title']}' is already running")
            why = refuse(step, facts())
            if why:
                raise ValueError(why)
            log = os.path.join(LOGS, f"{sid}.log")
            if "argv" not in step:                       # an 'open' step: the browser opens the URL
                with open(log, "w") as f:
                    f.write(f"$ open {step['url']}\n")
                self.jobs[sid] = {"proc": None, "rc": 0, "started": time.time(), "log": log}
                return self.state(sid)
            step = with_k(step, k)
            fh = open(log, "w")
            fh.write("$ " + " ".join(step["argv"]) + "\n")
            fh.flush()
            env = dict(os.environ, PYTHONUNBUFFERED="1", TERM="dumb")
            proc = subprocess.Popen(step["argv"], cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, env=env, start_new_session=True)
            self.jobs[sid] = {"proc": proc, "started": time.time(), "log": log}
            return self.state(sid)

    def stop(self, sid):
        j = self.jobs.get(sid)
        if j and j.get("proc") and j["proc"].poll() is None:
            os.killpg(j["proc"].pid, signal.SIGTERM)
        return self.state(sid)

    def text(self, sid, since=0):
        """Log text from byte offset `since`, and the new offset."""
        p = os.path.join(LOGS, f"{sid}.log")
        if sid not in BY_ID or not os.path.exists(p):
            return "", 0
        with open(p, "rb") as f:
            f.seek(max(0, since))
            data = f.read(256 * 1024)
        return data.decode("utf-8", "replace"), since + len(data)


def shutdown(jobs, say=print):
    """Ctrl-C on ./start.sh dashboard: stop running steps, the network, Mininet Studio, then ONOS.
    ONOS is stopped, not removed, so the next ./start.sh onos is a quick 'docker start onos'."""
    for sid, j in list(jobs.jobs.items()):
        if j.get("proc") and j["proc"].poll() is None:
            say(f"  stopping step {sid}")
            os.killpg(j["proc"].pid, signal.SIGTERM)
    def sh(argv, t):
        try:
            subprocess.run(argv, cwd=ROOT, timeout=t, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as e:
            say(f"  {' '.join(argv)}: {e}")
    if network_up():                                       # Docker or native: demo-stop handles both
        say("  stopping the network: ./run.sh demo-stop")
        sh(["./run.sh", "demo-stop"], 90)
    if container_running("mininet-studio"):
        say("  stopping Mininet Studio: mininet-studio stop")
        sh(["mininet-studio", "stop"], 60)
    if container_running("onos"):
        say("  stopping ONOS: docker stop onos   (kept for next time: ./start.sh onos runs docker start onos)")
        sh(["docker", "stop", "-t", "5", "onos"], 30)   # onos-service ignores SIGTERM: it always ends in a kill
    elif onos_up():                                        # ONOS from the tarball (no Docker): not ours to kill
        say("  ONOS (no Docker) is still running. Stop it with: ../onos-2.7.0/apache-karaf-*/bin/stop")
