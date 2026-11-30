"""The 14 test cases for the dashboard: what each one shows, the exact commands it runs, and
which part of the fat-tree to zoom into. Commands come from traffic.py, so they are the ones
experiment.py and the live driver really type into the Mininet hosts."""
import config, demo_cmds, fattree, traffic

CASES = [
    ("TC1", "te", "Congestion: rerouting", "Traffic engineering",
     "Six 4 Mbit/s flows that ONOS's shortest-path forwarding happens to pile onto the same core links.",
     "The app sees links above 80 % and moves flows onto idle equal-cost paths. Loss and ping time drop."),
    ("TC2", "police", "Bandwidth: one greedy host", "Bandwidth control",
     "h5 sends 30 Mbit/s while h6 and h7 send 3 Mbit/s each through the same uplink.",
     "The app computes a max-min fair share and caps h5 with an OpenFlow meter. The small users recover."),
    ("TC3", "te+police", "Congestion + greedy host", "Traffic engineering + bandwidth control",
     "TC1 and TC2 at the same time.", "Both fixes work together without undoing each other."),
    ("TC4", "ddos", "DDoS: two-host flood", "DDoS detection and mitigation",
     "h19 and h20 flood server h25 with small packets from 10 s. h17 and h18 are real clients of h25 on the "
     "same edge switch (e5), so the flood squeezes them on their shared 10 Mbit/s path. "
     "h21 moves a big file at high rate as a trap for false positives.",
     "The XGBoost detector flags both flooders in about 6 s and a drop rule blocks them at their edge switch. "
     "h21 is left alone."),
    ("TC5", "ddos+te", "Flood + congestion", "DDoS + traffic engineering",
     "TC4's flood while TC1's elephant flows congest the core.", "Flooders blocked and hot links relieved."),
    ("TC6", "ddos+police", "Flood + greedy host", "DDoS + bandwidth control",
     "TC4's flood plus TC2's greedy host.", "Flooders blocked, greedy host metered, fairness restored."),
    ("TC7", "ddos+te+police", "Everything at once", "All three jobs",
     "Flood, congestion and a greedy host together.", "All three jobs act in the same 2 s control loop."),
    ("TC8", "linkfail", "Link failure", "Repath after failure",
     "TC1's traffic, then fabric link e1-a2 goes down at 20 s.",
     "The app checks the links every 0.2 s between rounds, so it repaths the flows stranded on the dead "
     "link about 0.2 s after the port goes down (1.15 s before 30 Nov)."),
    ("TC9", "burst", "Heavy user, bursty user", "Bandwidth control (no false alarms)",
     "One heavy user on an otherwise quiet network, and one user that sends in bursts.",
     "Nobody is metered: a heavy user on an idle link is not a problem."),
    ("TC10", None, "Detector comparison (offline)", "DDoS detection",
     "Four detectors (fixed rule, adaptive threshold, random forest, XGBoost) scored on 40 labelled runs, "
     "each run scored by a model trained on the other 39.",
     "XGBoost has the best F1. Runs offline, no network needed."),
    ("TC11", "hard", "Hard floods + VoIP host", "DDoS detection (hard cases)",
     "A slow 1500 pkt/s flood, a flood split over 4 hosts at 700 pkt/s each, and an innocent VoIP host "
     "sending small packets at 3100 pkt/s.",
     "Both floods caught, the VoIP host keeps its 3.15 Mbit/s."),
    ("TC12", None, "Scale to k=6", "Topology scale",
     "TC1, TC4 and TC7 on a k=6 fat-tree: 45 switches, 54 hosts.",
     "Same code, no change. The control loop stays under about 120 ms per round."),
    ("TC13", "hping", "hping3 flood (Alamri test)", "DDoS detection, another attack tool",
     "h4 floods h9 with hping3 at 10 Mbit/s from 5 s, the Alamri et al. test scaled down 50x. h1 and h2 are "
     "normal users of h9.",
     "h4 blocked in about 6 s, h1 and h2 back to full rate, no false positives."),
    ("TC14", "pulse", "Graded response: unsure senders, pulsing flood", "DDoS mitigation (quarantine, repeat offender)",
     "h11 and h12 send 1000 B UDP packets at 4 Mbit/s each to h26, which looks as much like an upload as a flood. "
     "h19 floods h25 in 12 s pulses, 20 s apart. Live runs last 40 s, so only the first pulse fits; "
     "the recorded run lasts 75 s and has both.",
     "The model is unsure about h11 and h12 (P about 0.7): they get a 1 Mbit/s quarantine meter, not a block. "
     "h19 is blocked, released when quiet, and blocked again with its hold doubled to 20 s."),
]
OFFLINE = {"TC10": ["./run.sh train results/datasets/data_full --out models",
                    "# writes models/xgb.json, models/report.md, models/metrics.json"],
           "TC12": ["./run.sh experiment --config configs/k6.json --scenario te,ddos,ddos+te+police --repeats 3"]}
RECORDED = {"hping": "tc13_hping", "pulse": "tc14_pulse"}          # anything else with a key: results/runs/final


def ip(h):
    return f"10.0.0.{int(h[1:])}"


def commands(cfg, key):
    flows, (ps, pd) = demo_cmds.scenario_plan(cfg, key)
    lines = []
    for i, f in enumerate(flows):
        f = dict(f, port=f.get("port", 5001 + i))
        log = f"iperf_{i}_{f['src']}-{f['dst']}.log"
        lines.append(f"{f['dst']}$ {traffic.server_cmd(f, log)}")
    for i, f in enumerate(flows):
        f = dict(f, port=f.get("port", 5001 + i))
        lines.append(f"{f['src']}$ {traffic.client_cmd(f, ip(f['dst']), cfg['duration'])}")
    lines.append(f"{ps}$ {traffic.ping_cmd(ip(pd), cfg, f'ping_{ps}-{pd}.log')}")
    if key == "linkfail":
        a, b = cfg["link_fail"].split(":")
        lines.append(f"# at {cfg['link_fail_at']:g} s: net.configLinkStatus('{a}', '{b}', 'down')")
    return flows, (ps, pd), lines


def focus(cfg, hosts):
    """Hosts in the test, the switches of their pods, and the core when traffic crosses pods."""
    switches, host_rows, _ = fattree.plan(cfg)
    half = cfg["k"] // 2
    edge = {h: e for h, _, _, e in host_rows}
    pod = lambda sw: (int(sw[1:]) - 1) // half + 1            # a1,a2,e1,e2 -> pod 1 at k=4
    pods = {pod(edge[h]) for h in hosts if h in edge}
    names = [s[0] for s in switches]
    nodes = set(hosts) | {n for n in names if n[0] in "ae" and pod(n) in pods}
    if len(pods) > 1:
        nodes |= {n for n in names if n.startswith("c")}
    return sorted(nodes)


def catalogue(cfg=None):
    cfg = cfg or config.defaults()
    out = []
    for tc, key, title, job, setup, expect in CASES:
        item = {"tc": tc, "key": key, "title": title, "job": job, "setup": setup, "expect": expect,
                "live": bool(key), "recorded": RECORDED.get(key, "final") if key else None}
        if key:
            flows, ping, lines = commands(cfg, key)
            hosts = sorted({h for f in flows for h in (f["src"], f["dst"])} | set(ping), key=lambda h: int(h[1:]))
            item.update(flows=[{"src": f["src"], "dst": f["dst"], "rate": f["rate"], "role": f["role"],
                                "start": f.get("offset", 0.0), "proto": f.get("proto", "udp")} for f in flows],
                        ping=list(ping), hosts=hosts, focus=focus(cfg, hosts), commands=lines,
                        duration=cfg["duration"],
                        full_run=f"./run.sh experiment --scenario {key} --repeats 3" + (" --duration 75" if key == "pulse" else ""),
                        link_fail=cfg["link_fail"].replace(":", "-") if key == "linkfail" else "")
        else:
            item.update(flows=[], hosts=[], focus=[], commands=OFFLINE[tc], full_run=OFFLINE[tc][0])
        out.append(item)
    return out
