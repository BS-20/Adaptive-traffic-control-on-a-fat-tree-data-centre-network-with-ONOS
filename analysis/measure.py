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
    "voip_goodput": "goodput of the VoIP-like legitimate host, Mbit/s (hard)",
    "heavy_goodput": "goodput of the steady heavy user, Mbit/s (burst)",
    "metered": "hosts that got a bandwidth meter (burst, police)",
    "outage_s": "worst flow: seconds after the link failure with goodput under 10 % of before (blackholed, linkfail)",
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
    """One-second server reports: [(start s, end s, Mbit/s, lost, total)]. Summary lines dropped."""
    return [(float(a), float(b), mbit(v, u), int(lost), int(tot))
            for a, b, v, u, _j, lost, tot in REPORT.findall(text)
            if 0.5 <= float(b) - float(a) <= 1.5]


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
        rows.append(dict(flow=f"{f['src']}-{f['dst']}", role=f["role"], offered=f["rate"],
                         goodput=good, loss=loss))
        timeline += [(f"{f['src']}-{f['dst']}", f["role"], round(t[1] + f["offset"], 2), t[2]) for t in ticks]
    rtt, ploss = parse_ping(_read(os.path.join(phase_dir, meta["ping"]["log"])))
    events = read_events(os.path.join(phase_dir, "events.csv"))
    # Fairness and loss cover the flows the scenario is about: not the flood, not the bulk check.
    measured = [r for r in rows if r["role"] in ("main", "legit")]
    goods = [r["goodput"] for r in measured]
    m = {"goodput_total": round(sum(goods), 2),
         "loss_mean": round(sum(r["loss"] for r in measured) / max(1, len(measured)), 2),
         "jain": round(jain(goods), 3),
         "worst_goodput": min(goods) if goods else None,
         "ping_ms": rtt, "ping_loss": ploss,
         "actions": sum(1 for e in events if e["event"] in ("REROUTE", "REPATH", "METER", "QUARANTINE", "BLOCK"))}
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
    if any(f["role"] == "voip" for f in meta["flows"]):
        m["voip_goodput"] = round(sum(r["goodput"] for r in rows if r["role"] == "voip"), 2)
    if "burst" in parts or "police" in parts:
        m["metered"] = len({e["subject"] for e in events if e["event"] == "METER"})
    if "burst" in parts:
        m["heavy_goodput"] = round(sum(r["goodput"] for r in rows if r["role"] == "main"), 2)
    if "linkfail" in parts and meta.get("link_fail_at") is not None:
        fail = float(meta["link_fail_at"])
        m["outage_s"] = max((outage(parse_iperf(_read(os.path.join(phase_dir, f["log"]))), f["offset"], fail)
                             for f in meta["flows"] if f["role"] == "main"), default=None)
        rep = min((e["time"] for e in events if e["event"] == "REPATH"), default=None)
        m["repath_s"] = round(rep - meta["t0"] - fail, 2) if rep is not None and meta["phase"] == "after" else None
    loop = [ln.split(",") for ln in _read(os.path.join(phase_dir, "loop.csv")).splitlines() if ln.count(",") == 2]
    if loop:
        m["loop_ms"] = round(sum(float(x[1]) for x in loop) / len(loop), 1)
        m["rules"] = int(loop[-1][2])
    return rows, m, timeline


def outage(ticks, offset, fail, window=20, frac=0.1):
    """Seconds in [fail, fail + window) where a flow got under `frac` of its median goodput before the failure.

    This counts blackholed seconds. A flow that keeps going at a lower rate because the
    fabric lost capacity is not out. iperf prints nothing for a second with no packets,
    so a missing second counts as an outage.
    """
    before = sorted(t[2] for t in ticks if 3 <= t[0] + offset < fail)
    if not before:
        return None
    ref = before[len(before) // 2]
    end = min(fail + window, max(t[1] + offset for t in ticks))
    good = {int(t[0] + offset) for t in ticks if t[2] >= frac * ref}
    return sum(1 for s in range(int(fail), int(end)) if s not in good)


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
