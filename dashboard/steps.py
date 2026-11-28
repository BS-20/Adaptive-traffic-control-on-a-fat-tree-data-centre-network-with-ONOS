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

DEMO_DOCKER = ("docker run -d --rm --name dcn-demo --privileged --net=host -v $PWD:/task2 -w /task2 "
               "-e PYTHONPATH mininet-studio python3 -u dashboard/demo.py --out results/runs/demo_live/<time>")

STEPS = [
    {"id": "check", "group": "Prepare", "title": "Check the machine",
     "what": "Lists what is installed: Python, pytest, Docker, the mininet-studio image, Open vSwitch, ONOS. "
             "Nothing is changed.",
     "show": ["./start.sh check"],
     "argv": ["./start.sh", "check"]},
    {"id": "onos", "group": "Prepare", "title": "Start the ONOS controller",
     "what": "ONOS 2.7.0 runs in Docker with the OpenFlow, reactive forwarding (fwd) and GUI apps. "
             "The step waits until its REST API answers on port 8181.",
     "show": ["docker start onos",
              "# first time only:",
              "docker run -d --name onos -p 8181:8181 -p 6653:6653 -p 8101:8101 \\",
              "    -e ONOS_APPS=drivers,openflow,fwd,gui2 onosproject/onos:2.7.0",
              "curl -u onos:rocks http://127.0.0.1:8181/onos/v1/devices   # repeated until it answers"],
     "argv": ["./start.sh", "onos"]},
    {"id": "onos_gui", "group": "Prepare", "title": "Open the ONOS GUI", "kind": "open", "url": ONOS_GUI,
     "what": "ONOS's own web GUI, in a new tab. Log in with onos / rocks. Its topology view fills in as soon as "
             "a network is started below.",
     "show": [ONOS_GUI, "user: onos   password: rocks"]},
    {"id": "intro", "group": "Intro: k=2", "title": "Start a small k=2 fat-tree", "kind": "net", "k": 2,
     "what": "A tiny fat-tree to show the moving parts: 1 core switch, 2 aggregation, 2 edge switches and 8 "
             "hosts. Mininet builds it, the switches connect to ONOS over OpenFlow 1.3, pingall teaches ONOS "
             "every host, then our controller app starts.",
     "show": ["./run.sh demo-driver --k 2",
              DEMO_DOCKER + " --k 2",
              "# inside: push netcfg to ONOS, start Mininet, wait for discovery, pingall,",
              "#         python3 controller/app.py --features te,police,ddos"],
     "argv": ["./run.sh", "demo-driver", "--k", "2"]},
    {"id": "miniedit", "group": "Look at the topology", "title": "Open it in MiniEdit (Mininet's GUI)",
     "optional": True,
     "what": "Mininet's own editor with the k=4 fat-tree drawn in it, for a look at the layout. It only "
             "draws. Close the window when you are done.",
     "show": ["./run.sh miniedit_open --k 4",
              "# writes results/fattree_k4.mn from network/fattree.py and opens it in tools/miniedit.py"],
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
     "show": ["./run.sh demo-driver", DEMO_DOCKER,
              "# inside: push netcfg, start Mininet (20 switches, 32 hosts), wait for ONOS, pingall,",
              "#         python3 controller/app.py --features te,police,ddos"],
     "argv": ["./run.sh", "demo-driver"]},
    {"id": "stop", "group": "Finish", "title": "Stop the network",
     "what": "Stops every flow, brings links back up, stops the app and removes its rules from ONOS, then "
             "stops Mininet. ONOS keeps running.",
     "show": ["./run.sh demo-stop", "# writes {\"action\": \"shutdown\"} to the run's demo_cmds.jsonl, waits for dcn-demo"],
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


def facts():
    """What is up right now. Cheap enough to poll every couple of seconds."""
    return {"onos": onos_up(), "network": container_running("dcn-demo"), "studio": container_running("mininet-studio")}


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


class Jobs:
    def __init__(self):
        self.jobs, self.lock = {}, threading.Lock()
        os.makedirs(LOGS, exist_ok=True)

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

    def start(self, sid):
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
