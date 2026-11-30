"""Turns the config into the traffic of one scenario. Pure, so it unit-tests offline.

A flow is a dict:
    src, dst   host names
    rate       offered UDP payload rate, Mbit/s
    pkt        UDP payload per packet, bytes
    role       main | legit | bulk | flood | burst | voip
    offset     seconds after the phase starts that this flow starts
    length     seconds it runs (optional, default: until the phase ends)
    proto      udp (default) or tcp
    port       iperf port on the receiver

The ddos scenario is a benign load test. Every packet goes between emulated
Mininet hosts on the local machine. Nothing leaves the emulation.
"""
import config

BASE_PORT = 5001


PING_FROM = ("ddos", "hard", "pulse", "police", "burst", "te", "linkfail")   # a combined run keeps the probe of the first part listed here


def plan(cfg, key, clients, servers, rng):
    """Flows and probe ping of scenario `key`. Same result for the before and after phase."""
    if "+" in key:
        return combined(cfg, key, clients, servers, rng)
    names = set(clients) | set(servers)
    if key == "te":
        flows = [dict(src=s, dst=d, rate=r, role="main") for s, d, r in config.te_flows(cfg, clients, servers, rng)]
        ping = cfg["te_ping"]
    elif key == "police":
        flows = [dict(src=s, dst=d, rate=r, role="main")
                 for s, d, r in config.parse_flows(cfg["police_flows"], cfg["police_rate"])]
        ping = cfg["police_ping"]
    elif key == "ddos":
        flows = [dict(src=s, dst=d, rate=r, role="legit")
                 for s, d, r in config.parse_flows(cfg["ddos_legit"], 1.0)]
        flows += [dict(src=s, dst=d, rate=r, role="bulk")
                  for s, d, r in config.parse_flows(cfg["ddos_bulk"], 1.0)]
        flows += [dict(src=s, dst=d, rate=cfg["ddos_flood_rate"], role="flood",
                       pkt=int(cfg["ddos_flood_pkt"]), offset=float(cfg["ddos_flood_start"]))
                  for s, d, _ in config.parse_flows(cfg["ddos_flooders"], cfg["ddos_flood_rate"])]
        ping = cfg["ddos_ping"]
    elif key == "linkfail":             # TC8: the te traffic, with link_fail taken down mid-phase
        flows = [dict(src=s, dst=d, rate=r, role="main") for s, d, r in config.te_flows(cfg, clients, servers, rng)]
        ping = cfg["te_ping"]
    elif key == "burst":                # TC9: heavy user on a quiet network, bursty user
        flows = [dict(src=s, dst=d, rate=r, role="main")
                 for s, d, r in config.parse_flows(cfg["burst_heavy"], 6.0)]
        on, off = float(cfg["burst_on"]), float(cfg["burst_off"])
        for s, d, r in config.parse_flows(cfg["burst_user"], 8.0):
            t = 0.0
            while t + on <= cfg["duration"]:
                flows.append(dict(src=s, dst=d, rate=r, role="burst", offset=t, length=on))
                t += on + off
        ping = cfg["police_ping"]
    elif key == "hping":                # TC13: Alamri's hping3 test scaled down 50x
        flows = [dict(src=s, dst=d, rate=r, role="legit") for s, d, r in config.parse_flows(cfg["hping_legit"], 2.0)]
        mode = cfg["hping_mode"]
        flows += [dict(src=s, dst=d, rate=float(cfg["hping_mbps"]), role="flood", proto="hping", mode=mode,
                       pkt=HPING_WIRE[mode],
                       offset=float(cfg["hping_start"]), dport=int(cfg["hping_dport"]),
                       count_s=cfg["duration"] + cfg["drain"] + cfg["server_lead"] + 2)
                  for s, d, _ in config.parse_flows(cfg["hping_attack"], 1.0)]
        ping = cfg["hping_ping"]
    elif key == "pulse":                # TC14: quarantine, and a repeat offender's doubled hold
        flows = [dict(src=s, dst=d, rate=r, role="legit") for s, d, r in config.parse_flows(cfg["pulse_legit"], 2.0)]
        start, on, off = float(cfg["pulse_start"]), float(cfg["pulse_on"]), float(cfg["pulse_off"])
        for s, d, _ in config.parse_flows(cfg["pulse_flooder"], 1.0):
            t = start
            while t + on <= cfg["duration"]:
                flows.append(dict(src=s, dst=d, rate=cfg["ddos_flood_rate"], role="flood",
                                  pkt=int(cfg["ddos_flood_pkt"]), offset=t, length=on))
                t += on + off
        gp = int(cfg["grey_pkt"])
        flows += [dict(src=s, dst=d, rate=pps_rate(cfg["grey_pps"], gp), role="flood", pkt=gp, offset=start)
                  for s, d, _ in config.parse_flows(cfg["pulse_grey"], 1.0)]
        ping = cfg["pulse_ping"]
    elif key == "hard":                 # TC11: low-rate flood, distributed flood, VoIP-like normal host
        start = float(cfg["hard_start"])
        flows = [dict(src=s, dst=d, rate=r, role="legit") for s, d, r in config.parse_flows(cfg["hard_legit"], 2.0)]
        flows += [dict(src=s, dst=d, rate=r, role="voip", pkt=int(cfg["hard_voip_pkt"]))
                  for s, d, r in config.parse_flows(cfg["hard_voip"], 3.0)]
        fp = int(cfg["ddos_flood_pkt"])
        for spec, pps in (("hard_slow", cfg["hard_slow_pps"]), ("hard_dist", cfg["hard_dist_pps"])):
            flows += [dict(src=s, dst=d, rate=pps_rate(pps, fp), role="flood", pkt=fp, offset=start)
                      for s, d, _ in config.parse_flows(cfg[spec], 1.0)]
        ping = cfg["hard_ping"]
    else:
        raise ValueError(f"unknown scenario {key!r}")
    if not flows:
        raise SystemExit(f"scenario {key} has no flows")
    if cfg["transport"] == "tcp" and key in TCP_KEYS:
        flows = to_tcp(cfg, key, flows)
    if key == "linkfail":                # outage measured to 0.1 s, not whole seconds
        for f in flows:
            f["interval"] = 0.1
    for i, f in enumerate(flows):
        f.setdefault("pkt", int(cfg["legit_pkt"]))
        f.setdefault("offset", 0.0)
        if cfg["start_jitter"] and f["role"] not in ("flood", "burst"):
            f["offset"] += round(rng.uniform(0, cfg["start_jitter"]), 2)
        f["port"] = BASE_PORT + i
    ps, _, pd = ping.partition(":")
    for h in [x for f in flows for x in (f["src"], f["dst"])] + [ps, pd]:
        if h not in names:
            raise SystemExit(f"{key}: host {h} is not in this topology (h1..h{len(names)}). "
                             f"Change the {key} flow flags to hosts that exist.")
    if key == "ddos" and cfg["ddos_flood_start"] >= cfg["duration"]:
        raise SystemExit("ddos_flood_start must be shorter than duration")
    return flows, (ps, pd)


TCP_KEYS = ("te", "police", "ddos", "linkfail")
SYN_WIRE = 14 + 20 + 20     # a bare SYN on the wire, bytes


def to_tcp(cfg, key, flows):
    """The same hosts and pairs, as real TCP (transport tcp).

    te, linkfail  every flow is a bulk TCP transfer with no rate cap: TCP takes what
                  the path gives, like the elephant flows of Hedera
    police        the greedy host opens tcp_streams parallel TCP connections (per-flow
                  TCP fairness then hands it most of a shared link). The others are
                  app-paced TCP at their UDP rate, like a video stream
    ddos          legit clients are app-paced TCP, the bulk user is an unpaced TCP transfer,
                  and each flooder sends a SYN flood with random spoofed source addresses
                  at syn_pps to the victim's service port (the first legit flow's port)
    """
    out = []
    for i, f in enumerate(flows):
        f = dict(f)
        role = f["role"]
        if role == "flood":
            f.update(proto="hping", mode="syn", spoof=True, pkt=SYN_WIRE,
                     rate=round(cfg["syn_pps"] * SYN_WIRE * 8 / 1e6, 3), dport=BASE_PORT,
                     count_s=cfg["duration"] + cfg["drain"] + cfg["server_lead"] + 2)
        elif key in ("te", "linkfail") or role == "bulk" or (key == "police" and i == 0):
            f.update(proto="tcp", greedy=True)
            if key == "police" and i == 0:
                f["parallel"] = int(cfg["tcp_streams"])
        else:
            f.update(proto="tcp")      # app-paced at f["rate"]
        out.append(f)
    return out


def combined(cfg, key, clients, servers, rng):
    """Traffic of every part at once. A host may send for one part only, or the
    app could not tell which feature a host's traffic belongs to."""
    flows, owner, pings = [], {}, {}
    for p in config.parts(key):
        fl, pings[p] = plan(cfg, p, clients, servers, rng)
        for f in fl:
            if owner.setdefault(f["src"], p) != p:
                raise SystemExit(f"{key}: {f['src']} sends in both {owner[f['src']]} and {p}. "
                                 f"Give the parts different sender hosts (see config.py).")
        flows += fl
    for i, f in enumerate(flows):
        f["port"] = BASE_PORT + i
    ping = next(pings[p] for p in PING_FROM if p in pings)
    if ping[0] in owner:
        raise SystemExit(f"{key}: probe source {ping[0]} also sends traffic")
    return flows, ping


def warnings(flows, servers):
    """Flows whose receiver is not in the server pod do not cross the core in the usual way."""
    return [f"{f['src']}->{f['dst']}: {f['dst']} is not a server host"
            for f in flows if f["role"] in ("main", "legit", "flood", "voip") and f["dst"] not in servers]


def pps_rate(pps, pkt):
    """UDP payload rate in Mbit/s that sends `pps` packets of `pkt` bytes."""
    return round(pps * pkt * 8 / 1e6, 4)


def gen_plan(cfg, clients, servers, rng, duration):
    """One labelled run for the detector's training data (collect.py).

    Normal: steady UDP and TCP at 0.5 to 8 Mbit/s, heavy users, bursty users and
    a 'hard normal' VoIP-like host with small packets at a high rate.
    Attack (in about 70 % of runs): UDP floods from 1 to 6 hosts at one victim,
    several rates and packet sizes, including low-and-slow floods under 2000 pkt/s.
    Every host sends in one role only, so each row has one label.
    Returns (flows, attack window {host: (start, end)}).
    """
    hosts = list(clients)
    rng.shuffle(hosts)
    flows, attack = [], {}
    if rng.random() < 0.7:
        victim, n = rng.choice(servers), rng.randint(1, 6)
        pkt = rng.choice([32, 64, 64, 128, 256, 512])
        slow = rng.random() < 0.35
        start = round(rng.uniform(15, duration * 0.5), 1)
        length = round(rng.uniform(25, duration - start - 5), 1)
        for _ in range(n):
            src = hosts.pop()
            pps = rng.uniform(800, 1900) if slow else rng.uniform(2000, 9000) / (1 if n < 3 else 2)
            flows.append(dict(src=src, dst=victim, rate=pps_rate(pps, pkt), pkt=pkt, role="flood",
                              offset=start, length=length))
            attack[src] = (start, start + length)
    for _ in range(rng.randint(8, 14)):
        if not hosts:
            break
        src, dst = hosts.pop(), rng.choice(servers)
        kind = rng.choices(["steady", "tcp", "heavy", "bursty", "voip"], [4, 2, 2, 2, 1])[0]
        off = round(rng.uniform(0, duration * 0.3), 1)
        if kind == "steady":
            flows.append(dict(src=src, dst=dst, rate=round(rng.uniform(0.5, 8), 2), role="legit", offset=off))
        elif kind == "tcp":
            flows.append(dict(src=src, dst=dst, rate=round(rng.uniform(0.5, 8), 2), role="legit", proto="tcp",
                              offset=off))
        elif kind == "heavy":
            flows.append(dict(src=src, dst=dst, rate=round(rng.uniform(10, 30), 1), role="bulk", offset=off))
        elif kind == "bursty":
            on, off_s, r, t = rng.uniform(2, 5), rng.uniform(3, 10), round(rng.uniform(4, 9), 1), off
            while t + on < duration:
                flows.append(dict(src=src, dst=dst, rate=r, role="burst", offset=round(t, 1), length=round(on, 1)))
                t += on + off_s
        else:
            pkt = rng.choice([80, 120, 160])
            flows.append(dict(src=src, dst=dst, rate=pps_rate(rng.uniform(1500, 3500), pkt), pkt=pkt,
                              role="voip", offset=off))
    for i, f in enumerate(flows):
        f.setdefault("pkt", int(cfg["legit_pkt"]))
        f.setdefault("offset", 0.0)
        f["port"] = BASE_PORT + i
    return flows, attack


HPING_PAYLOAD = 64  # UDP mode: same payload as the iperf floods (ddos_flood_pkt)
HPING_WIRE = {"udp": 14 + 20 + 8 + HPING_PAYLOAD,   # 106 B: Ethernet + IP + UDP + payload
              "syn": 14 + 20 + 20}                  # 54 B: Ethernet + IP + TCP, no payload


def hping_interval_us(mbps, mode="udp"):
    """hping3 -i u<N>: microseconds between packets so the wire rate is `mbps`."""
    return max(1, int(round(HPING_WIRE[mode] * 8 / mbps)))


def server_cmd(f, log):
    if f.get("proto") == "hping":       # no server: count the SYNs that reach the victim, iperf log format
        mode = "spoofsyn" if f.get("spoof") else f.get("mode", "syn")
        return f"python3 network/syncount.py {mode} {log} {f.get('count_s', 120):g} &"
    i = f.get("interval", 1)
    if f.get("proto") in ("tcp", "bytes"):
        return f"iperf -s -p {f['port']} -i {i:g} -f m > {log} 2>&1 &"
    return f"iperf -s -u -p {f['port']} -i {i:g} -f m > {log} 2>&1 &"


def client_cmd(f, dst_ip, duration):
    """iperf client. A delayed flow sleeps first and stops with the others, or after its length."""
    t = max(1, int(round(f.get("length") or (duration - f["offset"]))))
    if f.get("proto") == "hping":
        mode = f.get("mode", "syn")
        kind = f"--udp -d {HPING_PAYLOAD}" if mode == "udp" else "-S"
        if f.get("spoof"):
            kind += " --rand-source"
        cmd = (f"timeout {t} hping3 {kind} -p {f['dport']} -i u{hping_interval_us(f['rate'], mode)} -q {dst_ip}"
               f" > /dev/null 2>&1")
    elif f.get("proto") == "tcp":
        # -e: per-interval retransmits and TCP RTT in the client log. No -b: TCP sends as fast as it can.
        pace = "" if f.get("greedy") else f" -b {f['rate']:g}M"
        par = f" -P {f['parallel']}" if f.get("parallel", 1) > 1 else ""
        out = f.get("clog") or "/dev/null"
        cmd = (f"iperf -c {dst_ip} -p {f['port']}{pace}{par} -t {t} -i {f.get('interval', 1):g} -e -f m"
               f" > {out} 2>&1")
    elif f.get("proto") == "bytes":            # a sized file transfer: TCP, exactly size_mb MBytes
        cmd = f"iperf -c {dst_ip} -p {f['port']} -n {f['size_mb']:g}M -f m > {f['clog']} 2>&1"
    else:
        cmd = f"iperf -c {dst_ip} -u -p {f['port']} -b {f['rate']:g}M -l {f['pkt']} -t {t} > /dev/null 2>&1"
    if f["offset"] > 0:
        cmd = f"sleep {f['offset']:g}; {cmd}"
    return f"( {cmd} ) &"


def ping_cmd(dst_ip, cfg, log):
    count = int(cfg["duration"] / cfg["ping_interval"])
    return f"ping -i {cfg['ping_interval']:g} -c {count} {dst_ip} > {log} 2>&1 &"
