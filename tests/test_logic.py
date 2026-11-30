#!/usr/bin/env python3
"""Offline tests on the real fat-tree graph. No ONOS or Mininet needed.

Covers logic.py (decisions), config.py (parameters), traffic.py (scenarios,
including ddos), measure.py (parsing, mean/std), app.py setup and analyse.py.

    /usr/bin/python3 -m pytest -q test_logic.py      (or ./run.sh test)
    python3 -m unittest test_logic -v                 (no pytest needed)
"""
import csv, json, os, random, shutil, tempfile, unittest
import analyse, app, config, experiment, fattree, logic, measure, traffic

SW, HOSTS, LINKS = fattree.plan()
DEV = {n: "of:" + d for n, d in SW}


def graph():
    """Port numbers as Mininet assigns them: in addLink order per switch."""
    nxt, g = {}, {}
    for a, b, kind in LINKS:
        for x, y in ((a, b), (b, a)):
            if x in DEV:
                nxt[x] = nxt.get(x, 0) + 1
                if y in DEV:
                    g.setdefault(DEV[x], {})[DEV[y]] = str(nxt[x])
    return g


G = graph()
HOSTLOC = {}
_ports = {}
for a, b, kind in LINKS:   # recompute host ports the same way
    for x, y in ((a, b), (b, a)):
        if x in DEV:
            _ports[x] = _ports.get(x, 0) + 1
            if kind == "host":
                HOSTLOC[fattree.host_mac(int(y[1:]))] = (DEV[x], str(_ports[x]))
MAC = {f"h{i}": fattree.host_mac(i) for i in range(1, 33)}


def flows_on(pair, path, rate):
    out = []
    for i, d in enumerate(path):
        port = G[d][path[i + 1]] if i + 1 < len(path) else HOSTLOC[pair[1]][1]
        out.append({"src": pair[0], "dst": pair[1], "device": d, "port": port, "rate": rate})
    return out


def P(*names):
    return [DEV[n] for n in names]


class Topology(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(len(SW), 20)
        self.assertEqual(len(HOSTS), 32)
        self.assertEqual(sum(len(v) for v in G.values()), 64)   # directed fabric links

    def test_four_core_paths_between_pods(self):
        mids = set()
        for a in ("a1", "a2"):
            for c in G[DEV[a]]:
                if c in (DEV["c1"], DEV["c2"], DEV["c3"], DEV["c4"]):
                    mids.add(c)
        self.assertEqual(len(mids), 4)

    def test_roles(self):
        self.assertEqual(fattree.role("h24"), "client")
        self.assertEqual(fattree.role("h25"), "server")


class Reroute(unittest.TestCase):
    def setUp(self):
        self.old = P("e1", "a1", "c1", "a7", "e7")
        self.pairs = [(MAC["h1"], MAC["h25"]), (MAC["h2"], MAC["h26"])]
        self.flows = flows_on(self.pairs[0], self.old, 6e6) + flows_on(self.pairs[1], self.old, 5e6)
        self.util = {(x, y): 0.0 for x in G for y in G[x]}
        for x, y in zip(self.old, self.old[1:]):
            self.util[(x, y)] = 1.0          # both flows share every hop, 11 Mbit/s on 10

    def test_path_of_follows_rules(self):
        pf = {f["device"]: f["port"] for f in self.flows if (f["src"], f["dst"]) == self.pairs[0]}
        self.assertEqual(logic.path_of(DEV["e1"], DEV["e7"], pf, G), self.old)

    def test_moves_heaviest_to_disjoint_path(self):
        moves = logic.choose_reroutes(self.util, self.flows, G, HOSTLOC, {}, 0.8, 10e6)
        self.assertEqual(len(moves), 1)              # one move per congested link
        pair, old, new, link, worst = moves[0]
        self.assertEqual(pair, self.pairs[0])        # the 6 Mbit/s flow
        self.assertEqual(len(new), len(old))         # still a shortest path
        self.assertFalse(set(zip(new, new[1:])) & set(zip(old, old[1:])))  # no shared link
        self.assertAlmostEqual(worst, 0.6)

    def test_no_move_below_threshold(self):
        calm = {k: 0.5 for k in self.util}
        self.assertEqual(logic.choose_reroutes(calm, self.flows, G, HOSTLOC, {}, 0.8, 10e6), [])

    def test_skips_moved_pairs(self):
        moves = logic.choose_reroutes(self.util, self.flows, G, HOSTLOC, {self.pairs[0]: {}}, 0.8, 10e6)
        self.assertEqual(moves[0][0], self.pairs[1])

    def test_no_move_when_every_path_is_full(self):
        full = {k: 0.95 for k in self.util}
        self.assertEqual(logic.choose_reroutes(full, self.flows, G, HOSTLOC, {}, 0.8, 10e6), [])

    def test_mice_never_moved(self):
        mouse = (MAC["h5"], MAC["h28"])
        flows = flows_on(mouse, self.old, 0.05e6)
        self.assertEqual(logic.choose_reroutes(self.util, flows, G, HOSTLOC, {}, 0.8, 10e6), [])

    def test_pair_moved_once_per_round(self):
        moves = logic.choose_reroutes(self.util, self.flows, G, HOSTLOC, {}, 0.8, 10e6, max_moves=5)
        pairs = [m[0] for m in moves]
        self.assertEqual(len(pairs), len(set(pairs)))

    def test_path_rules_end_at_host_port(self):
        rules = logic.path_rules(*self.pairs[0], self.old, G, HOSTLOC[self.pairs[0][1]][1], 40000)
        self.assertEqual([r["deviceId"] for r in rules], self.old)
        self.assertEqual(rules[-1]["treatment"]["instructions"][-1]["port"], HOSTLOC[MAC["h25"]][1])


class Police(unittest.TestCase):
    def test_start_hold_release(self):
        limits = {"m1": 5e6, "m2": 5e6}
        policed = {}
        start, stop = logic.police_actions({"m1": 20e6, "m2": 3e6}, limits, policed, 0, 10, 0.7)
        self.assertEqual((start, stop), (["m1"], []))
        policed["m1"] = {"since": 0, "calm": None}
        self.assertEqual(logic.police_actions({"m1": 2e6}, limits, policed, 5, 10, 0.7), ([], []))
        self.assertEqual(logic.police_actions({"m1": 2e6}, limits, policed, 16, 10, 0.7), ([], ["m1"]))

    def test_burst_resets_calm(self):
        policed = {"m1": {"since": 0, "calm": 1}}
        logic.police_actions({"m1": 9e6}, {"m1": 5e6}, policed, 5, 10, 0.7)
        self.assertIsNone(policed["m1"]["calm"])

    def test_margin(self):
        self.assertEqual(logic.police_actions({"m1": 5.3e6}, {"m1": 5e6}, {}, 0, 10, 0.7)[0], [])


class Flood(unittest.TestCase):
    def test_small_packets_flagged_big_not(self):
        pps = {"bot": 7000, "bulk": 2500, "web": 50}
        rate = {"bot": 7000 * 106 * 8, "bulk": 2500 * 1500 * 8, "web": 50 * 500 * 8}
        hits = logic.flood_suspects(pps, rate, 2000, 200, {})
        self.assertEqual([h[0] for h in hits], ["bot"])

    def test_blocked_skipped(self):
        self.assertEqual(logic.flood_suspects({"bot": 9000}, {"bot": 9000 * 800}, 2000, 200, {"bot": 1}), [])


class Rates(unittest.TestCase):
    def test_whole_second_rounding_is_smoothed(self):
        w = logic.RateWindow(window=6)
        # 1 MB/s true rate, polled every 2 s, durations truncated to whole seconds.
        for t_true in range(0, 13, 2):
            w.update("p", int(t_true + 0.6 + (0.5 if t_true == 10 else 0)), (t_true * 1e6,))
        self.assertAlmostEqual(w.rate("p")[0], 1e6, delta=0.17e6)

    def test_duplicate_reading_ignored_and_reset(self):
        w = logic.RateWindow()
        w.update("p", 1, (0,))
        w.update("p", 1, (999,))          # same reading seen twice
        self.assertIsNone(w.rate("p"))
        w.update("p", 3, (2000,))
        self.assertEqual(w.rate("p"), (1000.0,))
        w.update("p", 0, (0,))            # rule re-created
        self.assertIsNone(w.rate("p"))


class Rules(unittest.TestCase):
    def test_drop_and_meter(self):
        drop = logic.flow_rule("of:1", 50000, [("ETH_SRC", "m")], port=None, in_port=3)
        self.assertEqual(drop["treatment"]["instructions"], [])
        self.assertIn({"type": "IN_PORT", "port": 3}, drop["selector"]["criteria"])
        met = logic.flow_rule("of:1", 45000, [("ETH_SRC", "m")], port=2, meter=7)
        self.assertEqual(met["treatment"]["instructions"][0], {"type": "METER", "meterId": "7"})


# ---------------------------------------------------------------------------
# Parameters, scenarios, measurement (added 16 Nov, parameter-driven version)
# ---------------------------------------------------------------------------
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # task2/

# Real iperf 2.1.8 server output from the mininet-studio image (64 B UDP payload, 4 Mbit/s).
IPERF_LOG = """------------------------------------------------------------
Server listening on UDP port 5999
UDP buffer size:  208 KByte (default)
------------------------------------------------------------
[  1] local 127.0.0.1 port 5999 connected with 127.0.0.1 port 48513
[ ID] Interval       Transfer     Bandwidth        Jitter   Lost/Total Datagrams
[  1] 0.0000-1.0000 sec  0.500 MBytes  4.20 Mbits/sec   0.002 ms 0/8195 (0%)
[  1] 1.0000-2.0000 sec  0.500 MBytes  4.19 Mbits/sec   0.001 ms 0/8191 (0%)
[  1] 2.0000-3.0000 sec  0.500 MBytes  4.19 Mbits/sec   0.000 ms 0/8193 (0%)
[  1] 0.0000-3.0000 sec  1.50 MBytes  4.19 Mbits/sec   0.000 ms 0/24579 (0%)
"""
PING_LOG = """--- 10.0.0.28 ping statistics ---
80 packets transmitted, 76 received, 5% packet loss, time 39553ms
rtt min/avg/max/mdev = 20.012/20.110/21.500/0.200 ms
"""


def iperf_lines(rates, lost=0, total=1000):
    """Synthetic one-second server reports, rates in Mbit/s."""
    out = ["[ ID] Interval       Transfer     Bandwidth        Jitter   Lost/Total Datagrams"]
    for i, r in enumerate(rates):
        out.append(f"[  1] {i}.0000-{i + 1}.0000 sec  0.50 MBytes  {r:.2f} Mbits/sec   0.010 ms {lost}/{total} (0%)")
    return "\n".join(out) + "\n"


class Config(unittest.TestCase):
    def test_defaults_match_the_16_nov_runs(self):
        c, _ = config.resolve([])
        self.assertEqual((c["k"], c["hosts_per_edge"], c["fabric_bw"], c["host_bw"]), (4, 4, 10.0, 100.0))
        self.assertEqual((c["duration"], c["settle"], c["te_high"], c["police_limit"]), (40, 15, 0.8, 5.0))
        self.assertEqual(c["queue_pkts"], 100)        # 30 Nov: shallow buffer, not Mininet's 1000

    def test_flags_override_and_types(self):
        c, _ = config.resolve(["--fabric-bw", "5", "--repeats", "3", "--queue-pkts", "50",
                               "--scenario", "ddos", "--seed", "7"])
        self.assertEqual((c["fabric_bw"], c["repeats"], c["queue_pkts"], c["seed"]), (5.0, 3, 50, 7))
        self.assertEqual(config.scenarios(c), ["ddos"])

    def test_json_file_then_flag(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "c.json")
            json.dump({"fabric_bw": 20, "duration": 30}, open(p, "w"))
            c, _ = config.resolve(["--config", p, "--duration", "25"])
            self.assertEqual((c["fabric_bw"], c["duration"]), (20, 25))
            json.dump({"nonsense": 1}, open(p, "w"))
            with self.assertRaises(SystemExit):
                config.resolve(["--config", p])
        finally:
            shutil.rmtree(d)

    def test_saved_config_round_trips(self):
        d = tempfile.mkdtemp()
        try:
            c, _ = config.resolve(["--te-rate", "6"])
            config.save(c, os.path.join(d, "config.json"))
            again, _ = config.resolve(["--config", os.path.join(d, "config.json")])
            self.assertEqual(c, again)
        finally:
            shutil.rmtree(d)

    def test_validation(self):
        for bad in (["--k", "5"], ["--settle", "40"], ["--scenario", "dos"], ["--repeats", "0"],
                    ["--te-low", "0.9"], ["--k", "8", "--hosts-per-edge", "16"]):
            with self.assertRaises(SystemExit, msg=bad):
                config.resolve(bad)

    def test_all_scenarios(self):
        self.assertEqual(config.scenarios(config.defaults()), ["te", "police", "ddos", "linkfail", "burst", "hard"])

    def test_parse_flows(self):
        self.assertEqual(config.parse_flows("h1:h25@4, h2:h26", 3), [("h1", "h25", 4.0), ("h2", "h26", 3.0)])
        with self.assertRaises(SystemExit):
            config.parse_flows("h1-h25", 1)

    def test_random_pairs_follow_the_seed(self):
        clients, servers = fattree.hosts_by_role()
        c = dict(config.defaults(), te_pairs="random:5")
        a = config.te_flows(c, clients, servers, config.rng_for(c, 1))
        b = config.te_flows(c, clients, servers, config.rng_for(c, 1))
        other = config.te_flows(c, clients, servers, config.rng_for(c, 2))
        self.assertEqual(a, b)
        self.assertNotEqual(a, other)
        self.assertEqual(len({f[0] for f in a}), 5)               # distinct clients
        self.assertTrue(all(f[0] in clients and f[1] in servers for f in a))

    def test_old_positional_form_still_works(self):
        self.assertEqual(experiment.legacy_args(["te", "police", "--repeats", "2"]),
                         ["--scenario", "te,police", "--repeats", "2"])
        self.assertEqual(experiment.legacy_args(["--repeats", "2"]), ["--repeats", "2"])


class TopologyParams(unittest.TestCase):
    def test_oversubscription_is_20_to_1_not_2_to_1(self):
        o = fattree.oversubscription()
        # edge: 4 hosts x 100 Mbit/s = 400 down, 2 uplinks x 10 Mbit/s = 20 up
        self.assertEqual((o["edge"], o["agg"], o["pod"], o["ports"]), (20.0, 1.0, 20.0, 2.0))

    def test_oversubscription_follows_bandwidth(self):
        c = dict(config.defaults(), fabric_bw=50.0)
        self.assertEqual(fattree.oversubscription(c)["edge"], 4.0)

    def test_k6_counts(self):
        c = dict(config.defaults(), k=6, hosts_per_edge=3)
        sw, hosts, links = fattree.plan(c)
        self.assertEqual(len(sw), 9 + 6 * 6)                     # (k/2)^2 core + k pods x k switches
        self.assertEqual(len(hosts), 6 * 3 * 3)
        self.assertEqual(len([l for l in links if l[2] == "fabric"]), 6 * 3 * 3 * 2)
        clients, servers = fattree.hosts_by_role(c)
        self.assertEqual(servers, [f"h{i}" for i in range(46, 55)])

    def test_link_params_default_and_set(self):
        self.assertEqual(fattree.link_params("fabric"), {"bw": 10.0, "delay": "2ms", "max_queue_size": 100})
        self.assertEqual(fattree.link_params("host"), {"bw": 100.0, "delay": "1ms", "max_queue_size": 100})
        old = dict(config.defaults(), queue_pkts=None)                # the 16 Nov to 28 Nov links
        self.assertEqual(fattree.link_params("fabric", old), {"bw": 10.0, "delay": "2ms"})
        c = dict(config.defaults(), fabric_loss=1.0, queue_pkts=50, fabric_delay="5ms")
        self.assertEqual(fattree.link_params("fabric", c),
                         {"bw": 10.0, "delay": "5ms", "loss": 1.0, "max_queue_size": 50})
        self.assertNotIn("loss", fattree.link_params("host", c))

    def test_netcfg_covers_every_node(self):
        c = dict(config.defaults(), k=6, hosts_per_edge=2)
        n = fattree.netcfg(c)
        self.assertEqual((len(n["devices"]), len(n["hosts"])), (45, 36))


class Scenarios(unittest.TestCase):
    def setUp(self):
        self.cfg = config.defaults()
        self.clients, self.servers = fattree.hosts_by_role()

    def plan(self, key, **over):
        c = dict(self.cfg, **over)
        return traffic.plan(c, key, self.clients, self.servers, random.Random(c["seed"]))

    def test_te_default_is_the_original_traffic(self):
        flows, ping = self.plan("te")
        self.assertEqual([(f["src"], f["dst"], f["rate"]) for f in flows],
                         [("h1", "h25", 4), ("h2", "h26", 4), ("h3", "h29", 4), ("h4", "h30", 4),
                          ("h9", "h27", 4), ("h10", "h31", 4)])
        self.assertEqual(ping, ("h5", "h28"))
        self.assertEqual([f["port"] for f in flows], list(range(5001, 5007)))

    def test_te_rate_flag(self):
        flows, _ = self.plan("te", te_rate=6.0)
        self.assertTrue(all(f["rate"] == 6.0 for f in flows))

    def test_police_default(self):
        flows, ping = self.plan("police")
        self.assertEqual([(f["src"], f["rate"]) for f in flows], [("h5", 30), ("h6", 3), ("h7", 3)])
        self.assertEqual(ping, ("h8", "h32"))

    def test_ddos_roles_offsets_and_packet_sizes(self):
        flows, ping = self.plan("ddos")
        roles = {f["src"]: f["role"] for f in flows}
        self.assertEqual(roles, {"h17": "legit", "h18": "legit", "h21": "bulk", "h19": "flood", "h20": "flood"})
        flood = [f for f in flows if f["role"] == "flood"]
        self.assertTrue(all(f["pkt"] == 64 and f["offset"] == 10 and f["dst"] == "h25" for f in flood))
        self.assertTrue(all(f["pkt"] == 1470 and f["offset"] == 0 for f in flows if f["role"] != "flood"))
        self.assertEqual(ping, ("h24", "h25"))

    def test_matrix_has_seven_cases_in_demo_order(self):
        c = dict(config.defaults(), scenario="matrix")
        self.assertEqual(config.scenarios(c), ["te", "police", "te+police", "ddos",
                                               "ddos+te", "ddos+police", "ddos+te+police"])

    def test_combo_names_are_canonical(self):
        c = dict(config.defaults(), scenario="police+te,te+ddos")
        self.assertEqual(config.scenarios(c), ["te+police", "ddos+te"])
        self.assertEqual(config.features("police+ddos+te"), "ddos,te,police")

    def test_unknown_part_rejected(self):
        with self.assertRaises(SystemExit):
            config.validate(dict(config.defaults(), scenario="ddos+dns"))

    def test_every_combo_plans_without_host_clash(self):
        for key in config.MATRIX:
            flows, ping = self.plan(key)
            singles = sum(len(self.plan(p)[0]) for p in config.parts(key))
            self.assertEqual(len(flows), singles, key)
            self.assertEqual([f["port"] for f in flows], list(range(5001, 5001 + len(flows))), key)
            self.assertNotIn(ping[0], {f["src"] for f in flows}, key)

    def test_combo_probe_choice(self):
        self.assertEqual(self.plan("te+police")[1], ("h8", "h32"))
        self.assertEqual(self.plan("ddos+te+police")[1], ("h24", "h25"))

    def test_combo_sender_clash_rejected(self):
        with self.assertRaises(SystemExit):
            self.plan("ddos+te", ddos_flooders="h9:h25")

    def test_ddos_stays_inside_the_emulation(self):
        """Every flow and the probe go between hosts of the Mininet topology."""
        flows, ping = self.plan("ddos")
        names = set(self.clients) | set(self.servers)
        self.assertTrue(all(f["src"] in names and f["dst"] in names for f in flows))
        self.assertTrue(set(ping) <= names)
        ips = {fattree.host_ip(int(h[1:])) for h in names}
        self.assertTrue(all(ip.startswith("10.0.0.") for ip in ips))

    def test_flood_profile_trips_the_detector_and_bulk_does_not(self):
        """Packet rate and size the ddos defaults put on the wire, against the app thresholds."""
        c = self.cfg
        wire = c["ddos_flood_pkt"] + 8 + 20 + 14                  # UDP + IP + Ethernet headers
        pps = c["ddos_flood_rate"] * 1e6 / 8 / c["ddos_flood_pkt"]
        bulk_rate = 30e6
        bulk_wire = c["legit_pkt"] + 42
        bulk_pps = bulk_rate / 8 / c["legit_pkt"]
        hits = logic.flood_suspects({"flood": pps, "bulk": bulk_pps},
                                    {"flood": pps * wire * 8, "bulk": bulk_pps * bulk_wire * 8},
                                    c["flood_pps"], c["flood_avg_bytes"], {})
        self.assertEqual([h[0] for h in hits], ["flood"])
        self.assertGreater(bulk_pps, c["flood_pps"])                  # bulk is caught on rate alone
        big = dict(c, ddos_flood_pkt=1200)                           # experiment 3 in HOW_TO_RUN
        pps_big = big["ddos_flood_rate"] * 1e6 / 8 / 1200
        self.assertLess(pps_big, c["flood_pps"])

    def test_flood_start_must_fit_in_duration(self):
        with self.assertRaises(SystemExit):
            self.plan("ddos", ddos_flood_start=40)

    def test_unknown_host_rejected(self):
        with self.assertRaises(SystemExit):
            self.plan("te", te_pairs="h1:h99")

    def test_jitter_is_seeded_and_skips_the_flood(self):
        a, _ = self.plan("ddos", start_jitter=3.0)
        b, _ = self.plan("ddos", start_jitter=3.0)
        self.assertEqual(a, b)
        self.assertTrue(all(0 <= f["offset"] <= 3 for f in a if f["role"] != "flood"))
        self.assertTrue(all(f["offset"] == 10 for f in a if f["role"] == "flood"))

    def test_commands(self):
        flows, _ = self.plan("ddos")
        flood = next(f for f in flows if f["role"] == "flood")
        cmd = traffic.client_cmd(flood, "10.0.0.25", 40)
        self.assertIn("sleep 10;", cmd)
        self.assertIn("-l 64", cmd)
        self.assertIn("-t 30", cmd)                                  # stops with the others
        self.assertIn("-b 4M", cmd)
        self.assertIn("-c 6", traffic.ping_cmd("10.0.0.2", dict(self.cfg, duration=3), "/x"))
        self.assertIn("-p 5001", traffic.server_cmd(flows[0], "/x"))

    def test_warning_for_non_server_receiver(self):
        flows, _ = self.plan("te", te_pairs="h1:h2")
        self.assertEqual(len(traffic.warnings(flows, self.servers)), 1)


class AppConfig(unittest.TestCase):
    def test_app_takes_thresholds_from_config(self):
        c = dict(config.defaults(), fabric_bw=20.0, police_limit=2.0, rate_window=4)
        a = app.App({"te"}, cfg=c, logging=False)
        self.assertEqual(a.capacity, 20e6)
        self.assertEqual(set(a.limits.values()), {2e6})
        self.assertEqual(len(a.limits), 24)                           # clients only
        self.assertEqual(a.port_win.window, 4)

    def test_police_margin_parameter(self):
        self.assertEqual(logic.police_actions({"m": 5.3e6}, {"m": 5e6}, {}, 0, 10, 0.7, margin=1.05)[0], ["m"])


class Measure(unittest.TestCase):
    def test_parse_real_iperf_output(self):
        ticks = measure.parse_iperf(IPERF_LOG)
        self.assertEqual(len(ticks), 3)                              # 3 s summary line dropped
        self.assertEqual(ticks[0], (0.0, 1.0, 4.2, 0, 8195))

    def test_flow_stats_settle_and_offset(self):
        ticks = measure.parse_iperf(iperf_lines([1, 1, 5, 5], lost=100, total=1000))
        self.assertEqual(measure.flow_stats(ticks, settle=2), (5.0, 10.0))
        self.assertEqual(measure.flow_stats(ticks, settle=12, offset=10), (5.0, 10.0))

    def test_ping(self):
        self.assertEqual(measure.parse_ping(PING_LOG), (20.11, 5.0))
        self.assertEqual(measure.parse_ping(""), (None, None))

    def test_jain_and_mean_std(self):
        self.assertAlmostEqual(measure.jain([4, 4, 4]), 1.0)
        self.assertAlmostEqual(measure.jain([10, 0, 0]), 1 / 3)
        self.assertEqual(measure.mean_std([2, 4, 6]), (3, 4.0, 2.0))
        self.assertEqual(measure.mean_std([5]), (1, 5.0, None))
        self.assertEqual(measure.mean_std([None, 1, 3]), (2, 2.0, 1.414))


def fake_phase(root, rep, scenario, phase, flows, events=(), t0=1000.0, ping=PING_LOG):
    """Writes a phase folder the way experiment.py does."""
    d = os.path.join(root, f"rep{rep}", f"{scenario}_{phase}")
    os.makedirs(d)
    meta = {"scenario": scenario, "phase": phase, "rep": rep, "settle": 2, "duration": 6, "t0": t0,
            "flows": [], "ping": {"src": "h3", "dst": "h25", "log": "ping.log"}}
    for i, (src, dst, role, offset, rates, lost) in enumerate(flows):
        log = f"iperf_{i}.log"
        meta["flows"].append(dict(src=src, dst=dst, rate=4, pkt=1470, role=role, offset=offset, port=5001 + i, log=log))
        open(os.path.join(d, log), "w").write(iperf_lines(rates, lost=lost))
    open(os.path.join(d, "ping.log"), "w").write(ping)
    json.dump(meta, open(os.path.join(d, "meta.json"), "w"))
    if events:
        with open(os.path.join(d, "events.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["time", "feature", "event", "subject", "detail"])
            w.writerows(events)
    return d


class MeasureRuns(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_ddos_metrics(self):
        flows = [("h1", "h25", "legit", 0, [2, 2, 2, 2, 2, 2], 0),
                 ("h21", "h22", "bulk", 0, [30] * 6, 0),
                 ("h9", "h25", "flood", 2, [4, 0, 0, 0], 0)]
        ev = [(1000.0, "app", "START", "ddos", ""), (1006.5, "ddos", "BLOCK", "h9", "8000 pkt/s"),
              (1007.0, "ddos", "BLOCK", "h21", "false alarm")]
        d = fake_phase(self.root, 1, "ddos", "after", flows, ev)
        rows, m, timeline = measure.phase_metrics(d)
        self.assertEqual(m["detect_s"], 4.5)                          # flood starts at t0 + 2
        self.assertEqual((m["blocked"], m["false_pos"], m["actions"]), (1, 1, 2))
        self.assertEqual(m["goodput_total"], 2.0)                     # legit only, bulk and flood excluded
        self.assertEqual(m["flood_goodput"], 1.0)                     # mean of the 4 flood seconds
        self.assertEqual(m["ping_ms"], 20.11)
        self.assertEqual(max(t[2] for t in timeline if t[1] == "flood"), 6.0)   # shifted by the offset

    def test_ddos_before_has_no_detection(self):
        d = fake_phase(self.root, 1, "ddos", "before", [("h1", "h25", "legit", 0, [1] * 6, 0)])
        self.assertIsNone(measure.phase_metrics(d)[1]["detect_s"])

    def test_repeats_mean_and_std_and_tables(self):
        for rep, rate in ((1, 3), (2, 5)):
            fake_phase(self.root, rep, "te", "before", [("h1", "h25", "main", 0, [rate] * 6, 100)])
            fake_phase(self.root, rep, "te", "after", [("h1", "h25", "main", 0, [4] * 6, 0)],
                       [(1001.0, "te", "REROUTE", "h1>h25", "x")])
        records, stats = measure.write_tables(self.root)
        self.assertEqual(len(records), 4)
        g = {(s["phase"], s["metric"]): s for s in stats}
        self.assertEqual((g[("before", "goodput_total")]["mean"], g[("before", "goodput_total")]["std"]), (4.0, 1.414))
        self.assertEqual(g[("after", "goodput_total")]["std"], 0.0)
        self.assertEqual(g[("after", "actions")]["mean"], 1.0)
        for f in ("summary_mean_std.csv", "summary.md", "rep1/te_summary.csv", "rep2/te_summary.csv"):
            self.assertTrue(os.path.exists(os.path.join(self.root, f)), f)
        rows = list(csv.DictReader(open(os.path.join(self.root, "rep1", "te_summary.csv"))))
        self.assertEqual([r["phase"] for r in rows], ["before", "after"])
        self.assertIn("4 ± 1.414", open(os.path.join(self.root, "summary.md")).read())

    def test_analyse_run_writes_tables(self):
        fake_phase(self.root, 1, "police", "before", [("h5", "h27", "main", 0, [9] * 6, 0)])
        fake_phase(self.root, 1, "police", "after", [("h5", "h27", "main", 0, [5] * 6, 0)])
        analyse.analyse_run(self.root)
        self.assertTrue(os.path.exists(os.path.join(self.root, "summary_mean_std.csv")))


LEGACY = os.path.join(HERE, "results", "legacy_2026-11-16_raw")


@unittest.skipUnless(os.path.exists(os.path.join(LEGACY, "te_summary.csv")), "16 Nov results not present")
class LegacyResults(unittest.TestCase):
    """The 16 Nov summary numbers must follow from the per-second files with the same settle rule."""

    def test_summary_goodput_matches_per_second_files(self):
        for sc in ("te", "police"):
            for r in csv.DictReader(open(os.path.join(LEGACY, f"{sc}_summary.csv"))):
                if r["flow"] == "TOTAL":
                    continue
                pts = [(int(x["t"]), float(x["mbps"])) for x in
                       csv.DictReader(open(os.path.join(LEGACY, f"{r['phase']}_{r['flow']}.csv")))]
                steady = [v for t, v in pts if t - 1 >= 15]           # tick start >= settle
                self.assertAlmostEqual(sum(steady) / len(steady), float(r["goodput"]), delta=0.01,
                                       msg=f"{r['phase']} {r['flow']}")

    def test_legacy_analysis_writes_only_to_a_new_folder(self):
        out = tempfile.mkdtemp()
        try:
            before = sorted(os.listdir(LEGACY))
            analyse.analyse_legacy(LEGACY, out)
            self.assertEqual(sorted(os.listdir(LEGACY)), before)
            self.assertIn("jain", open(os.path.join(out, "summary.md")).read())
        finally:
            shutil.rmtree(out)


if __name__ == "__main__":
    unittest.main()
