#!/usr/bin/env python3
"""Demo dashboard for Task 2. Standard library only, runs on the host Python.

    ./run.sh dashboard                                 replay and results (live view if results/runs/live is running)
    ./run.sh dashboard --dir results/runs/<tag>        live view follows the newest state.json under a run
    ./run.sh demo                                      live demo: fat-tree + app.py + demo.py, then this dashboard
    ./run.sh dashboard --port 8080 --host 0.0.0.0    reachable from other machines (Setup buttons are then off)

Open http://127.0.0.1:8080 (./start.sh does). Views:
    Setup       the viva steps in order (steps.py). Each button runs one fixed command and the
                page tails its output. The browser sends only a step id, never a command line.
    Network     the live fat-tree: state.json from app.py and demo.json from demo.py. Buttons
                POST to /api/demo, validated by demo_cmds.py, appended to demo_cmds.jsonl.
    Test cases  testcases.py: what each test shows and the exact commands it runs.
    Compare     recorded app-off and app-on phases of results/runs/{final,k6,tc13_hping}, in sync.
    Results     the tables of results/RESULTS.md, with the weak spots listed.
POSTs need the X-DCN header and a localhost Host, so another web page cannot drive them.

A state.json older than STALE_S seconds is shown as stale, never as live.
"""
import argparse, csv, glob, json, os, re, signal, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import config, demo_cmds, fattree, measure, steps, testcases

HERE = os.path.dirname(os.path.abspath(__file__))       # dashboard/: page, app.js, fonts
ROOT = os.path.dirname(HERE)                             # task2/
STATIC = HERE
RUNS = os.path.join(ROOT, "results", "runs")
REPLAY_SETS = ("final", "k6", "tc13_hping")
STALE_S = 10            # state.json written longer ago than this is not live
DEMO_STALE_S = 5        # demo.json older than this: the driver is gone
HISTORY_S = 300         # seconds of features.csv history sent for the focused host
STATIC_TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                ".ttf": "font/ttf", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png"}
PING_SEQ = re.compile(r"icmp_seq=(\d+) .*time=([\d.]+) ms")


# Files ------------------------------------------------------------------------
def rel(p):
    return os.path.relpath(p, ROOT)


def read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def newest_state(root):
    """root/state.json if it exists, else the most recently written state.json below root."""
    direct = os.path.join(root, "state.json")
    if os.path.exists(direct):
        return direct
    found = glob.glob(os.path.join(root, "**", "state.json"), recursive=True)
    return max(found, key=os.path.getmtime) if found else None


def run_cfg(folder):
    """Config of a run: config.json in the folder or up to 3 parents (not above results/runs), else defaults."""
    cfg = config.defaults()
    d = os.path.abspath(folder)
    for _ in range(4):
        saved = read_json(os.path.join(d, "config.json"))
        if isinstance(saved, dict):
            cfg.update({k: v for k, v in saved.items() if k in cfg})
            break
        if d == RUNS or d == os.path.dirname(d):
            break
        d = os.path.dirname(d)
    return cfg


class Tail:
    """CSV file read incrementally: rows already parsed are kept, new lines appended."""
    lock = threading.Lock()
    cache = {}

    @classmethod
    def rows(cls, path):
        with cls.lock:
            if not os.path.exists(path):
                cls.cache.pop(path, None)
                return []
            size = os.path.getsize(path)
            pos, header, rows = cls.cache.get(path, (0, None, []))
            if size < pos:                                   # file replaced: start over
                pos, header, rows = 0, None, []
            if size > pos:
                with open(path, newline="") as f:
                    f.seek(pos)
                    chunk = f.read()
                cut = chunk.rfind("\n") + 1                  # keep a half-written last line for later
                lines = chunk[:cut].splitlines()
                pos += len(chunk[:cut].encode())
                for r in csv.reader(lines):
                    if not r:
                        continue
                    if header is None:
                        header = r
                    elif len(r) == len(header):
                        rows.append(dict(zip(header, r)))
                cls.cache[path] = (pos, header, rows)
            return rows


# Topology -----------------------------------------------------------------------
def topology(cfg):
    switches, hosts, links = fattree.plan(cfg)
    d = fattree.dims(cfg)
    half = d["k"] // 2
    sw = []
    for name, _ in switches:
        i = int(name[1:])
        pod = None if name[0] == "c" else (i - 1) // half + 1
        sw.append({"name": name, "kind": name[0], "pod": pod, "i": i})
    return {"k": d["k"], "hosts_per_edge": d["hosts_per_edge"], "switches": sw,
            "hosts": [{"name": h, "edge": e, "role": fattree.role(h, cfg)} for h, _, _, e in hosts],
            "links": [[a, b, kind] for a, b, kind in links], "fabric_bw": cfg["fabric_bw"],
            "te_high": cfg["te_high"], "tvc_max": cfg["tvc_max"], "poll": cfg["poll"],
            "score_block": cfg["score_block"], "score_quarantine": cfg["score_quarantine"]}


# Live ------------------------------------------------------------------------------
def live_dirs(root):
    """(state.json path or None, folder of demo.json or None). The newest demo run wins, so the
    map shows a network while it is still coming up, before app.py writes its first state.json."""
    if os.path.exists(os.path.join(root, "demo.json")):
        return newest_state(root), root
    demos = glob.glob(os.path.join(root, "**", "demo.json"), recursive=True)
    if demos:
        d = os.path.dirname(max(demos, key=os.path.getmtime))
        p = newest_state(d)
        return p, d
    return newest_state(root), None


def live_payload(root, focus=None, now=None):
    now = now or time.time()
    p, demo_dir = live_dirs(root)
    out = {"root": rel(root), "now": now, "state": None, "demo": None, "events": [], "history": []}
    if p:
        st = read_json(p)
        if isinstance(st, dict):
            age = now - os.path.getmtime(p)
            out.update(state=st, source=rel(os.path.dirname(p)), age=round(age, 1),
                       mode="live" if age <= STALE_S else "stale")
            rows = Tail.rows(os.path.join(os.path.dirname(p), "events.csv"))
            out["events"] = rows[-300:]
            if focus and demo_cmds.HOST.match(focus):
                hist = Tail.rows(os.path.join(os.path.dirname(p), "features.csv"))
                cut = now - HISTORY_S
                keep = []
                for r in reversed(hist):
                    t = float(r["time"])
                    if t < cut:
                        break
                    if r["host"] == focus:
                        keep.append(r)
                out["history"] = keep[::-1]
    if demo_dir:
        dj = os.path.join(demo_dir, "demo.json")
        demo = read_json(dj)
        if isinstance(demo, dict):
            demo["age"] = round(now - os.path.getmtime(dj), 1)
            demo["alive"] = demo["age"] <= DEMO_STALE_S and demo.get("phase") not in ("stopped", "error")
            out["demo"] = demo
            out["demo_dir"] = rel(demo_dir)
            out.setdefault("source", rel(demo_dir))
    out.setdefault("mode", "none")
    if out["mode"] == "none" and out["demo"] and out["demo"]["alive"]:
        out["mode"] = "starting"
    return out


# Replay -------------------------------------------------------------------------------
def list_runs(sets=REPLAY_SETS):
    out = []
    for s in sets:
        base = os.path.join(RUNS, s)
        if not os.path.isdir(base):
            continue
        cfg = run_cfg(base)
        reps = sorted(int(m.group(1)) for m in (re.match(r"rep(\d+)$", x) for x in os.listdir(base)) if m)
        scen = set()
        for r in reps:
            for x in os.listdir(os.path.join(base, f"rep{r}")):
                m = re.match(r"(.+)_(before|after)$", x)
                if m and os.path.exists(os.path.join(base, f"rep{r}", x, "meta.json")):
                    scen.add(m.group(1))
        out.append({"set": s, "path": rel(base), "k": cfg["k"], "reps": reps, "scenarios": sorted(scen),
                    "modes": {"police": cfg["police_mode"], "detect": cfg["detect_mode"]},
                    "n_hosts": fattree.dims(cfg)["n_hosts"]})
    return out


def phase_data(phase_dir, cfg):
    """Everything recorded in one phase folder, times in seconds after traffic start (meta t0)."""
    meta = read_json(os.path.join(phase_dir, "meta.json")) or {}
    t0 = float(meta.get("t0", 0))
    rows, metrics, timeline = measure.phase_metrics(phase_dir)
    series = {}
    for flow, role, t, v in timeline:
        series.setdefault(flow, {"role": role, "pts": []})["pts"].append([t, round(v, 3)])
    events = [{"t": round(float(e["time"]) - t0, 2), "feature": e["feature"], "event": e["event"],
               "subject": e["subject"], "detail": e["detail"]}
              for e in Tail.rows(os.path.join(phase_dir, "events.csv"))]
    feats = Tail.rows(os.path.join(phase_dir, "features.csv"))
    cols = [c for c in (feats[0].keys() if feats else []) if c not in ("time", "host")]
    rounds, by_t = [], {}
    for r in feats:
        t = round(float(r["time"]) - t0, 2)
        if t not in by_t:
            by_t[t] = {"t": t, "hosts": {}}
            rounds.append(by_t[t])
        by_t[t]["hosts"][r["host"]] = [r[c] if c == "status" else float(r[c]) for c in cols]
    ping, interval = [], float(cfg.get("ping_interval", 0.5))
    pl = meta.get("ping", {}).get("log")
    if pl:
        try:
            with open(os.path.join(phase_dir, pl)) as f:
                hits = {int(s): float(ms) for s, ms in PING_SEQ.findall(f.read())}
        except OSError:
            hits = {}
        top = int(cfg.get("duration", 40) / interval)
        ping = [[round((s - 1) * interval, 2), hits.get(s)] for s in range(1, max([top] + list(hits)) + 1)]
    loop = []
    try:
        with open(os.path.join(phase_dir, "loop.csv")) as f:
            for ln in f:
                x = ln.strip().split(",")
                if len(x) == 3:
                    loop.append([round(float(x[0]) - t0, 2), float(x[1]), int(x[2])])
    except OSError:
        pass
    return {"dir": rel(phase_dir), "meta": meta, "metrics": metrics, "flows": rows, "series": series,
            "events": events, "feature_cols": cols, "rounds": rounds, "ping": ping, "loop": loop,
            "recorded": {"features": bool(feats), "events": os.path.exists(os.path.join(phase_dir, "events.csv")),
                         "ping": bool(ping), "loop": bool(loop)}}


_replay_cache = {}


def replay(set_name, rep, scenario, sets=REPLAY_SETS):
    """Both phases of one recorded scenario. ValueError for anything not in the run list."""
    runs = {r["set"]: r for r in list_runs(sets)}
    if set_name not in runs:
        raise ValueError(f"unknown run set {set_name!r}")
    r = runs[set_name]
    try:
        rep = int(rep)
    except (TypeError, ValueError):
        raise ValueError("rep must be a number") from None
    if rep not in r["reps"] or scenario not in r["scenarios"]:
        raise ValueError(f"{set_name} has no rep{rep}/{scenario}")
    base = os.path.join(RUNS, set_name, f"rep{rep}")
    key = (base, scenario)
    stamp = max((os.path.getmtime(p) for p in glob.glob(os.path.join(base, scenario + "_*", "*"))), default=0)
    if key in _replay_cache and _replay_cache[key][0] == stamp:
        return _replay_cache[key][1]
    cfg = run_cfg(os.path.join(RUNS, set_name))
    out = {"set": set_name, "rep": rep, "scenario": scenario, "source": rel(base), "topology": topology(cfg),
           "cfg": {k: cfg[k] for k in ("duration", "settle", "poll", "tvc_max", "hold", "te_high",
                                         "score_block", "score_quarantine", "ping_interval", "link_fail",
                                         "link_fail_at", "police_mode", "detect_mode", "fabric_bw")},
           "phases": {}}
    for ph in ("before", "after"):
        d = os.path.join(base, f"{scenario}_{ph}")
        if os.path.exists(os.path.join(d, "meta.json")):
            out["phases"][ph] = phase_data(d, cfg)
    _replay_cache[key] = (stamp, out)
    return out


# Results --------------------------------------------------------------------------------
LOWER = ("Loss", "Ping RTT", "Ping loss", "Flood reaching", "Detection", "False positives", "Outage",
         "Loop round", "FPR", "Model FPR", "TCP retransmits", "TCP RTT", "Busiest link")
HIGHER = ("Goodput", "Jain", "Worst flow", "Flooders stopped", "Heavy user", "VoIP goodput",
          "Precision", "Recall", "F1", "Core links in use")
NUM = re.compile(r"^\s*(-?[\d.]+)\s*(?:±\s*([\d.]+))?\s*%?\s*$")


def cell(raw):
    raw = raw.strip().strip("*")
    m = NUM.match(raw)
    if m:
        return {"raw": raw, "mean": float(m.group(1)), "std": float(m.group(2)) if m.group(2) else None}
    parts = [p.strip() for p in raw.split("/")]
    if len(parts) == 3 and all(NUM.match(p) for p in parts):
        return {"raw": raw, "triple": [float(p) for p in parts]}
    return {"raw": raw}


def direction(metric):
    if metric.startswith(LOWER):
        return "lower"
    if metric.startswith(HIGHER):
        return "higher"
    return None


def verdict(metric, a, b):
    """'better', 'worse' or 'same' for going from cell a to cell b, None if not comparable."""
    d = direction(metric)
    if d is None or "mean" not in a or "mean" not in b:
        return None
    x, y = a["mean"], b["mean"]
    if abs(y - x) <= max(0.01, 0.02 * max(abs(x), abs(y))):
        return "same"
    return "better" if (y < x) == (d == "lower") else "worse"


def parse_results(path=os.path.join(ROOT, "results", "RESULTS.md")):
    """RESULTS.md as sections with typed tables, plus the weak spots found in them."""
    with open(path) as f:
        lines = f.read().splitlines()
    sections, group, cur = [], None, None
    for ln in lines:
        if ln.startswith("## "):
            group = ln[3:].strip()
            cur = {"group": group, "title": None, "text": [], "tables": []}
            sections.append(cur)
        elif ln.startswith("### "):
            cur = {"group": group, "title": ln[4:].strip(), "text": [], "tables": []}
            sections.append(cur)
        elif ln.startswith("|") and cur is not None:
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if all(re.match(r"^:?-+:?$", c) for c in cells):
                continue
            if not cur["tables"] or cur.get("_closed"):
                cur["tables"].append({"header": cells, "rows": []})
                cur["_closed"] = False
            else:
                cur["tables"][-1]["rows"].append([cells[0]] + [cell(c) for c in cells[1:]])
        elif cur is not None:
            if cur["tables"]:
                cur["_closed"] = True
            if ln.strip() and not ln.startswith("# "):
                cur["text"].append(ln.strip())
    for s in sections:
        s.pop("_closed", None)
        m = re.match(r"(TC\d+T?)\s+`([^`]+)`:?\s*(.*)", s["title"] or "")
        s["tc"], s["scenario"], s["name"] = (m.group(1), m.group(2), m.group(3)) if m else (None, None, None)
        if not s["tc"]:
            m = re.match(r"(TC\d+)", s["group"] or "")
            s["tc"] = m.group(1) if m else None
        for t in s["tables"]:
            t["metric_col"] = 1 if t["header"][0] in ("Test",) else 0
    sections = [s for s in sections if "16 Nov algorithms" not in (s["group"] or "")]   # old version: not shown
    return {"source": rel(path), "sections": sections, "weak": merge_weak(weak_spots(sections))}


def merge_weak(items):
    """One entry per (section, metric): kinds joined, so a row that is worse and noisy shows once."""
    out, seen = [], {}
    for w in items:
        k = (w["where"], w["metric"])
        if k in seen:
            seen[k]["kind"] += ", and " + w["kind"]
        else:
            seen[k] = dict(w)
            out.append(seen[k])
    return out


def weak_spots(sections):
    out = []
    for s in sections:
        where = s["title"] or s["group"]
        for t in s["tables"]:
            h = t["header"]
            if t["metric_col"] == 1 and len(h) == 4:          # TC12: Test | Metric | k=4 | k=6
                for r in t["rows"]:
                    metric, a, b = r[1]["raw"], r[2], r[3]
                    if verdict(metric, a, b) == "worse":
                        out.append({"kind": "cost at k=6", "where": where, "metric": f"{r[0]} {metric}",
                                    "a": a["raw"], "b": b["raw"], "a_label": h[2], "b_label": h[3]})
            elif len(h) == 3:                                   # Metric | App off | App on (or Old | New)
                for r in t["rows"]:
                    metric, a, b = r[0], r[1], r[2]
                    if verdict(metric, a, b) == "worse":
                        out.append({"kind": "worse with the app" if "App" in h[2] else f"worse in {h[2]}",
                                    "where": where, "metric": metric, "a": a["raw"], "b": b["raw"],
                                    "a_label": h[1], "b_label": h[2]})
                    v = verdict(metric, a, b)
                    if v in ("better", "worse") and b.get("std") and abs(b["mean"] - a["mean"]) < b["std"]:
                        out.append({"kind": "change smaller than the spread of repeats", "where": where, "metric": metric,
                                    "a": a["raw"], "b": b["raw"], "a_label": h[1], "b_label": h[2]})
            elif "Model P / R / F1" in h:                       # CIC outside check
                i = h.index("Model P / R / F1")
                for r in t["rows"]:
                    v = r[i]
                    if "triple" in v and v["triple"][1] < 0.1 and r[0] != "**all**":
                        out.append({"kind": "attack family missed", "where": where, "metric": f"{r[0]} recall",
                                    "a": "", "b": v["raw"], "a_label": "", "b_label": "model P / R / F1"})
    return out


# HTTP -------------------------------------------------------------------------------------
def seen_state(step, state, f):
    """A step that never ran from this dashboard but whose result is up anyway (ONOS already running,
    the network started from a terminal) shows as done, with a note."""
    if state["status"] != "idle":
        return state
    up = {"onos": f["onos"], "studio": f["studio"]}.get(step["id"])
    if step.get("kind") == "net":
        up = f["network"] and f.get("k") == step["k"]
    return dict(state, status="done", rc=0, note="already up") if up else state


def running_k(root):
    """k of the network that is up now, or None."""
    if not steps.network_up():
        return None
    _, demo_dir = live_dirs(root)
    demo = read_json(os.path.join(demo_dir, "demo.json")) if demo_dir else None
    return (demo or {}).get("cfg", {}).get("k")


def handler(root, sets, local=True, jobs=None):
    counter = {"n": 0}
    lock = threading.Lock()
    jobs = jobs or steps.Jobs()
    cases = testcases.catalogue()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def js(self, code, obj):
            self.send(code, json.dumps(obj, allow_nan=False, default=str))

        def do_GET(self):
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                if u.path in ("/", "/index.html"):
                    with open(os.path.join(HERE, "dashboard.html"), "rb") as f:
                        return self.send(200, f.read(), "text/html; charset=utf-8")
                if u.path.startswith("/dashboard/"):
                    return self.static(u.path[len("/dashboard/"):])
                if u.path == "/state.json":                 # old dashboard API, kept
                    p = newest_state(root)
                    if not p:
                        return self.js(404, {"error": f"no state.json under {root} yet"})
                    st = read_json(p) or {}
                    st["source"] = rel(p)
                    return self.js(200, st)
                if u.path == "/api/live":
                    return self.js(200, live_payload(root, q.get("focus")))
                if u.path == "/api/topology":
                    p, demo_dir = live_dirs(root)
                    folder = demo_dir or (os.path.dirname(p) if p else root)
                    return self.js(200, topology(run_cfg(folder)))
                if u.path == "/api/runs":
                    return self.js(200, list_runs(sets))
                if u.path == "/api/replay":
                    return self.js(200, replay(q.get("set"), q.get("rep"), q.get("scenario"), sets))
                if u.path == "/api/results":
                    return self.js(200, parse_results())
                if u.path == "/api/steps":
                    f = steps.facts()
                    _, demo_dir = live_dirs(root)
                    demo = read_json(os.path.join(demo_dir, "demo.json")) if demo_dir and f["network"] else None
                    f["k"] = (demo or {}).get("cfg", {}).get("k")
                    return self.js(200, {"facts": f, "local": local, "steps": [
                        dict({k: v for k, v in steps.with_k(st, f["k"]).items() if k != "argv"},
                             state=seen_state(st, jobs.state(st["id"]), f), blocked=steps.refuse(st, f)) for st in steps.STEPS]})
                if u.path == "/api/steps/log":
                    text, off = jobs.text(q.get("id", ""), int(q.get("since", 0) or 0))
                    return self.js(200, {"text": text, "offset": off, "state": jobs.state(q.get("id", ""))})
                if u.path == "/api/testcases":
                    return self.js(200, cases)
            except ValueError as e:
                return self.js(400, {"error": str(e)})
            self.js(404, {"error": f"no such page {u.path}"})

        def static(self, name):
            path = os.path.realpath(os.path.join(STATIC, name))
            ext = os.path.splitext(path)[1]
            if not path.startswith(STATIC + os.sep) or ext not in STATIC_TYPES or not os.path.isfile(path):
                return self.js(404, {"error": "not found"})
            with open(path, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", STATIC_TYPES[ext])
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def body(self):
            n = int(self.headers.get("Content-Length", 0) or 0)
            if n > 10000:
                raise ValueError("command too long")
            return json.loads(self.rfile.read(n) or b"{}")

        def trusted(self):
            """Custom header (a cross-site form or fetch cannot send it without a preflight, which this
            server never answers) and a localhost Host header (no DNS rebinding)."""
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            return self.headers.get("X-DCN") == "1" and host in ("127.0.0.1", "localhost")

        def do_POST(self):
            u = urlparse(self.path)
            if not self.trusted():
                return self.js(403, {"error": "refused: POSTs come only from the dashboard page on localhost"})
            try:
                cmd = self.body()
                if u.path in ("/api/steps/run", "/api/steps/stop"):
                    if not local:
                        return self.js(403, {"error": "setup steps run only when the dashboard listens on 127.0.0.1"})
                    sid = str(cmd.get("id", ""))
                    st = jobs.start(sid, running_k(root)) if u.path.endswith("run") else jobs.stop(sid)
                    return self.js(200, {"ok": True, "id": sid, "state": st})
                if u.path in ("/cmd", "/api/override"):
                    return self.override(cmd)
                if u.path == "/api/demo":
                    return self.demo(cmd)
            except ValueError as e:                       # json errors are ValueErrors too
                return self.js(400, {"error": str(e)})
            self.js(404, {"error": "no such endpoint"})

        def override(self, cmd):
            p = newest_state(root)
            if not p or time.time() - os.path.getmtime(p) > STALE_S:
                return self.js(409, {"error": "app.py is not running (no fresh state.json), nothing to override"})
            cmd = demo_cmds.validate_override(cmd, run_cfg(os.path.dirname(p)))
            with lock, open(os.path.join(os.path.dirname(p), "commands.jsonl"), "a") as f:
                f.write(json.dumps(cmd) + "\n")
            self.js(200, {"ok": True, "cmd": cmd})

        def demo(self, cmd):
            _, demo_dir = live_dirs(root)
            demo = read_json(os.path.join(demo_dir, "demo.json")) if demo_dir else None
            if not demo or time.time() - os.path.getmtime(os.path.join(demo_dir, "demo.json")) > DEMO_STALE_S:
                return self.js(409, {"error": "the demo driver is not running. Start it with ./run.sh demo"})
            if demo.get("phase") != "ready":
                return self.js(409, {"error": f"the demo network is not ready yet ({demo.get('phase')}: "
                                              f"{demo.get('detail', '')})"})
            with lock:
                counter["n"] += 1
                cmd = dict(cmd, id=f"c{int(time.time()) % 100000}-{counter['n']}")
            clean = demo_cmds.validate(cmd, run_cfg(demo_dir))
            with lock, open(os.path.join(demo_dir, "demo_cmds.jsonl"), "a") as f:
                f.write(json.dumps(clean) + "\n")
            self.js(200, {"ok": True, "id": clean["id"], "cmd": clean})
    return H


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default="results/runs/live", help="live run folder (newest state.json under it)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)   # 8000 is Mininet Studio
    ap.add_argument("--replay-sets", default=",".join(REPLAY_SETS),
                    help="run folders under results/runs offered in Replay")
    ap.add_argument("--cleanup", action="store_true",
                    help="on Ctrl-C also stop the network, Mininet Studio and ONOS (./start.sh dashboard sets it)")
    a = ap.parse_args()
    root = os.path.abspath(a.dir)
    sets = tuple(s for s in a.replay_sets.split(",") if s and re.match(r"^[\w.+-]+$", s))
    print(f"dashboard on http://{a.host}:{a.port}  (live state from {root}, replay from {', '.join(sets)})", flush=True)
    local = a.host in ("127.0.0.1", "localhost")
    jobs = steps.Jobs()
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt))
    try:
        ThreadingHTTPServer((a.host, a.port), handler(root, sets, local, jobs)).serve_forever()
    except KeyboardInterrupt:
        pass
    if a.cleanup and local:
        print("\nclosing: stopping everything the Setup tab starts (Ctrl-C again skips this)", flush=True)
        try:
            steps.shutdown(jobs, lambda m: print(m, flush=True))
        except KeyboardInterrupt:
            print("  cleanup skipped", flush=True)
    print("dashboard stopped", flush=True)


if __name__ == "__main__":
    main()
