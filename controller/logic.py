"""Pure decision logic for the adaptive traffic control app. No I/O, so it unit-tests offline.

One part per job (algorithms agreed 22 Nov):
    choose_reroutes  congestion-aware load balancing (Hedera-style elephant rerouting)
    link_changes, stranded_pairs, repath_targets
                     link-failure recovery: re-pin flows off a link that vanished
    Monitor          adaptive threshold thr = max(floor, beta * (mu + 3 sigma)) and TVC
    max_min_share, bottleneck_share, aimd
                     bandwidth control: max-min fair share (water-filling) and AIMD meters
    police_actions   the old fixed per-host cap (police_mode fixed), kept for comparison
    flood_suspects   the old fixed DDoS rule (detect_mode rule), kept for comparison
DDoS stage 2 (features, model scoring, graded mitigation) lives in detect.py.

Names used throughout:
    graph   {device: {neighbour device: output port}}          switch-to-switch only
    util    {(a, b): fraction of link capacity used from a to b}
    flows   [{src, dst, device, port, rate}]                   rate in bit/s
"""
import heapq
import math
from collections import defaultdict, deque


class RateWindow:
    """Rates from cumulative counters over at least `window` seconds of switch time.

    ONOS reports durations in whole seconds, so a single 2 s poll can read as
    1 or 3 s and double or halve a rate. Taking the difference over >= 6 s keeps
    the rounding error under about 17 %. A sample with an unchanged duration is
    the same switch reading seen twice and is ignored.
    """

    def __init__(self, window=6, keep=10):
        self.window, self.keep, self.hist = window, keep, {}

    def update(self, key, seconds, values):
        h = self.hist.setdefault(key, deque(maxlen=self.keep))
        if not h or seconds > h[-1][0]:
            h.append((seconds, tuple(values)))
        elif seconds < h[-1][0]:          # counter reset (rule or port re-created)
            h.clear()
            h.append((seconds, tuple(values)))

    def rate(self, key):
        """Per-second rate of each value, or None until two readings exist."""
        h = self.hist.get(key)
        if not h or len(h) < 2:
            return None
        t1, v1 = h[-1]
        old = next((x for x in reversed(h) if t1 - x[0] >= self.window), h[0])
        dt = t1 - old[0]
        return tuple(max(0.0, (a - b) / dt) for a, b in zip(v1, old[1]))

    def forget(self, live_keys):
        for k in list(self.hist):
            if k not in live_keys:
                del self.hist[k]


# Paths ------------------------------------------------------------------
def path_of(src_dev, dst_dev, pair_flows, graph):
    """Follows one (src MAC, dst MAC) pair hop by hop through installed rules.

    pair_flows: {device: output port} for that pair. Returns [devices] or None.
    """
    port_to_next = {d: {p: n for n, p in nbrs.items()} for d, nbrs in graph.items()}
    path, dev = [src_dev], src_dev
    while dev != dst_dev:
        out = pair_flows.get(dev)
        nxt = port_to_next.get(dev, {}).get(out)
        if nxt is None or nxt in path:
            return None
        path.append(nxt)
        dev = nxt
    return path


def best_path(src_dev, dst_dev, graph, util, rate_frac, max_hops):
    """Least-loaded path: minimises the highest utilisation on the path after adding this flow.

    Ties break on hop count. Paths longer than max_hops are ignored, so the
    detour stays a shortest path of the fat-tree (no long loops).
    Returns (path, bottleneck utilisation) or (None, None).
    """
    heap = [(0.0, 0, src_dev, (src_dev,))]
    best = {}
    while heap:
        worst, hops, dev, path = heapq.heappop(heap)
        if dev == dst_dev:
            return list(path), worst
        if best.get((dev, hops), 9e9) <= worst or hops >= max_hops:
            continue
        best[(dev, hops)] = worst
        for nxt in graph.get(dev, {}):
            if nxt in path:
                continue
            w = max(worst, util.get((dev, nxt), 0.0) + rate_frac)
            heapq.heappush(heap, (w, hops + 1, nxt, path + (nxt,)))
    return None, None


# Feature 1: congestion-aware rerouting -----------------------------------
def choose_reroutes(util, flows, graph, hosts, moved, high, capacity, max_moves=2, elephant=0.1):
    """Returns [(pair, old path, new path, congested link, new bottleneck)].

    For each switch link at or above `high`, heaviest pair first, moves a pair
    if a path exists whose bottleneck after the move stays below `high` and
    beats the current path. Pairs already moved are skipped, and so are mice:
    only pairs above `elephant` x capacity are worth moving (Hedera uses 10 %).
    hosts: {mac: (edge device, port)}
    """
    by_pair = defaultdict(dict)
    rate = defaultdict(float)
    for f in flows:
        key = (f["src"], f["dst"])
        by_pair[key][f["device"]] = f["port"]
        rate[key] = max(rate[key], f["rate"])
    planned_util = dict(util)
    out, taken = [], set(moved)
    for link in sorted((l for l, u in util.items() if u >= high), key=lambda l: -util[l]):
        a, b = link
        candidates = [k for k, devs in by_pair.items()
                      if devs.get(a) == graph.get(a, {}).get(b) and k not in taken
                      and rate[k] >= elephant * capacity]
        for key in sorted(candidates, key=lambda k: -rate[k]):
            if len(out) >= max_moves:
                return out
            if key[0] not in hosts or key[1] not in hosts:
                continue
            s, d = hosts[key[0]][0], hosts[key[1]][0]
            old = path_of(s, d, by_pair[key], graph)
            if not old:
                continue
            frac = rate[key] / capacity
            # Take this flow's load off its current path before costing alternatives.
            trial = dict(planned_util)
            for x, y in zip(old, old[1:]):
                trial[(x, y)] = max(0.0, trial.get((x, y), 0) - frac)
            new, worst = best_path(s, d, graph, trial, frac, max_hops=len(old) - 1)
            if not new or new == old or worst >= high:
                continue
            for x, y in zip(new, new[1:]):
                trial[(x, y)] = trial.get((x, y), 0) + frac
            planned_util = trial
            taken.add(key)
            out.append((key, old, new, link, worst))
            break                      # one move per congested link per round
    return out


def path_rules(src, dst, path, graph, host_port, priority, meter=None):
    """OpenFlow rules that pin one MAC pair to `path`, ending at the host port."""
    rules = []
    for i, dev in enumerate(path):
        port = graph[dev][path[i + 1]] if i + 1 < len(path) else host_port
        rules.append(flow_rule(dev, priority, [("ETH_SRC", src), ("ETH_DST", dst)], port,
                               meter=meter if i == 0 else None))
    return rules


# Feature 2: bandwidth policing ------------------------------------------
def police_actions(host_rate, limits, policed, now, hold, release_ratio, margin=1.10):
    """Decides which hosts to meter and which to release.

    host_rate: {mac: bit/s sent into the network}
    limits:    {mac: allowed bit/s}  (hosts missing from limits are never policed)
    policed:   {mac: {"since": t, "calm": t or None}}
    Returns (to_police [mac], to_release [mac]).
    A policed host is released after `hold` seconds below release_ratio x limit.
    The meter caps the rate at the limit, so release uses offered load on the
    host port, which is measured before the meter drops anything.
    """
    start, stop = [], []
    for mac, limit in limits.items():
        r = host_rate.get(mac, 0.0)
        if mac not in policed:
            if r > limit * margin:        # margin against counter noise (config police_margin)
                start.append(mac)
        else:
            st = policed[mac]
            if r < limit * release_ratio:
                st["calm"] = st["calm"] or now
                if now - st["calm"] >= hold:
                    stop.append(mac)
            else:
                st["calm"] = None
    return start, stop


# Feature 3: flood detection ----------------------------------------------
def flood_suspects(host_pps, host_rate, pps_limit, small_pkt_bytes, blocked):
    """Flags hosts that send many small packets per second.

    A flood shows as a high packet rate with a low average size. A large
    transfer at the same bit rate has few, big packets and is left alone,
    so a heavy but legitimate user is not mistaken for an attacker.
    Returns [(mac, pps, avg bytes)].
    """
    out = []
    for mac, pps in host_pps.items():
        if mac in blocked or pps < pps_limit:
            continue
        avg = host_rate.get(mac, 0.0) / 8 / pps if pps else 0
        if avg <= small_pkt_bytes:
            out.append((mac, round(pps), round(avg)))
    return sorted(out, key=lambda x: -x[1])


# Link-failure recovery ---------------------------------------------------
def links_of(graph):
    return {(a, b) for a, nb in graph.items() for b in nb}


def link_changes(prev, graph):
    """(links gone, links back) between last round's graph and this one. Links are directed (a, b)."""
    old, new = links_of(prev), links_of(graph)
    return old - new, new - old


def uses_link(path, links):
    return any((x, y) in links for x, y in zip(path, path[1:]))


def stranded_pairs(flows, down, prev_graph):
    """Pairs with an installed rule whose output port led onto a link that just went down."""
    dead_port = {(a, prev_graph[a][b]) for a, b in down if b in prev_graph.get(a, {})}
    return {(f["src"], f["dst"]) for f in flows if (f["device"], f["port"]) in dead_port}


def shortest_hops(graph, src, dst):
    """Hop count of the shortest path, or None if dst is unreachable."""
    seen, frontier, hops = {src}, [src], 0
    while frontier:
        if dst in frontier:
            return hops
        nxt = []
        for d in frontier:
            for n in graph.get(d, {}):
                if n not in seen:
                    seen.add(n)
                    nxt.append(n)
        frontier, hops = nxt, hops + 1
    return None


def repath_targets(pairs, graph, hosts, util, rate, capacity):
    """New path for every pair that lost its route. Returns [(pair, path, bottleneck)].

    Uses best_path on the graph without the dead link, limited to the shortest
    hop count that still exists, so the detour is as short as the fabric allows.
    Pairs are placed heaviest first, and each placement adds its load before the next.
    """
    planned, out = dict(util), []
    for pair in sorted(pairs, key=lambda p: -rate.get(p, 0.0)):
        if pair[0] not in hosts or pair[1] not in hosts:
            continue
        s, d = hosts[pair[0]][0], hosts[pair[1]][0]
        hops = shortest_hops(graph, s, d)
        if hops is None:
            continue
        frac = rate.get(pair, 0.0) / capacity
        path, worst = best_path(s, d, graph, planned, frac, max_hops=hops)
        if not path:
            continue
        for x, y in zip(path, path[1:]):
            planned[(x, y)] = planned.get((x, y), 0.0) + frac
        out.append((pair, path, worst))
    return out


# Bandwidth control: adaptive threshold, TVC, max-min share, AIMD ----------
class Baseline:
    """Exponentially weighted mean and variance of one quantity per host.

    alpha = 2 / (rounds + 1), so 15 rounds of 2 s weigh about the last 30 s.
    threshold = max(floor, beta * (mu + sigmas * sigma)). mu + 3 sigma is the
    control-chart limit. Alamri's (mu + sigma^2) mixes units, so it is not used.
    A host never seen starts at mu = 0, so traffic already running when the app
    starts is checked once instead of being learnt as normal.
    """

    def __init__(self, rounds=15, beta=1.2, floor=1e6, sigmas=3.0):
        self.alpha = 2.0 / (rounds + 1)
        self.beta, self.floor, self.sigmas = beta, floor, sigmas
        self.s = {}      # key -> (mu, var)

    def update(self, key, x):
        mu, var = self.s.get(key, (0.0, 0.0))
        diff = x - mu
        incr = self.alpha * diff
        self.s[key] = (mu + incr, (1 - self.alpha) * (var + diff * incr))

    def mean(self, key):
        return self.s.get(key, (0.0, 0.0))[0]

    def threshold(self, key):
        mu, var = self.s.get(key, (0.0, 0.0))
        return max(self.floor, self.beta * (mu + self.sigmas * math.sqrt(max(var, 0.0))))


class Monitor:
    """Stage 1 for every host, every round: adaptive threshold plus TVC.

    A host is over when its bit rate or its packet rate reaches its own
    threshold. Each over round adds 1 to its TVC, a clean round resets it to 0.
    observe() returns the hosts at TVC >= tvc_max (3 rounds = 6 s over).
    The baseline learns only from clean rounds, or from a round the model
    called normal. Otherwise a flood would raise its own threshold and vanish.
    """

    def __init__(self, rounds=15, beta=1.2, floor_bps=1e6, floor_pps=300.0, tvc_max=3, sigmas=3.0):
        self.bps = Baseline(rounds, beta, floor_bps, sigmas)
        self.pps = Baseline(rounds, beta, floor_pps, sigmas)
        self.tvc_max, self.tvc = tvc_max, {}
        self.hist = defaultdict(lambda: deque(maxlen=rounds))   # over or not, last `rounds` rounds

    def over(self, key, bps, pps):
        return bps >= self.bps.threshold(key) or pps >= self.pps.threshold(key)

    def observe(self, rates, pps, frozen=()):
        flagged = []
        for h in sorted(rates):
            r, p = rates[h], pps.get(h, 0.0)
            hit = self.over(h, r, p)
            self.hist[h].append(hit)
            if hit:
                self.tvc[h] = self.tvc.get(h, 0) + 1
                if self.tvc[h] >= self.tvc_max:
                    flagged.append(h)
            else:
                self.tvc[h] = 0
                if h not in frozen:
                    self.bps.update(h, r)
                    self.pps.update(h, p)
        return flagged

    def normal(self, h, bps, pps):
        """Model verdict normal: reset TVC and let the baseline learn this level."""
        self.tvc[h] = 0
        self.bps.update(h, bps)
        self.pps.update(h, pps)

    def reset(self, h):
        self.tvc[h] = 0

    def over_rounds(self, h):
        return sum(self.hist.get(h, ()))


def max_min_share(demands, capacity):
    """Max-min fair allocation of `capacity` (Bertsekas and Gallager), by water-filling.

    Smallest demand first: each host gets min(demand, remaining / hosts left).
    Light users get all they ask for. What they leave is split among the heavy ones.
    """
    out, remaining, n = {}, float(capacity), len(demands)
    for h, d in sorted(demands.items(), key=lambda x: (x[1], x[0])):
        got = min(d, remaining / n)
        out[h] = got
        remaining -= got
        n -= 1
    return out


def pair_paths(flows, hosts, graph):
    """{(src, dst): (path, rate)} for every pair whose installed rules form a path."""
    by_pair, rate = defaultdict(dict), defaultdict(float)
    for f in flows:
        key = (f["src"], f["dst"])
        by_pair[key][f["device"]] = f["port"]
        rate[key] = max(rate[key], f["rate"])
    out = {}
    for key, devs in by_pair.items():
        if key[0] in hosts and key[1] in hosts:
            p = path_of(hosts[key[0]][0], hosts[key[1]][0], devs, graph)
            if p:
                out[key] = (p, rate[key])
    return out


def bottleneck_share(mac, paths, util, demand, capacity):
    """(busiest fabric link mac sends over, its utilisation, mac's max-min share of it).

    Demand of each host on that link is its offered rate at its host port.
    Returns (None, 0.0, None) when mac's traffic crosses no fabric link.
    """
    def links(p):
        return set(zip(p, p[1:]))
    mine = set()
    for (s, _), (p, _) in paths.items():
        if s == mac:
            mine |= links(p)
    if not mine:
        return None, 0.0, None
    link = max(sorted(mine), key=lambda l: util.get(l, 0.0))
    users = {s for (s, _), (p, _) in paths.items() if link in links(p)}
    shares = max_min_share({u: demand.get(u, 0.0) for u in users}, capacity)
    return link, util.get(link, 0.0), shares[mac]


def aimd(rate, share, busy, step):
    """Next meter rate. Busy link: halve, never below the fair share. Else add `step`."""
    return max(share, rate / 2.0) if busy else rate + step


# Rule builders -------------------------------------------------------------
def flow_rule(device, priority, match, port=None, meter=None, in_port=None, eth_type="0x800"):
    """ONOS REST FlowRule JSON. port=None means drop (empty treatment). eth_type=None matches every frame
    (0x800 IPv4, 0x86dd IPv6)."""
    crit = [{"type": "ETH_TYPE", "ethType": eth_type}] if eth_type else []
    if in_port is not None:
        crit.append({"type": "IN_PORT", "port": int(in_port)})
    for kind, mac in match:
        crit.append({"type": kind, "mac": mac})
    instr = []
    if meter is not None:
        instr.append({"type": "METER", "meterId": str(meter)})
    if port is not None:
        instr.append({"type": "OUTPUT", "port": str(port)})
    return {"priority": priority, "timeout": 0, "isPermanent": True, "deviceId": device,
            "treatment": {"instructions": instr}, "selector": {"criteria": crit}}
