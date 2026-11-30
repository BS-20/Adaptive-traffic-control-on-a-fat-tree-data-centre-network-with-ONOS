"""Every tunable number for Task 2 lives here. Nothing else hard-codes them.

Three ways to set a value, later ones win:
    1. DEFAULTS below (the values the 16 Nov runs used)
    2. a JSON file:  --config my.json   (same keys as DEFAULTS, any subset)
    3. a flag:       --fabric-bw 5      (key with '_' written as '-')

    ./run.sh config                  # print the defaults
    ./run.sh config --fabric-bw 5    # print the result of your flags

Every run writes the config it used to <run folder>/config.json, so
`--config results/runs/<tag>/config.json` repeats a run exactly.

Flow lists use the form  src:dst@rate  (rate in Mbit/s, optional), for example
"h1:h25@4,h2:h26". A flow without @rate uses the scenario's default rate.
te_pairs also accepts "random:N": N random client-to-server pairs, chosen
with the run's seed.
"""
import argparse
import json
import random

# key: (default, help text). Units are in the help text.
DEFAULTS = {
    # Topology ------------------------------------------------------------
    "k": (4, "fat-tree arity, even number. k pods, (k/2)^2 core switches. k=4 gives 20 switches"),
    "hosts_per_edge": (4, "hosts on each edge switch. 4 with k=4 gives 32 hosts"),
    "host_bw": (100.0, "host to edge link bandwidth, Mbit/s"),
    "host_delay": ("1ms", "host to edge link one-way delay"),
    "host_loss": (0.0, "host link random loss, percent"),
    "fabric_bw": (10.0, "every switch to switch link bandwidth, Mbit/s"),
    "fabric_delay": ("2ms", "switch to switch link one-way delay"),
    "fabric_loss": (0.0, "switch to switch link random loss, percent"),
    "queue_pkts": (100, "tc queue limit per link, packets. 100 x 1500 B = 120 ms at 10 Mbit/s, a shallow "
                        "data-centre switch buffer. null = Mininet's default 1000 (1.2 s per hop): TCP fills "
                        "it, ONOS then rejects LLDP probes older than 1 s and deletes busy links (30 Nov)"),
    "controller_ip": ("127.0.0.1", "ONOS OpenFlow address"),
    "controller_port": (6653, "ONOS OpenFlow port"),
    "onos_url": ("http://127.0.0.1:8181/onos/v1", "ONOS REST base URL"),

    # Run control -----------------------------------------------------------
    "scenario": ("all", "te, police, ddos, a comma list, or all"),
    "repeats": (1, "how many times each scenario runs (fresh Mininet each time)"),
    "seed": (1, "random seed. Repeat r uses seed + r. Drives random pairs and start jitter"),
    "tag": ("", "name of the results folder under results/runs/. Empty = date and time"),
    "duration": (40, "seconds of traffic per phase"),
    "settle": (15, "seconds ignored at the start of each phase before averaging"),
    "start_jitter": (0.0, "each flow starts after a random 0..N s delay (seeded). 0 = all at once"),
    "ping_interval": (0.5, "seconds between pings of the probe flow"),
    "discovery_wait": (15, "seconds to wait after net.start() for ONOS to see the topology"),
    "app_warmup": (6, "seconds the app runs before traffic, so it has a counter baseline"),
    "quiet": (15, "seconds after traffic with the app still on, so it can undo its actions"),
    "idle_gap": (12, "seconds between phases, so ONOS forwarding rules idle out (10 s)"),
    "server_lead": (1, "seconds between starting iperf servers and clients"),
    "drain": (4, "seconds after the clients stop before servers are killed"),

    # Scenario te: congestion-aware rerouting ---------------------------------
    "te_pairs": ("h1:h25,h2:h26,h3:h29,h4:h30,h9:h27,h10:h31", "flows that cross the core"),
    "te_rate": (4.0, "default rate of each te flow, Mbit/s (UDP)"),
    "te_ping": ("h5:h28", "probe flow for latency"),

    # Scenario police: bandwidth policing -------------------------------------
    "police_flows": ("h5:h27@30,h6:h28@3,h7:h31@3", "first flow is the greedy host"),
    "police_rate": (3.0, "default rate of a police flow without @rate, Mbit/s"),
    "police_ping": ("h8:h32", "probe flow for latency"),

    # Scenario ddos: benign flood load test, emulated hosts only --------------
    "ddos_legit": ("h17:h25@2,h18:h25@2", "legitimate clients of the victim server"),
    "ddos_bulk": ("h21:h22@30", "heavy legitimate user with big packets (false positive check). '' = none"),
    "ddos_flooders": ("h19:h25,h20:h25", "hosts that send the small-packet flood. On the clients' edge switch (e5), so the flood shares their 10 Mbit/s path to the victim"),
    "ddos_flood_rate": (4.0, "payload rate of each flooder, Mbit/s"),
    "ddos_flood_pkt": (64, "flood UDP payload per packet, bytes. 64 B gives about 8000 pkt/s at 4 Mbit/s"),
    "ddos_flood_start": (10, "seconds after the legitimate traffic starts that the flood begins"),
    "ddos_ping": ("h24:h25", "probe flow: response time of a legitimate client"),
    "legit_pkt": (1470, "UDP payload of every non-flood flow, bytes (iperf default)"),

    # Transport: UDP (16 Nov tests) or real TCP ----------------------------------
    "transport": ("udp", "udp = constant-rate UDP iperf flows. tcp = real TCP (te, police, ddos, linkfail): "
                         "bulk TCP transfers that take what the network gives, a greedy host with parallel "
                         "TCP connections, app-paced TCP clients and a spoofed-source SYN flood"),
    "tcp_streams": (8, "parallel TCP connections of the greedy host in police (transport tcp)"),
    "syn_pps": (12000.0, "SYN packets/s of each flooder in ddos (transport tcp), hping3 -S --rand-source"),

    # Controller app thresholds ----------------------------------------------
    "poll": (2, "seconds between control loop rounds and ONOS stats polls"),
    "rate_window": (6, "seconds of switch time a rate is measured over"),
    "te_high": (0.80, "link utilisation that counts as congested"),
    "te_low": (0.50, "a moved flow goes back when its old link would stay below this"),
    "elephant": (0.10, "only flows above this fraction of fabric capacity are moved"),
    "max_moves": (2, "reroutes per control round"),
    "hold": (10, "seconds a condition must stay clear before an action is undone"),
    "police_limit": (5.0, "allowed rate per client host, Mbit/s"),
    "police_margin": (1.10, "meter starts above limit x margin (counter noise)"),
    "police_release": (0.70, "meter is removed below limit x this for hold seconds"),
    "flood_pps": (2000, "packets per second that make a host a flood suspect"),
    "flood_avg_bytes": (200, "suspect only if its average packet is at most this size"),
    "flood_release": (0.5, "a block is lifted below flood_pps x this for hold seconds"),

    # Proposal of 22 Nov: bandwidth control --------------------------------------
    "police_mode": ("adaptive", "fixed = 5 Mbit/s cap on clients (16 Nov). adaptive = threshold + TVC + max-min share + AIMD"),
    "thr_beta": (1.2, "adaptive threshold thr = max(floor, beta * (mu + sigmas * sigma))"),
    "thr_sigmas": (3.0, "sigmas above the mean in the adaptive threshold (control-chart limit)"),
    "thr_floor": (1.0, "lowest bit-rate threshold, Mbit/s, so near-idle hosts do not trip"),
    "thr_pps_floor": (300.0, "lowest packet-rate threshold, packets/s (same formula on pkt/s)"),
    "thr_rounds": (15, "EWMA length in rounds: 15 x 2 s = 30 s baseline"),
    "tvc_max": (3, "threshold violations in a row before acting (3 x 2 s = 6 s)"),
    "aimd_step": (0.5, "additive increase of a meter per round, Mbit/s"),
    "fair_cap": (0.8, "fraction of link capacity split by max-min fair share. 0.8 = te_high, leaves headroom (proposal: 1.0)"),

    # Proposal of 22 Nov: DDoS detection and mitigation -----------------------------
    "detect_mode": ("model", "rule = fixed rule on every host (16 Nov). model = score flagged hosts with model_path"),
    "model_path": ("models/xgb.json", "xgboost JSON model from train.py. Missing file = fixed rule as the scorer"),
    "score_quarantine": (0.5, "P(attack) at or above this: meter the port to quarantine_rate"),
    "score_block": (0.9, "P(attack) at or above this: drop at the ingress port"),
    "quarantine_rate": (1.0, "quarantine meter, Mbit/s"),
    "release_ratio": (0.5, "a quarantine or block lifts when offered rate < this x the host threshold for its hold"),
    "repeat_window": (60, "a host mitigated again within this many seconds of release gets double hold"),
    "responder_ratio": (1.0, "a flagged host that gets at least this many times what it sends from its own "
                             "destinations is answering them (a TCP receiver's ACKs), not flooding: it is not "
                             "scored. Floods get nothing back (UDP, spoofed SYN): ratio about 0. 0 = off"),

    # TC8: link failure ------------------------------------------------------------
    "link_fail": ("e1:a2", "link the linkfail scenario takes down mid-phase (switch:switch). e1:a2 carries the flows the app reroutes, so REPATH is exercised"),
    "link_fail_at": (20.0, "seconds after the phase starts that link_fail goes down"),
    "link_watch": (0.2, "seconds between the app's quick link checks between rounds, so a dead link is "
                        "repathed at once. 0 = check only once a round (the 25 Nov behaviour)"),
    "report_interval": (1.0, "iperf report interval, s. The linkfail scenario uses 0.1 s, so the outage is "
                             "measured to 0.1 s"),

    # TC9: heavy user on a quiet network, bursty user --------------------------------
    "burst_heavy": ("h13:h29@6", "steady heavy user, above the old 5.5 Mbit/s cap, below 80 percent of a link"),
    "burst_user": ("h17:h30@8", "bursty user: on for burst_on s, off for burst_off s"),
    "burst_on": (4.0, "seconds per burst"),
    "burst_off": (8.0, "seconds between bursts"),

    # TC11: hard detection cases --------------------------------------------------
    "hard_slow": ("h11:h25", "low-rate flood just under the old 2000 pkt/s rule"),
    "hard_slow_pps": (1500.0, "packets/s of the low-rate flood"),
    "hard_dist": ("h15:h26,h16:h26,h23:h26,h24:h26", "distributed flood, each source small"),
    "hard_dist_pps": (700.0, "packets/s of each distributed flooder"),
    "hard_voip": ("h21:h27@3", "legitimate VoIP-like host: small packets at a high rate"),
    "hard_voip_pkt": (120, "VoIP payload, bytes. 3 Mbit/s at 120 B is about 3100 pkt/s"),
    "hard_legit": ("h17:h25@2,h18:h26@2", "normal clients of the two victims"),
    "hard_ping": ("h19:h25", "probe flow of TC11 (its own: TC4's probe h24 floods in TC11)"),
    "hard_start": (10.0, "seconds after the phase starts that the floods begin"),
    # TC13 hping: Alamri et al.'s test (h1, h2 -> h9 normal, h4 -> h9 hping3 flood after 5 s,
    # up to 500 Mb/s) scaled down 50x to our 10 Mbit/s fabric. Not part of "all".
    "hping_legit": ("h1:h9@2,h2:h9@2", "normal users of the victim (Alamri: h1, h2 -> h9)"),
    "hping_attack": ("h4:h9", "hping3 flood source and victim (Alamri: h4 -> h9)"),
    "hping_mode": ("udp", "udp = UDP flood, 64 B payload like our iperf floods (106 B on the wire). syn = TCP SYN flood (54 B)"),
    "hping_mbps": (10.0, "flood rate on the wire, Mbit/s. Alamri used up to 500 Mb/s: 500 / 50 = 10"),
    "hping_start": (5.0, "seconds after the phase starts that the flood begins (Alamri: 5 s)"),
    "hping_dport": (9999, "port the flood goes to. Nothing listens there, so the victim counts it as its own"),
    "hping_ping": ("h3:h9", "probe flow: response time of the victim"),

    # TC14 pulse: graded response live. Not part of "all": run it with --duration 75 ----------
    "pulse_legit": ("h17:h25@2,h18:h25@2,h9:h26@2,h10:h26@2", "normal clients of the two victims"),
    "pulse_flooder": ("h19:h25", "on-off flooder (small packets, ddos_flood_rate): blocked, released, blocked again"),
    "pulse_start": (10.0, "seconds after the phase starts that the first pulse begins"),
    "pulse_on": (12.0, "seconds per flood pulse"),
    "pulse_off": (20.0, "seconds between pulses, longer than hold, so the block is lifted in between"),
    "pulse_grey": ("h11:h26,h12:h26", "upload-like flood: near full-size UDP packets at one server. The model "
                                      "is unsure about it (P about 0.7), so it is quarantined, not blocked"),
    "grey_pps": (500.0, "packets/s of each grey sender"),
    "grey_pkt": (958, "UDP payload of the grey senders, bytes (1000 B on the wire)"),
    "pulse_ping": ("h24:h25", "probe flow of TC14"),

    # Labelled data for the detector (collect.py) ---------------------------------
    "gen_runs": (40, "labelled runs to collect"),
    "gen_duration": (120, "seconds per labelled run"),
    "gen_start": (1, "first run number. Above 1 resumes a stopped collection into the same --tag"),
}

SCENARIOS = ("te", "police", "ddos", "linkfail", "burst", "hard")
EXTRA = ("hping", "pulse")  # run only when named: --scenario hping (TC13), pulse (TC14), not in "all"
FEATURES = {"te": "te", "police": "police", "ddos": "ddos",     # app feature each scenario turns on
            "linkfail": "te", "burst": "police", "hard": "ddos", "hping": "ddos", "pulse": "ddos"}
# The test matrix, in demo order. A combined key runs the traffic of every part at once
# and turns on the app feature of every part.
MATRIX = ("te", "police", "te+police", "ddos", "ddos+te", "ddos+police", "ddos+te+police")


def parts(key):
    """'police+ddos+te' -> ['ddos', 'te', 'police']. One fixed order, so one folder name per combination."""
    order = ("ddos", "te", "police")
    got = {p.strip() for p in key.split("+") if p.strip()}
    return [s for s in order if s in got] + sorted(got - set(order))


def features(key):
    """App features for a scenario key: 'ddos+te' -> 'ddos,te'."""
    return ",".join(dict.fromkeys(FEATURES[p] for p in parts(key)))


def defaults():
    return {k: v[0] for k, v in DEFAULTS.items()}


def _type(default):
    if isinstance(default, bool):
        return lambda s: s.lower() in ("1", "true", "yes")
    if isinstance(default, int):
        return int
    if isinstance(default, float):
        return float
    if default is None:
        return lambda s: None if s.lower() in ("", "none", "null", "0") else int(s)
    return str


def parser(description=None):
    ap = argparse.ArgumentParser(description=description,
                                 formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("--config", help="JSON file with any subset of the keys below")
    for key, (default, text) in DEFAULTS.items():
        ap.add_argument("--" + key.replace("_", "-"), dest=key, type=_type(default),
                        default=argparse.SUPPRESS, help=f"{text} [default: {default}]")
    return ap


def resolve(args=None, ap=None):
    """Defaults, then --config file, then flags. Returns (cfg dict, leftover namespace)."""
    ap = ap or parser()
    ns = ap.parse_args(args)
    cfg = defaults()
    if getattr(ns, "config", None):
        with open(ns.config) as f:
            loaded = json.load(f)
        unknown = set(loaded) - set(cfg)
        if unknown:
            raise SystemExit(f"unknown keys in {ns.config}: {sorted(unknown)}")
        cfg.update(loaded)
    for key in DEFAULTS:
        if hasattr(ns, key):
            cfg[key] = getattr(ns, key)
    validate(cfg)
    return cfg, ns


def validate(cfg):
    if cfg["k"] < 2 or cfg["k"] % 2:
        raise SystemExit("k must be an even number >= 2")
    if cfg["hosts_per_edge"] < 1:
        raise SystemExit("hosts_per_edge must be >= 1")
    n = cfg["k"] * (cfg["k"] // 2) * cfg["hosts_per_edge"]
    if n > 254:
        raise SystemExit(f"{n} hosts: the 10.0.0.0/24 addressing allows at most 254")
    if cfg["repeats"] < 1:
        raise SystemExit("repeats must be >= 1")
    if cfg["settle"] >= cfg["duration"]:
        raise SystemExit("settle must be shorter than duration")
    if not 0 < cfg["te_low"] < cfg["te_high"]:
        raise SystemExit("need 0 < te_low < te_high")
    if cfg["police_mode"] not in ("fixed", "adaptive"):
        raise SystemExit("police_mode must be fixed or adaptive")
    if cfg["transport"] not in ("udp", "tcp"):
        raise SystemExit("transport must be udp or tcp")
    if cfg["link_watch"] < 0 or cfg["report_interval"] <= 0:
        raise SystemExit("link_watch must be >= 0 and report_interval > 0")
    if cfg["hping_mode"] not in ("udp", "syn"):
        raise SystemExit("hping_mode must be udp or syn")
    if cfg["detect_mode"] not in ("rule", "model"):
        raise SystemExit("detect_mode must be rule or model")
    if not 0 < cfg["score_quarantine"] <= cfg["score_block"] <= 1:
        raise SystemExit("need 0 < score_quarantine <= score_block <= 1")
    for s in scenarios(cfg):
        for p in parts(s):
            if p not in SCENARIOS + EXTRA:
                raise SystemExit(f"unknown scenario {p!r} in {s!r}, choose from {SCENARIOS + EXTRA}, "
                                 f"a combination like ddos+te, all, or matrix")


def scenarios(cfg):
    s = cfg["scenario"]
    if s in ("", "all"):
        return list(SCENARIOS)
    if s == "matrix":
        return list(MATRIX)
    return ["+".join(parts(x)) for x in s.split(",") if x.strip()]


def parse_flows(spec, default_rate):
    """'h1:h25@4,h2:h26' -> [('h1', 'h25', 4.0), ('h2', 'h26', default_rate)]."""
    out = []
    for item in (x.strip() for x in spec.split(",")):
        if not item:
            continue
        pair, _, rate = item.partition("@")
        src, sep, dst = pair.partition(":")
        if not sep or not src or not dst:
            raise SystemExit(f"bad flow {item!r}, want src:dst or src:dst@rate")
        out.append((src.strip(), dst.strip(), float(rate) if rate else float(default_rate)))
    return out


def random_pairs(n, clients, servers, rng):
    """n pairs from distinct random clients to random servers (servers may repeat)."""
    if n > len(clients):
        raise SystemExit(f"random:{n} asks for more clients than the {len(clients)} that exist")
    return [(c, rng.choice(servers)) for c in rng.sample(clients, n)]


def te_flows(cfg, clients, servers, rng):
    spec = cfg["te_pairs"]
    if spec.startswith("random:"):
        return [(s, d, float(cfg["te_rate"])) for s, d in random_pairs(int(spec[7:]), clients, servers, rng)]
    return parse_flows(spec, cfg["te_rate"])


def rng_for(cfg, rep):
    return random.Random(cfg["seed"] + rep)


def save(cfg, path):
    with open(path, "w") as f:
        json.dump(cfg, f, indent=2, sort_keys=True)


if __name__ == "__main__":
    c, _ = resolve()
    print(json.dumps(c, indent=2))
