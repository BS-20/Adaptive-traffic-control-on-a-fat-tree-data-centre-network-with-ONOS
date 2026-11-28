#!/usr/bin/env python3
"""Live demo driver. Runs inside the Mininet image through `./run.sh demo`.

Keeps the fat-tree up, runs app.py on it, and executes the dashboard's buttons:

    1. pushes the ONOS netcfg, starts the fat-tree, waits for discovery, pingall
    2. starts app.py --features te,police,ddos --out <run folder>
    3. every 0.2 s reads <run>/demo_cmds.jsonl (one JSON command per line, see demo_cmds.py)
       and starts or stops iperf flows on the hosts, or takes a fabric link down or up
    4. every second writes <run>/demo.json: driver phase, demo flows with the goodput
       their receivers measured, ping probes, links taken down, and the path of every
       host pair read from the rules installed in ONOS

All traffic is UDP iperf between emulated hosts (traffic.py builders). Nothing leaves the emulation.
Stops on {"action": "shutdown"} or SIGTERM: flows stopped, links up, app.py stopped and cleaned up, net.stop().
"""
import json, os, re, signal, subprocess, sys, time
from collections import defaultdict
import config, demo_cmds, fattree, logic, measure, traffic
from onos_client import Onos, OnosError

PORTS = range(6001, 7000)        # iperf ports of demo flows (experiments use 5001+)
SERIES = 150                     # seconds of goodput history kept per flow in demo.json
KEEP_ENDED = 60                  # an ended flow stays in demo.json this long, so charts show its tail
TCP_TICK = re.compile(r"(\d+\.\d+)-\s*(\d+\.\d+) sec\s+([\d.]+) MBytes\s+([\d.]+) Mbits/sec")
PING_SEQ = re.compile(r"icmp_seq=(\d+) .*time=([\d.]+) ms")


def short(x):
    """of:...3001 -> e1, 00:00:00:00:00:1a -> h26 (same as app.py)."""
    if x.startswith("of:"):
        v = int(x[3:], 16)
        return "cae"[v // 0x1000 - 1] + str(v % 0x1000)
    return "h%d" % int(x.replace(":", ""), 16)


def argv_of(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
    except OSError:
        return []


def iperf_pids(port):
    """PIDs of iperf processes (client or server) on exactly this port. Exact argv match, no pkill."""
    out = []
    for d in os.listdir("/proc"):
        if d.isdigit():
            a = argv_of(d)
            if a and os.path.basename(a[0]) == "iperf" and "-p" in a:
                i = a.index("-p")
                if i + 1 < len(a) and a[i + 1] == str(port):
                    out.append(int(d))
    return out


def kill(pid, name):
    """SIGTERM pid only if it still runs `name` (a PID can be reused)."""
    a = argv_of(pid)
    if a and os.path.basename(a[0]) == name:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass


def last_pid(out):
    nums = re.findall(r"\b(\d+)\b", out or "")
    return int(nums[-1]) if nums else None


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


class Driver:
    def __init__(self, cfg, out, features):
        out = os.path.abspath(out)     # host shells write the logs, so no relative paths
        self.cfg, self.out, self.features = cfg, out, features
        self.onos = Onos(cfg["onos_url"])
        self.cfg_path = os.path.join(out, "config.json")
        self.cmd_path = os.path.join(out, "demo_cmds.jsonl")
        self.logdir = os.path.join(out, "traffic")
        os.makedirs(self.logdir, exist_ok=True)
        self.net, self.app, self.app_exit, self.restarts = None, None, None, 0
        self.flows, self.probes, self.results, self.link_log = [], [], [], []
        self.down, self.paths, self.onos_health = set(), {}, {}
        self.flow_win = logic.RateWindow(window=cfg["rate_window"])
        self.cmd_pos, self.seen, self.phase, self.detail = 0, 0, "starting", ""
        self.started, self.stop_asked = time.time(), False
        self.next_paths = self.next_status = self.next_health = 0.0
        self.timers, self.scenario = [], None       # [(epoch, label, fn)], the running test case

    # Status ------------------------------------------------------------------
    def say(self, phase, detail=""):
        self.phase, self.detail = phase, detail
        print(f"*** demo {phase}: {detail}", flush=True)
        self.write_status()

    def result(self, cid, ok, msg):
        self.results = (self.results + [{"id": cid, "t": round(time.time(), 2), "ok": ok, "msg": msg}])[-20:]
        print(("ok " if ok else "refused ") + f"{cid}: {msg}", flush=True)

    def write_status(self):
        c = self.cfg
        d = fattree.dims(c)
        now = time.time()
        self.flows = [f for f in self.flows if f["status"] != "ended" or now - f["end"] < KEEP_ENDED]
        self.probes = [p for p in self.probes if p["status"] != "ended" or now - p["end"] < KEEP_ENDED]
        app_running = self.app is not None and self.app.poll() is None
        write_json(os.path.join(self.out, "demo.json"), {
            "time": now, "phase": self.phase, "detail": self.detail, "started": self.started,
            "cfg": {"k": c["k"], "hosts_per_edge": c["hosts_per_edge"], "n_hosts": d["n_hosts"],
                    "fabric_bw": c["fabric_bw"], "host_bw": c["host_bw"], "poll": c["poll"],
                    "te_high": c["te_high"], "tvc_max": c["tvc_max"], "hold": c["hold"],
                    "score_block": c["score_block"], "score_quarantine": c["score_quarantine"],
                    "features": sorted(self.features), "te_pairs": c["te_pairs"],
                    "ddos_legit": c["ddos_legit"], "link_fail": c["link_fail"]},
            "onos": self.onos_health,
            "app": {"running": app_running, "pid": self.app.pid if self.app else None,
                    "exit": None if app_running or self.app is None else self.app.poll(),
                    "restarts": self.restarts},
            "flows": [{k: v for k, v in f.items() if k not in ("server_pid", "client_pid", "log", "clog")}
                      for f in self.flows],
            "probes": [{k: v for k, v in p.items() if k not in ("pid", "log")} for p in self.probes],
            "scenario": self.scenario,
            "links_down": sorted([list(l) for l in self.down]), "link_log": self.link_log[-20:],
            "paths": self.paths, "results": self.results, "commands_seen": self.seen})

    # Bring-up ------------------------------------------------------------------
    def bring_up(self):
        c = self.cfg
        config.save(c, self.cfg_path)
        self.say("starting", "pushing netcfg, cleaning old app rules")
        self.onos.post("/network/configuration", fattree.netcfg(c))
        subprocess.run([sys.executable, "controller/app.py", "--cleanup", "--config", self.cfg_path, "--out", self.out])
        switches, _, links = fattree.plan(c)
        want = 2 * len([l for l in links if l[2] == "fabric"])
        self.net = fattree.start_net(c)
        self.net.start()
        for i in range(90):
            if self.stop_asked:
                raise SystemExit("stopped during bring-up")
            dev = sum(x["available"] for x in self.onos.get("/devices")["devices"])
            lnk = len(self.onos.get("/links")["links"])
            self.say("discovery", f"ONOS sees {dev} of {len(switches)} switches, {lnk} of {want} links ({i} s)")
            if dev == len(switches) and lnk == want:
                break
            time.sleep(1)
        else:
            raise SystemExit("ONOS did not discover the fat-tree in 90 s. Check docker logs onos "
                             "(HANDOFF.md: 'Class is not registered' means recreate the container)")
        self.say("discovery", "pingall so ONOS learns every host")
        loss = self.net.pingAll(timeout="1")
        self.say("discovery", f"pingall loss {loss} %")
        self.start_app()
        self.say("ready", f"pingall loss {loss} %, app.py running ({','.join(sorted(self.features))})")

    def start_app(self):
        log = open(os.path.join(self.out, "app.log"), "a")
        self.app = subprocess.Popen([sys.executable, "-u", "controller/app.py", "--features", ",".join(sorted(self.features)),
                                     "--out", self.out, "--config", self.cfg_path],
                                    stdout=log, stderr=subprocess.STDOUT)

    # Traffic ---------------------------------------------------------------------
    def active(self):
        return [f for f in self.flows if f["status"] in ("pending", "running")]

    def free_ports(self, n):
        used = {f["port"] for f in self.active()}
        ports = [p for p in PORTS if p not in used][:n]
        if len(ports) < n:
            raise ValueError("no free iperf ports")
        return ports

    def start_traffic(self, cmd):
        new = demo_cmds.flows_for(cmd, self.free_ports(len(cmd["pairs"])))
        demo_cmds.check_budget(self.active(), new)
        now = time.time()
        for f in new:
            dst = self.net.get(f["dst"])
            log = os.path.join(self.logdir, f"{cmd['id']}_p{f['port']}_{f['src']}-{f['dst']}.log")
            spid = last_pid(dst.cmd(traffic.server_cmd(f, log) + " echo $!"))
            start = now + max(0.5, cmd["delay"])       # server lead, then the client
            self.flows.append(dict(f, group=cmd["id"], status="pending", start=round(start, 2),
                                   end=round(start + cmd["duration"], 2), mbps=None, loss=None,
                                   series=[], log=log, server_pid=spid, pps=cmd.get("pps")))
        pairs = ", ".join(f"{f['src']}>{f['dst']}" for f in new)
        return f"{cmd['action']} {pairs} at {cmd['rate']:g} Mbit/s, {cmd['pkt']} B packets, {cmd['duration']} s"

    def run_scenario(self, cmd):
        """A whole test case on the running network: experiment.py's flows, offsets, ping and link failure."""
        if self.scenario and self.scenario["status"] == "running":
            raise ValueError(f"test case {self.scenario['key']} is still running. Stop it first")
        key, c = cmd["key"], self.cfg
        flows, (ps, pd) = demo_cmds.scenario_plan(c, key)
        ports = iter(self.free_ports(len(flows)))
        now = time.time()
        t0 = now + 1.0                                   # servers first, every client 1 s later
        for i, f in enumerate(flows):
            f = dict(f, port=next(ports), kind=f["role"])
            off, length = f.get("offset", 0.0), f.get("length") or c["duration"] - f.get("offset", 0.0)
            f.update(offset=0.0, length=length)           # the driver waits out the offset itself
            log = os.path.join(self.logdir, f"{cmd['id']}_{i}_{f['src']}-{f['dst']}.log")
            spid = last_pid(self.net.get(f["dst"]).cmd(traffic.server_cmd(f, log) + " echo $!"))
            self.flows.append(dict(f, group=cmd["id"], status="pending", start=round(t0 + off, 2),
                                   end=round(t0 + off + length, 2), mbps=None, loss=None, series=[],
                                   log=log, server_pid=spid, pps=None))
        self.probe({"id": cmd["id"], "src": ps, "dst": pd, "duration": int(c["duration"]) + 2})
        fail = c["link_fail"] if key == "linkfail" else ""
        if fail:
            a, b = fail.split(":")
            at = t0 + float(c["link_fail_at"])
            self.timers += [(at, f"link {a}-{b} down", lambda: self.link({"a": a, "b": b, "state": "down"})),
                            (t0 + c["duration"], f"link {a}-{b} up", lambda: self.link({"a": a, "b": b, "state": "up"}))]
        self.scenario = {"key": key, "group": cmd["id"], "status": "running", "start": round(t0, 2),
                         "end": round(t0 + c["duration"], 2), "flows": len(flows), "ping": [ps, pd],
                         "link_fail": fail.replace(":", "-") if fail else "",
                         "link_fail_at": round(t0 + float(c["link_fail_at"]), 2) if fail else None}
        return f"test case {key}: {len(flows)} flows for {c['duration']:g} s, ping {ps} > {pd}" + \
               (f", link {fail.replace(':', '-')} fails at {c['link_fail_at']:g} s" if fail else "")

    def transfer(self, cmd):
        """A file of size_mb MBytes over TCP. Done when the client reports the last byte."""
        port = self.free_ports(1)[0]
        now = time.time()
        base = os.path.join(self.logdir, f"{cmd['id']}_file_{cmd['src']}-{cmd['dst']}")
        f = dict(src=cmd["src"], dst=cmd["dst"], rate=0.0, pkt=1470, role="transfer", kind="transfer",
                 proto="bytes", size_mb=cmd["size_mb"], offset=0.0, length=demo_cmds.MAX_DURATION,
                 port=port, clog=base + "_client.log")
        spid = last_pid(self.net.get(f["dst"]).cmd(traffic.server_cmd(f, base + ".log") + " echo $!"))
        start = now + max(0.5, cmd["delay"])
        self.flows.append(dict(f, group=cmd["id"], status="pending", start=round(start, 2),
                               end=round(start + f["length"], 2), mbps=None, loss=None, series=[],
                               log=base + ".log", server_pid=spid, pps=None, done_s=None))
        return f"file {cmd['size_mb']:g} MB {cmd['src']} > {cmd['dst']}" + \
               (f" in {cmd['delay']:g} s" if cmd["delay"] else "")

    def read_transfer(self, f, now):
        """Per-second goodput from the server log; done_s from the client's summary line."""
        try:
            with open(f["log"]) as fh:
                ticks = [m.groups() for m in TCP_TICK.finditer(fh.read())]
        except OSError:
            ticks = []
        per_s = [t for t in ticks if float(t[1]) - float(t[0]) <= 1.01]
        f["series"] = [[round(f["start"] + float(t[1]), 2), float(t[3])] for t in per_s][-SERIES:]
        if per_s:
            f["mbps"] = float(per_s[-1][3])
        try:
            with open(f["clog"]) as fh:
                last = [m.groups() for m in TCP_TICK.finditer(fh.read())]
        except OSError:
            return
        if last:
            a, b, mb, mbps = last[-1]
            f["done_s"], f["mbps"], f["loss"] = round(float(b) - float(a), 2), float(mbps), 0.0
            self.end_flow(f, now)

    def set_app(self, state):
        running = self.app is not None and self.app.poll() is None
        if state == "on":
            if running:
                return "the controller app is already on"
            self.start_app()
            self.restarts += 1
            return "controller app on: ONOS + our app"
        if not running:
            return "the controller app is already off"
        self.app.terminate()
        try:
            self.app.wait(15)
        except subprocess.TimeoutExpired:
            self.app.kill()
        subprocess.run([sys.executable, "controller/app.py", "--cleanup", "--config", self.cfg_path, "--out", self.out])
        return "controller app off: its rules are removed, ONOS forwards on its own"

    def run_timers(self, now):
        due = [t for t in self.timers if now >= t[0]]
        self.timers = [t for t in self.timers if now < t[0]]
        for _, label, fn in due:
            try:
                fn()
                print("timer:", label, flush=True)
            except Exception as e:                       # a timer must never kill the loop
                print("timer failed:", label, e, file=sys.stderr, flush=True)
        if self.scenario and self.scenario["status"] == "running" and now >= self.scenario["end"] + 3:
            self.scenario["status"] = "done"

    def start_due(self, now):
        for f in self.flows:
            if f["status"] == "pending" and now >= f["start"]:
                src, dst = self.net.get(f["src"]), self.net.get(f["dst"])
                src.cmd(traffic.client_cmd(f, dst.IP(), f["length"]))
                f["status"], f["start"] = "running", round(now, 2)
                f["end"] = round(now + f["length"], 2)

    def end_flow(self, f, now):
        for pid in iperf_pids(f["port"]):
            kill(pid, "iperf")
        f["status"], f["end"] = "ended", round(min(f["end"], now), 2)
        if f.get("proto") != "bytes":
            self.read_goodput(f)

    def expire(self, now):
        for f in self.flows:          # iperf -t stops the client; the server goes 3 s later
            if f["status"] == "running" and now >= f["end"] + 3:
                self.end_flow(f, now)
        for p in self.probes:
            if p["status"] == "running" and now >= p["end"] + 1:
                p["status"] = "ended"
                self.read_ping(p)

    def stop(self, group=None):
        now = time.time()
        if group is None or (self.scenario and self.scenario["group"] == group):
            self.timers = []
            if self.scenario and self.scenario["status"] == "running":
                self.scenario["status"] = "stopped"
        hit = [f for f in self.active() if group is None or f["group"] == group]
        for f in hit:
            self.end_flow(f, now)
        probes = [p for p in self.probes if p["status"] == "running" and (group is None or p["group"] == group)]
        for p in probes:
            kill(p["pid"], "ping")
            p["status"], p["end"] = "ended", round(now, 2)
        return f"stopped {len(hit)} flows, {len(probes)} probes"

    def probe(self, cmd):
        for p in self.probes:          # one probe per pair: a new one replaces the old
            if p["status"] == "running" and (p["src"], p["dst"]) == (cmd["src"], cmd["dst"]):
                kill(p["pid"], "ping")
                p["status"] = "ended"
        src, dst = self.net.get(cmd["src"]), self.net.get(cmd["dst"])
        log = os.path.join(self.logdir, f"{cmd['id']}_ping_{cmd['src']}-{cmd['dst']}.log")
        pcfg = dict(self.cfg, duration=cmd["duration"])
        pid = last_pid(src.cmd(traffic.ping_cmd(dst.IP(), pcfg, log) + " echo $!"))
        now = time.time()
        self.probes.append({"group": cmd["id"], "src": cmd["src"], "dst": cmd["dst"], "start": round(now, 2),
                            "end": round(now + cmd["duration"], 2), "interval": self.cfg["ping_interval"],
                            "status": "running", "series": [], "lost": 0, "pid": pid, "log": log})
        return f"ping {cmd['src']} > {cmd['dst']} every {self.cfg['ping_interval']:g} s for {cmd['duration']} s"

    def link(self, cmd):
        a, b, state = cmd["a"], cmd["b"], cmd["state"]
        self.net.configLinkStatus(a, b, state)
        key = tuple(sorted((a, b)))
        (self.down.add if state == "down" else self.down.discard)(key)
        self.link_log.append({"t": round(time.time(), 2), "a": a, "b": b, "state": state})
        return f"link {a}-{b} {state}"

    def reset(self):
        msg = self.stop()
        for a, b in sorted(self.down):
            self.link({"a": a, "b": b, "state": "up"})
        return msg + ", every fabric link up"

    # Measurements ------------------------------------------------------------------
    def read_goodput(self, f):
        """Receiver goodput, one point per iperf report second: [epoch end of second, Mbit/s]."""
        try:
            with open(f["log"]) as fh:
                ticks = measure.parse_iperf(fh.read())
        except OSError:
            return
        f["series"] = [[round(f["start"] + t[1], 2), round(t[2], 3)] for t in ticks][-SERIES:]
        if ticks:
            lost, tot = ticks[-1][3], ticks[-1][4]
            f["mbps"], f["loss"] = round(ticks[-1][2], 3), (round(100 * lost / tot, 1) if tot else None)

    def read_ping(self, p):
        try:
            with open(p["log"]) as fh:
                hits = {int(s): float(ms) for s, ms in PING_SEQ.findall(fh.read())}
        except OSError:
            return
        if not hits:
            return
        top = max(hits)
        series = [[round(p["start"] + (s - 1) * p["interval"], 2), hits.get(s)] for s in range(1, top + 1)]
        p["series"], p["lost"] = series[-2 * SERIES:], sum(1 for s in range(1, top + 1) if s not in hits)

    def read_paths(self):
        """Path of every host pair from the rules installed in ONOS (same walk as app.py)."""
        o = self.onos
        graph = defaultdict(dict)
        for l in o.get("/links")["links"]:
            if l.get("state", "ACTIVE") == "ACTIVE":
                graph[l["src"]["device"]][l["dst"]["device"]] = str(l["src"]["port"])
        hosts = {h["mac"].lower(): (h["locations"][0]["elementId"], str(h["locations"][0]["port"]))
                 for h in o.get("/hosts")["hosts"] if h["locations"]}
        top, seen = {}, {}
        for f in o.get("/flows")["flows"]:
            crit = {c["type"]: c for c in f["selector"]["criteria"]}
            outs = [i["port"] for i in f["treatment"]["instructions"] if i["type"] == "OUTPUT"]
            if "ETH_SRC" not in crit or "ETH_DST" not in crit or not outs or not outs[0].isdigit():
                continue
            if f["priority"] >= 50000:          # app.py block rules drop, they carry no path
                continue
            self.flow_win.update(f["id"], f.get("life", 0), (f["bytes"],))
            seen[f["id"]] = True
            rate = (self.flow_win.rate(f["id"]) or (0.0,))[0] * 8
            row = {"src": crit["ETH_SRC"]["mac"].lower(), "dst": crit["ETH_DST"]["mac"].lower(),
                   "device": f["deviceId"], "port": outs[0], "rate": rate, "prio": f["priority"]}
            k = (row["src"], row["dst"], row["device"])
            if k not in top or row["prio"] > top[k]["prio"]:
                top[k] = row
        self.flow_win.forget(seen)
        prio = defaultdict(int)
        for r in top.values():
            prio[(r["src"], r["dst"])] = max(prio[(r["src"], r["dst"])], r["prio"])
        paths = {}
        for (s, d), (path, rate) in logic.pair_paths(list(top.values()), hosts, dict(graph)).items():
            paths[f"{short(s)}>{short(d)}"] = {"path": [short(x) for x in path],
                                                 "mbps": round(rate / 1e6, 2), "prio": prio[(s, d)]}
        self.paths = paths

    def read_health(self):
        try:
            dev = self.onos.get("/devices")["devices"]
            self.onos_health = {"ok": True, "devices": sum(x["available"] for x in dev),
                                "links": len(self.onos.get("/links")["links"]),
                                "hosts": len(self.onos.get("/hosts")["hosts"])}
        except (OnosError, OSError, KeyError) as e:
            self.onos_health = {"ok": False, "error": str(e)[:200]}

    # Commands ---------------------------------------------------------------------
    def read_commands(self):
        if not os.path.exists(self.cmd_path):
            return
        with open(self.cmd_path) as f:
            f.seek(self.cmd_pos)
            lines = f.readlines()
            if lines and not lines[-1].endswith("\n"):     # half-written line: read it next time
                lines.pop()
            self.cmd_pos += sum(len(l.encode()) for l in lines)
        for line in lines:
            if not line.strip():
                continue
            self.seen += 1
            cid = f"line{self.seen}"
            try:
                raw = json.loads(line)
                cid = str(raw.get("id", cid))[:40] if isinstance(raw, dict) else cid
                cmd = demo_cmds.validate(raw, self.cfg)
                cmd.setdefault("id", cid)
                self.result(cid, True, self.execute(cmd))
            except (ValueError, KeyError, TypeError) as e:
                self.result(cid, False, str(e))
            except Exception as e:           # a Mininet error must not kill the demo
                self.result(cid, False, f"{type(e).__name__}: {e}")

    def execute(self, cmd):
        a = cmd["action"]
        if a in demo_cmds.TRAFFIC:
            return self.start_traffic(cmd)
        if a == "probe":
            return self.probe(cmd)
        if a == "link":
            return self.link(cmd)
        if a == "stop":
            return self.stop(cmd.get("group"))
        if a == "reset":
            return self.reset()
        if a == "scenario":
            return self.run_scenario(cmd)
        if a == "transfer":
            return self.transfer(cmd)
        if a == "app":
            return self.set_app(cmd["state"])
        if a == "restart_app":
            if self.app and self.app.poll() is None:
                return "app.py is already running"
            self.start_app()
            self.restarts += 1
            return "app.py restarted"
        if a == "shutdown":
            self.stop_asked = True
            return "shutting down"
        raise ValueError(f"no handler for {a}")

    # Loop -------------------------------------------------------------------------
    def loop(self):
        while not self.stop_asked:
            now = time.time()
            self.read_commands()
            self.start_due(now)
            self.run_timers(now)
            self.expire(now)
            if now >= self.next_status:
                for f in self.flows:
                    if f["status"] == "running":
                        self.read_transfer(f, now) if f.get("proto") == "bytes" else self.read_goodput(f)
                for p in self.probes:
                    if p["status"] == "running":
                        self.read_ping(p)
                if self.app is not None and self.app.poll() is not None and self.phase == "ready":
                    self.say("ready", f"app.py exited with code {self.app.poll()}, see app.log. "
                                      "Restart it from the dashboard")
                self.write_status()
                self.next_status = now + 1.0
            if now >= self.next_paths:
                try:
                    self.read_paths()
                except (OnosError, OSError, KeyError) as e:
                    print("path read failed:", e, file=sys.stderr, flush=True)
                self.next_paths = now + self.cfg["poll"]
            if now >= self.next_health:
                self.read_health()
                self.next_health = now + 5.0
            time.sleep(0.2)

    def shutdown(self):
        err = self.detail if self.phase == "error" else ""
        self.say("stopping", "stopping flows, links up, stopping app.py")
        try:
            if self.net:
                self.reset()
        except Exception as e:
            print("reset failed:", e, file=sys.stderr, flush=True)
        if self.app and self.app.poll() is None:
            self.app.terminate()
            try:
                self.app.wait(15)
            except subprocess.TimeoutExpired:
                self.app.kill()
        subprocess.run([sys.executable, "controller/app.py", "--cleanup", "--config", self.cfg_path, "--out", self.out])
        if self.net:
            self.net.stop()
        self.say("stopped", "network stopped" + (f" after an error: {err}" if err else ""))


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--out", required=True, help="run folder: demo.json, state.json, events.csv, logs")
    ap.add_argument("--features", default="te,police,ddos")
    cfg, ns = config.resolve(ap=ap)
    os.makedirs(ns.out, exist_ok=True)
    from mininet.log import setLogLevel
    setLogLevel("warning")
    d = Driver(cfg, ns.out, set(ns.features.split(",")))

    def on_term(*_):
        d.stop_asked = True
    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)
    try:
        d.bring_up()
        d.loop()
    except SystemExit as e:
        d.say("error", str(e))
    except Exception as e:
        d.say("error", f"{type(e).__name__}: {e}")
        raise
    finally:
        d.shutdown()


if __name__ == "__main__":
    main()
