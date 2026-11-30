"""Parses raw iperf/ping logs and app events into metrics. Pure Python, no Mininet.

Raw layout written by experiment.py, one folder per phase:
    results/runs/<tag>/rep<r>/<scenario>_<phase>/
        meta.json                   flows, roles, offsets, start time t0
        iperf_<i>_<src>-<dst>.log   iperf UDP server log, one line per second
        ping_<src>-<dst>.log        ping log of the probe flow
        events.csv, state.json      app output (after phase only)

Everything in the summary tables is recomputed from these files, so
`./run.sh analyse results/runs/<tag>` regenerates every table and figure.
"""
import csv
import glob
import json
import math
import os
import re

REPORT = re.compile(r"(\d+\.\d+)-\s*(\d+\.\d+) sec\s+[\d.]+ \w+\s+([\d.]+) (\w)bits/sec\s+([\d.]+) ms\s+(\d+)/\s*(\d+)")
# TCP server line: no jitter, no datagrams. One line per connection, so parallel streams are summed.
TCP_REPORT = re.compile(r"^\[\s*\d+\]\s+(\d+\.\d+)-\s*(\d+\.\d+) sec\s+[\d.]+ \w+\s+([\d.]+) (\w)bits/sec\s*$", re.M)
# TCP client line with -e: transfer, writes, retransmits (Rtry), cwnd and smoothed RTT.
TCP_CLIENT = re.compile(r"^\[\s*\d+\]\s+(\d+\.\d+)-\s*(\d+\.\d+) sec\s+([\d.]+) (\w)Bytes\s+[\d.]+ \w+/sec\s+"
                        r"\d+/\d+\s+(\d+)\s+\d+\w?/(\d+)\(\d+\) us", re.M)
MSS = re.compile(r"icwnd/mss/irtt=\d+/(\d+)/")
PING_RTT = re.compile(r"= [\d.]+/([\d.]+)/")
PING_LOSS = re.compile(r"(\d+) packets transmitted, (\d+) received")

# Metric name -> one-line meaning. The order is the order of the tables.
METRICS = {
    "goodput_total": "sum of steady-state goodput of all measured flows, Mbit/s",
    "loss_mean": "mean UDP loss over the measured flows, percent",
    "jain": "Jain fairness index of goodput (1 = equal shares)",
    "worst_goodput": "goodput of the worst measured flow, Mbit/s",
    "ping_ms": "average RTT of the probe ping, ms",
    "ping_loss": "probe ping loss, percent",
    "flood_goodput": "flood traffic that reached the victim, Mbit/s (ddos, hard)",
    "detect_s": "seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only)",
    "blocked": "flooding hosts blocked or quarantined (ddos, hard)",
    "false_pos": "non-flooding hosts blocked or quarantined (ddos, hard)",
    "quarantined": "hosts that got the soft action: a 1 Mbit/s quarantine meter (model unsure, 0.5 <= P < 0.9)",
    "hold_max": "longest hold time given to a mitigated host, s (doubles for a repeat offender)",
    "voip_goodput": "goodput of the VoIP-like legitimate host, Mbit/s (hard)",
    "heavy_goodput": "goodput of the steady heavy user, Mbit/s (burst)",
    "metered": "hosts that got a bandwidth meter (burst, police)",
    "retx": "TCP segments retransmitted, percent of segments sent (TCP flows, the TCP view of loss)",
    "tcp_rtt_ms": "smoothed TCP round-trip time of the measured TCP flows, ms",
    "util_max": "busiest fabric link, percent of capacity, mean over the steady-state rounds",
    "core_links": "directed core links carrying over 10 % load, mean over the steady-state rounds",
    "outage_s": "worst flow: longest stretch after the link failure with goodput under 10 % of before (blackout, linkfail)",
    "repath_s": "seconds from the link failure to the app's first REPATH (linkfail after only)",
    "actions": "REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app",
    "loop_ms": "mean time of one control-loop round (poll ONOS, decide, act), ms (after only)",
    "rules": "flow rules the app installed during the phase (after only)",
}
MITIGATE = ("BLOCK", "QUARANTINE")


def mbit(v, unit):
    return float(v) * {"K": 1e-3, "M": 1, "G": 1e3}.get(unit, 1e-6)


def jain(xs):
    xs = list(xs)
    return (sum(xs) ** 2) / (len(xs) * sum(x * x for x in xs)) if xs and any(xs) else 0.0


def parse_iperf(text):
    """Interval server reports (UDP or TCP): [(start s, end s, Mbit/s, lost, total)].

    Works for 1 s and 0.1 s report intervals. The whole-run summary line is dropped.
    TCP has no loss count (lost = total = 0). A TCP sender with parallel connections
    prints one line per connection: they are summed per interval.
    """
    udp = [(float(a), float(b), mbit(v, u), int(lost), int(tot))
           for a, b, v, u, _j, lost, tot in REPORT.findall(text)]
    if udp:
        return [t for t in udp if 0.05 <= t[1] - t[0] <= 1.5]
    by_start = {}
    for a, b, v, u in TCP_REPORT.findall(text):
        a, b = float(a), float(b)
        if not 0.05 <= b - a <= 1.5:
            continue
        k = round(a, 1)
        s, e, r = by_start.get(k, (a, b, 0.0))
        by_start[k] = (s, max(e, b), r + mbit(v, u))
    return [(s, e, round(r, 3), 0, 0) for _, (s, e, r) in sorted(by_start.items())]


def parse_tcp_client(text, settle, offset=0.0):
    """(retransmitted segments %, mean smoothed RTT ms) over the steady-state intervals of an
    iperf -e client log, or (None, None). Segments sent = bytes / MSS."""
    m = MSS.search(text)
    mss = int(m.group(1)) if m else 1448
    nbytes = retx = 0
    rtts = []
    for a, b, v, unit, rtry, rtt in TCP_CLIENT.findall(text):
        a, b = float(a), float(b)
        if not 0.05 <= b - a <= 1.5 or a + offset < settle:
            continue
        nbytes += float(v) * {"K": 1024, "M": 1024 ** 2, "G": 1024 ** 3}.get(unit, 1)
        retx += int(rtry)
        rtts.append(int(rtt) / 1000)
    if nbytes <= 0:
        return None, None
    return round(100 * retx / (nbytes / mss), 3), round(sum(rtts) / len(rtts), 2)


def flow_stats(ticks, settle, offset=0.0):
    """Mean goodput and loss % over ticks that start at or after `settle` s of phase time."""
    steady = [t for t in ticks if t[0] + offset >= settle]
    lost, sent = sum(t[3] for t in steady), sum(t[4] for t in steady)
    good = sum(t[2] for t in steady) / max(1, len(steady))
    return round(good, 2), round(100 * lost / max(1, sent), 2)


def parse_ping(text):
    """(average RTT ms or None, loss percent or None)."""
    m = PING_RTT.search(text)
    n = PING_LOSS.search(text)
    loss = round(100 * (1 - int(n.group(2)) / int(n.group(1))), 2) if n and int(n.group(1)) else None
    return (float(m.group(1)) if m else None), loss


def read_events(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return [dict(r, time=float(r["time"])) for r in csv.DictReader(f)]


def _read(path):
    try:
        with open(path) as f:
            return f.read()
    except FileNotFoundError:
        return ""


def phase_metrics(phase_dir):
    """(per-flow rows, metrics dict, per-second timeline) for one phase folder."""
    with open(os.path.join(phase_dir, "meta.json")) as f:
        meta = json.load(f)
    settle = meta["settle"]
    rows, timeline = [], []
    for f in meta["flows"]:
        ticks = parse_iperf(_read(os.path.join(phase_dir, f["log"])))
        good, loss = flow_stats(ticks, settle, f["offset"])
        tcp = f.get("proto") == "tcp"
        retx, trtt = (parse_tcp_client(_read(os.path.join(phase_dir, f["clog"])), settle, f["offset"])
                      if tcp and f.get("clog") else (None, None))
        rows.append(dict(flow=f"{f['src']}-{f['dst']}", role=f["role"], offered=f["rate"],
                         goodput=good, loss=None if tcp else loss, tcp=tcp, retx=retx, tcp_rtt=trtt))
        timeline += [(f"{f['src']}-{f['dst']}", f["role"], round(t[1] + f["offset"], 2), t[2]) for t in ticks]
    rtt, ploss = parse_ping(_read(os.path.join(phase_dir, meta["ping"]["log"])))
    events = read_events(os.path.join(phase_dir, "events.csv"))
    # Fairness and loss cover the flows the scenario is about: not the flood, not the bulk check.
    measured = [r for r in rows if r["role"] in ("main", "legit")]
    goods = [r["goodput"] for r in measured]
    udp = [r for r in measured if not r["tcp"]]
    tcp = [r for r in measured if r["tcp"] and r["retx"] is not None]
    m = {"goodput_total": round(sum(goods), 2),
         "loss_mean": round(sum(r["loss"] for r in udp) / len(udp), 2) if udp else None,
         "retx": round(sum(r["retx"] for r in tcp) / len(tcp), 3) if tcp else None,
         "tcp_rtt_ms": round(sum(r["tcp_rtt"] for r in tcp) / len(tcp), 1) if tcp else None,
         "jain": round(jain(goods), 3),
         "worst_goodput": min(goods) if goods else None,
         "ping_ms": rtt, "ping_loss": ploss,
         "actions": sum(1 for e in events if e["event"] in ("REROUTE", "REPATH", "METER", "QUARANTINE", "BLOCK"))}
    m.update(link_load(os.path.join(phase_dir, "util.csv"), meta["t0"] + settle, meta["t0"] + meta["duration"]))
    parts = meta["scenario"].split("+")
    if {"ddos", "hard"} & set(parts) or any(f["role"] == "flood" for f in meta["flows"]):
        flood_hosts = {f["src"] for f in meta["flows"] if f["role"] == "flood"}
        flood_start = meta["t0"] + min((f["offset"] for f in meta["flows"] if f["role"] == "flood"), default=0)
        blocks = [e for e in events if e["event"] in MITIGATE]
        hit = {e["subject"] for e in blocks}
        m["flood_goodput"] = round(sum(r["goodput"] for r in rows if r["role"] == "flood"), 2)
        m["blocked"] = len(hit & flood_hosts)
        m["false_pos"] = len(hit - flood_hosts)
        first = min((e["time"] for e in blocks if e["subject"] in flood_hosts), default=None)
        m["detect_s"] = round(first - flood_start, 2) if first is not None and meta["phase"] == "after" else None
        m["quarantined"] = len({e["subject"] for e in events if e["event"] == "QUARANTINE"})
        holds = [float(h) for e in blocks for h in re.findall(r"hold (\d+(?:\.\d+)?) s", e.get("detail") or "")]
        m["hold_max"] = max(holds) if holds else None
    if any(f["role"] == "voip" for f in meta["flows"]):
        m["voip_goodput"] = round(sum(r["goodput"] for r in rows if r["role"] == "voip"), 2)
    if "burst" in parts or "police" in parts:
        m["metered"] = len({e["subject"] for e in events if e["event"] == "METER"})
    if "burst" in parts:
        m["heavy_goodput"] = round(sum(r["goodput"] for r in rows if r["role"] == "main"), 2)
    if "linkfail" in parts and meta.get("link_fail_at") is not None:
        fail = float(meta["link_fail_at"])
        outs = [outage(parse_iperf(_read(os.path.join(phase_dir, f["log"]))), f["offset"], fail)
                for f in meta["flows"] if f["role"] == "main"]
        m["outage_s"] = max((o for o in outs if o is not None), default=None)   # None: no data before the failure
        rep = min((e["time"] for e in events if e["event"] == "REPATH"), default=None)
        m["repath_s"] = round(rep - meta["t0"] - fail, 2) if rep is not None and meta["phase"] == "after" else None
    loop = [ln.split(",") for ln in _read(os.path.join(phase_dir, "loop.csv")).splitlines() if ln.count(",") == 2]
    if loop:
        m["loop_ms"] = round(sum(float(x[1]) for x in loop) / len(loop), 1)
        m["rules"] = int(loop[-1][2])
    return rows, m, timeline


def outage(ticks, offset, fail, window=20, frac=0.1):
    """Longest unbroken stretch in [fail, fail + window) where a flow got under `frac` of its
    median goodput before the failure, in seconds.

    This is the blackout, at the resolution of the iperf reports (1 s or 0.1 s). A flow
    that keeps going at a lower rate because the fabric lost capacity is not out, and a
    single slow 0.1 s report of a TCP flow is not an outage either. iperf prints nothing
    for an interval with no packets, so a missing interval counts as out.
    """
    before = sorted(t[2] for t in ticks if 3 <= t[0] + offset < fail)
    if not before:
        return None
    dt = sorted(round(t[1] - t[0], 3) for t in ticks)[len(ticks) // 2]
    ref = before[len(before) // 2]
    end = min(fail + window, max(t[1] + offset for t in ticks))
    good = {round((t[0] + offset) / dt) for t in ticks if t[2] >= frac * ref}
    run = best = 0
    for s in range(int(math.ceil(fail / dt - 1e-9)), int(end / dt + 1e-9)):
        run = 0 if s in good else run + 1
        best = max(best, run)
    return round(best * dt, 2)


def link_load(path, t_from, t_to):
    """{util_max, core_links} from util.csv over the steady-state rounds, or {} without the file."""
    rounds = {}
    try:
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                t = float(r["time"])
                if t_from <= t <= t_to:
                    rounds.setdefault(t, []).append((r["link"], float(r["util"])))
    except FileNotFoundError:
        return {}
    if not rounds:
        return {}
    busiest = [max(u for _, u in links) for links in rounds.values()]
    core = [sum(1 for l, u in links if "c" in l and u > 0.1) for links in rounds.values()]
    return {"util_max": round(100 * sum(busiest) / len(busiest), 1),
            "core_links": round(sum(core) / len(core), 1)}


def phase_dirs(run_dir):
    """[(rep, scenario, phase, path)] sorted by rep, scenario, before/after."""
    out = []
    for meta in glob.glob(os.path.join(run_dir, "rep*", "*_*", "meta.json")):
        d = os.path.dirname(meta)
        with open(meta) as f:
            m = json.load(f)
        out.append((m["rep"], m["scenario"], m["phase"], d))
    order = {"before": 0, "after": 1}
    return sorted(out, key=lambda x: (x[0], x[1], order.get(x[2], 9)))


def mean_std(values):
    """(n, mean, sample std). std is None with fewer than 2 values. None values are skipped."""
    xs = [float(v) for v in values if v is not None]
    if not xs:
        return 0, None, None
    mu = sum(xs) / len(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / (len(xs) - 1)) if len(xs) > 1 else None
    return len(xs), round(mu, 3), (round(sd, 3) if sd is not None else None)


def aggregate(run_dir):
    """Recomputes every phase from raw logs. Returns (per-phase records, mean/std rows)."""
    records = []
    for rep, sc, ph, d in phase_dirs(run_dir):
        rows, m, _ = phase_metrics(d)
        records.append(dict(rep=rep, scenario=sc, phase=ph, dir=d, rows=rows, metrics=m))
    stats = []
    keys = sorted({(r["scenario"], r["phase"]) for r in records},
                  key=lambda k: (k[0], {"before": 0, "after": 1}.get(k[1], 9)))
    for sc, ph in keys:
        group = [r for r in records if (r["scenario"], r["phase"]) == (sc, ph)]
        for name in METRICS:
            vals = [g["metrics"].get(name) for g in group]
            if all(v is None for v in vals):
                continue
            n, mu, sd = mean_std(vals)
            stats.append(dict(scenario=sc, phase=ph, metric=name, n=n, mean=mu, std=sd))
    return records, stats


def write_tables(run_dir):
    """Writes per-rep <scenario>_summary.csv, summary_mean_std.csv and summary.md into run_dir."""
    records, stats = aggregate(run_dir)
    for rec in records:
        rep_dir = os.path.dirname(rec["dir"])
        path = os.path.join(rep_dir, f"{rec['scenario']}_summary.csv")
        new = not os.path.exists(path) or rec["phase"] == "before"
        with open(path, "w" if new else "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["phase", "flow", "role", "offered", "goodput", "loss", "ping_ms"])
            for r in rec["rows"]:
                w.writerow([rec["phase"], r["flow"], r["role"], r["offered"], r["goodput"], r["loss"],
                            rec["metrics"]["ping_ms"]])
    with open(os.path.join(run_dir, "summary_mean_std.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scenario", "phase", "metric", "n", "mean", "std"])
        for s in stats:
            w.writerow([s["scenario"], s["phase"], s["metric"], s["n"], s["mean"],
                        "" if s["std"] is None else s["std"]])
    with open(os.path.join(run_dir, "summary.md"), "w") as f:
        f.write(markdown(stats))
    return records, stats


def fmt(mu, sd):
    if mu is None:
        return "-"
    return f"{mu:g}" if sd is None else f"{mu:g} ± {sd:g}"


def markdown(stats):
    """Before/after table per scenario: mean ± std (n runs)."""
    out = ["# Results: mean ± sample standard deviation over repeat runs", ""]
    for sc in sorted({s["scenario"] for s in stats}):
        rows = [s for s in stats if s["scenario"] == sc]
        n = max(s["n"] for s in rows)
        out += [f"## {sc} ({n} run{'s' if n != 1 else ''}{', no spread with 1 run' if n == 1 else ''})", "",
                "| Metric | App off (before) | App on (after) | Meaning |", "|---|---|---|---|"]
        for name in METRICS:
            b = next((s for s in rows if s["metric"] == name and s["phase"] == "before"), None)
            a = next((s for s in rows if s["metric"] == name and s["phase"] == "after"), None)
            if not b and not a:
                continue
            cell = lambda s: fmt(s["mean"], s["std"]) if s else "-"
            out.append(f"| {name} | {cell(b)} | {cell(a)} | {METRICS[name]} |")
        out.append("")
    return "\n".join(out)
