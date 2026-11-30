#!/usr/bin/env python3
"""Offline tests for the 22 Nov proposal algorithms. No ONOS or Mininet needed.

Covers logic.py (link failure, adaptive threshold, TVC, max-min share, AIMD),
detect.py (features, model scoring, graded mitigation), traffic.py (TC8, TC9,
TC11, labelled generator), measure.py (new metrics) and app.py decisions
against a fake ONOS that records every rule and meter.

    ./run.sh test        (runs everything in tests/)
"""
import csv, json, math, os, random, shutil, tempfile, unittest
import app, config, detect, fattree, logic, measure, traffic
from test_logic import DEV, G, HOSTLOC, MAC, P, flows_on, fake_phase, iperf_lines

MBIT = 1e6


def without(graph, *pairs):
    """Copy of graph with the named links removed in both directions."""
    g = {a: dict(nb) for a, nb in graph.items()}
    for x, y in pairs:
        g[DEV[x]].pop(DEV[y], None)
        g[DEV[y]].pop(DEV[x], None)
    return g


# Link failure -------------------------------------------------------------
class LinkFailure(unittest.TestCase):
    def setUp(self):
        self.pair = (MAC["h1"], MAC["h25"])
        self.path = P("e1", "a1", "c1", "a7", "e7")
        self.flows = flows_on(self.pair, self.path, 4 * MBIT)
        self.g2 = without(G, ("e1", "a1"))

    def test_changes_both_directions(self):
        down, up = logic.link_changes(G, self.g2)
        self.assertEqual(down, {(DEV["e1"], DEV["a1"]), (DEV["a1"], DEV["e1"])})
        self.assertEqual(up, set())
        self.assertEqual(logic.link_changes(self.g2, G), (set(), down))

    def test_stranded_pair_found(self):
        down, _ = logic.link_changes(G, self.g2)
        self.assertEqual(logic.stranded_pairs(self.flows, down, G), {self.pair})
        other = flows_on((MAC["h2"], MAC["h26"]), P("e1", "a2", "c3", "a8", "e7"), 4 * MBIT)
        self.assertEqual(logic.stranded_pairs(other, down, G), set())

    def test_repath_avoids_dead_link_same_length(self):
        out = logic.repath_targets({self.pair}, self.g2, HOSTLOC, {}, {self.pair: 4 * MBIT}, 10 * MBIT)
        (pair, path, worst), = out
        self.assertEqual(pair, self.pair)
        self.assertEqual(len(path), 5)
        self.assertEqual(path[1], DEV["a2"])                 # the only way out of e1 now
        self.assertAlmostEqual(worst, 0.4)

    def test_repath_spreads_two_flows(self):
        p2 = (MAC["h2"], MAC["h26"])
        out = logic.repath_targets({self.pair, p2}, self.g2, HOSTLOC, {},
                                   {self.pair: 4 * MBIT, p2: 4 * MBIT}, 10 * MBIT)
        self.assertTrue(all(path[1] == DEV["a2"] for _, path, _ in out))
        self.assertEqual(sorted(round(w, 3) for *_, w in out), [0.4, 0.8])   # 2nd placement sees the 1st

    def test_unreachable_skipped(self):
        g = without(G, ("e1", "a1"), ("e1", "a2"))
        self.assertEqual(logic.repath_targets({self.pair}, g, HOSTLOC, {}, {}, 10 * MBIT), [])
        self.assertIsNone(logic.shortest_hops(g, DEV["e1"], DEV["e7"]))
        self.assertEqual(logic.shortest_hops(G, DEV["e1"], DEV["e7"]), 4)
        self.assertEqual(logic.shortest_hops(G, DEV["e1"], DEV["e2"]), 2)


# Adaptive threshold and TVC ------------------------------------------------
class Threshold(unittest.TestCase):
    def test_ewma_math(self):
        b = logic.Baseline(rounds=15, beta=1.2, floor=0, sigmas=3)
        self.assertAlmostEqual(b.alpha, 0.125)
        b.update("h", 4.0)
        mu, var = b.s["h"]
        self.assertAlmostEqual(mu, 0.5)
        self.assertAlmostEqual(var, 0.875 * 4.0 * 0.5)       # (1 - a)(var + diff * a * diff)
        self.assertAlmostEqual(b.threshold("h"), 1.2 * (0.5 + 3 * math.sqrt(1.75)))

    def test_floor_for_idle_host(self):
        b = logic.Baseline(floor=1e6)
        self.assertEqual(b.threshold("new"), 1e6)
        for _ in range(20):
            b.update("idle", 1e4)
        self.assertEqual(b.threshold("idle"), 1e6)

    def test_constant_rate_converges_to_beta_mu(self):
        b = logic.Baseline(floor=0)
        for _ in range(300):
            b.update("h", 4e6)
        self.assertAlmostEqual(b.threshold("h"), 1.2 * 4e6, delta=1e3)

    def m(self):
        return logic.Monitor(rounds=15, beta=1.2, floor_bps=1e6, floor_pps=300, tvc_max=3)

    def test_flood_flagged_on_third_round_and_baseline_frozen(self):
        m = self.m()
        for _ in range(10):
            self.assertEqual(m.observe({"h": 0.2e6}, {"h": 20}), [])
        thr = m.bps.threshold("h")
        got = [m.observe({"h": 4e6}, {"h": 8000}) for _ in range(4)]
        self.assertEqual(got, [[], [], ["h"], ["h"]])
        self.assertEqual(m.tvc["h"], 4)
        self.assertEqual(m.bps.threshold("h"), thr)           # a flood does not teach the threshold
        self.assertEqual(m.over_rounds("h"), 4)

    def test_burst_under_three_rounds_never_flagged(self):
        m = self.m()
        seq = [0.5e6] * 5 + [6e6, 6e6] + [0.5e6] * 3 + [6e6, 6e6] + [0.5e6]
        flagged = [m.observe({"h": r}, {"h": r / 12000}) for r in seq]
        self.assertTrue(all(f == [] for f in flagged))
        self.assertEqual(m.tvc["h"], 0)

    def test_packet_rate_alone_trips(self):
        m = self.m()
        hits = [m.observe({"h": 0.5e6}, {"h": 1500}) for _ in range(3)]   # under 1 Mbit/s, many packets
        self.assertEqual(hits[-1], ["h"])

    def test_normal_verdict_lets_heavy_user_settle(self):
        m = self.m()
        rounds_flagged = 0
        for _ in range(30):
            f = m.observe({"h": 6e6}, {"h": 500})
            if f:
                rounds_flagged += 1
                m.normal("h", 6e6, 500)                       # the model said normal
        self.assertLessEqual(rounds_flagged, 2)
        self.assertEqual(m.observe({"h": 6e6}, {"h": 500}), [])

    def test_frozen_host_does_not_learn_when_clean(self):
        m = self.m()
        m.observe({"h": 0.0}, {"h": 0}, frozen={"h"})
        self.assertNotIn("h", m.bps.s)


# Max-min fair share and AIMD -------------------------------------------------
class FairShare(unittest.TestCase):
    def test_water_filling(self):
        self.assertEqual(logic.max_min_share({"a": 2, "b": 8, "c": 8}, 10), {"a": 2, "b": 4, "c": 4})
        self.assertEqual(logic.max_min_share({"a": 1, "b": 2}, 10), {"a": 1, "b": 2})
        self.assertEqual(logic.max_min_share({"a": 30}, 10), {"a": 10})
        s = logic.max_min_share({"a": 3, "b": 30}, 10)
        self.assertEqual((s["a"], s["b"]), (3, 7))

    def test_properties_random(self):
        rng = random.Random(7)
        for _ in range(200):
            d = {f"h{i}": rng.uniform(0, 12) for i in range(rng.randint(1, 8))}
            cap = rng.uniform(1, 30)
            s = logic.max_min_share(d, cap)
            self.assertLessEqual(sum(s.values()), cap + 1e-9)
            for h in d:
                self.assertLessEqual(s[h], d[h] + 1e-9)
            if sum(d.values()) <= cap:
                self.assertTrue(all(abs(s[h] - d[h]) < 1e-9 for h in d))
            else:                                             # no one capped below a less-demanding host
                top = max(s.values())
                for h in d:
                    self.assertTrue(abs(s[h] - d[h]) < 1e-9 or abs(s[h] - top) < 1e-9)

    def test_bottleneck_share(self):
        p1, p2 = (MAC["h5"], MAC["h27"]), (MAC["h6"], MAC["h28"])
        path = P("e2", "a1", "c1", "a7", "e7")
        flows = flows_on(p1, path, 9 * MBIT) + flows_on(p2, P("e2", "a1", "c2", "a7", "e7"), 3 * MBIT)
        paths = logic.pair_paths(flows, HOSTLOC, G)
        self.assertEqual(paths[p1][0], path)
        util = {(DEV["e2"], DEV["a1"]): 1.0, (DEV["a1"], DEV["c1"]): 0.9}
        link, u, share = logic.bottleneck_share(MAC["h5"], paths, util,
                                                {MAC["h5"]: 30 * MBIT, MAC["h6"]: 3 * MBIT}, 10 * MBIT)
        self.assertEqual(link, (DEV["e2"], DEV["a1"]))
        self.assertEqual(u, 1.0)
        self.assertAlmostEqual(share, 7 * MBIT)
        self.assertEqual(logic.bottleneck_share(MAC["h9"], paths, util, {}, 10 * MBIT), (None, 0.0, None))

    def test_aimd(self):
        self.assertEqual(logic.aimd(10, 3, True, 0.5), 5)
        self.assertEqual(logic.aimd(5, 4, True, 0.5), 4)      # halving never goes below the fair share
        self.assertEqual(logic.aimd(5, 4, False, 0.5), 5.5)


# Detection features and models --------------------------------------------------
def stump_model(path, feature=0, cond=2000.0, left=-2.0, right=3.0, base="5E-1"):
    """A one-split xgboost JSON model: x[feature] < cond -> left leaf, else right leaf."""
    m = {"learner": {"feature_names": list(detect.FEATURES), "objective": {"name": "binary:logistic"},
                     "learner_model_param": {"base_score": f"[{base}]"},
                     "gradient_booster": {"model": {"trees": [{
                         "left_children": [1, -1, -1], "right_children": [2, -1, -1],
                         "split_indices": [feature, 0, 0], "split_conditions": [cond, left, right],
                         "default_left": [1, 0, 0], "base_weights": [0.0, left, right]}]}}}}
    with open(path, "w") as f:
        json.dump(m, f)
    return path


class Features(unittest.TestCase):
    def test_nine_features(self):
        a, b, v, w = "a", "b", "victim", "web"
        pairs = {(a, v): 4e6, (b, v): 1e6, (v, b): 0.5e6, (a, w): 0.1e6, ("x", "y"): 10.0}
        f = detect.host_features({a: 4.1e6, b: 1e6, v: 0.5e6, "idle": 0}, {a: 8000, b: 100, v: 50, "idle": 0},
                                 pairs, {a: 0.5e6}, {a: 6.0})
        self.assertNotIn("idle", f)
        x = dict(zip(detect.FEATURES, f[a]))
        self.assertEqual(x["pps"], 8000)
        self.assertAlmostEqual(x["mbps"], 4.1)
        self.assertAlmostEqual(x["avg_bytes"], round(4.1e6 / 8 / 8000, 1))
        self.assertEqual(x["n_dst"], 2)
        self.assertEqual(x["reverse"], 0.0)                   # UDP flood: nothing comes back
        self.assertAlmostEqual(x["growth"], 4.1)              # rate / max(mean, 1 Mbit/s floor)
        self.assertEqual(x["fan_in"], 2)                      # a and b both send to the victim
        self.assertAlmostEqual(x["dst_share"], 0.8)
        self.assertEqual(x["over_s"], 6.0)
        xb = dict(zip(detect.FEATURES, f[b]))
        self.assertAlmostEqual(xb["reverse"], 0.5)

    def test_entropy(self):
        even = {("a", "x"): 1e6, ("b", "y"): 1e6, ("c", "z"): 1e6}
        self.assertEqual(detect.dst_entropy(even)[0], 1.0)
        skew = {("a", "v"): 9e6, ("b", "v"): 9e6, ("c", "z"): 0.1e6, ("d", "y"): 0.1e6}
        h, top = detect.dst_entropy(skew)
        self.assertLess(h, 0.2)
        self.assertEqual(top, "v")


class Models(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_xgb_json_scorer(self):
        m = detect.XGBModel(stump_model(os.path.join(self.tmp, "m.json")))
        x = [5000, 4, 64, 1, 0, 4, 2, 0.5, 6]
        self.assertAlmostEqual(m.predict(x), 1 / (1 + math.exp(-3.0)))      # base 0.5 = margin 0
        self.assertAlmostEqual(m.predict([100] + x[1:]), 1 / (1 + math.exp(2.0)))
        self.assertAlmostEqual(m.predict([None] + x[1:]), 1 / (1 + math.exp(2.0)))  # missing goes default_left
        p, top = m.explain(x)
        self.assertEqual(top[0][0], "pps")

    def test_base_score_offsets_margin(self):
        m = detect.XGBModel(stump_model(os.path.join(self.tmp, "m.json"), base="2E-1"))
        self.assertAlmostEqual(m.margin([5000] + [0] * 8), math.log(0.2 / 0.8) + 3.0)

    def test_rule_model_and_fallback(self):
        r = detect.RuleModel(2000, 200)
        self.assertEqual(r.predict([8000, 4, 64, 1, 0, 1, 1, 1, 6]), 1.0)
        self.assertEqual(r.predict([8000, 90, 1500, 1, 0, 1, 1, 1, 6]), 0.0)     # big packets
        self.assertEqual(r.predict([1500, 1, 64, 1, 0, 1, 1, 1, 6]), 0.0)        # under the old limit
        model, desc = detect.load_model(os.path.join(self.tmp, "missing.json"))
        self.assertIsInstance(model, detect.RuleModel)
        self.assertIn("fixed rule", desc)


class Mitigation(unittest.TestCase):
    def test_grades(self):
        m = detect.Mitigator(0.5, 0.9, 10, 60)
        self.assertEqual(m.decide("a", 0.95), "block")
        self.assertEqual(m.decide("a", 0.6), "quarantine")
        self.assertIsNone(m.decide("a", 0.3))
        m.start("a", "quarantine", 0, 0.6)
        self.assertIsNone(m.decide("a", 0.7))                  # already quarantined
        self.assertEqual(m.decide("a", 0.95), "block")         # escalates
        m.trusted.add("b")
        self.assertIsNone(m.decide("b", 0.99))

    def test_release_after_hold_and_doubling(self):
        m = detect.Mitigator(0.5, 0.9, 10, 60)
        self.assertEqual(m.start("a", "block", 0, 0.99), 10)
        self.assertEqual(m.releases({"a": True}, 2), [])
        self.assertEqual(m.releases({"a": False}, 4), [])       # a loud round resets the calm clock
        self.assertEqual(m.releases({"a": True}, 6), [])
        self.assertEqual(m.releases({"a": True}, 16), ["a"])
        m.end("a", 16)
        self.assertEqual(m.start("a", "block", 30, 0.99), 20)  # again within 60 s
        m.end("a", 60)
        self.assertEqual(m.start("a", "block", 70, 0.99), 40)
        m.end("a", 120)
        self.assertEqual(m.start("a", "block", 200, 0.99), 10)  # quiet for longer than 60 s: back to 10

    def test_escalation_keeps_hold(self):
        m = detect.Mitigator(0.5, 0.9, 10, 60)
        m.start("a", "quarantine", 0, 0.6)
        self.assertEqual(m.start("a", "block", 4, 0.95), 10)
        self.assertEqual(m.active["a"]["kind"], "block")


# Traffic plans -------------------------------------------------------------------
class NewScenarios(unittest.TestCase):
    def plan(self, key, **over):
        cfg = dict(config.defaults(), **over)
        c, s = fattree.hosts_by_role(cfg)
        return traffic.plan(cfg, key, c, s, random.Random(1))

    def test_linkfail_uses_te_traffic(self):
        self.assertEqual([(f["src"], f["dst"]) for f in self.plan("linkfail")[0]],
                         [(f["src"], f["dst"]) for f in self.plan("te")[0]])
        self.assertEqual(config.features("linkfail"), "te")

    def test_burst_pieces(self):
        flows, ping = self.plan("burst", duration=40, burst_on=4, burst_off=8)
        bursts = [f for f in flows if f["role"] == "burst"]
        self.assertEqual([f["offset"] for f in bursts], [0, 12, 24, 36])
        self.assertTrue(all(f["length"] == 4 for f in bursts))
        self.assertEqual(len({f["port"] for f in flows}), len(flows))
        self.assertIn("-t 4 ", traffic.client_cmd(bursts[1], "10.0.0.30", 40))
        self.assertEqual(config.features("burst"), "police")

    def test_hard_cases(self):
        flows, ping = self.plan("hard")
        by = {}
        for f in flows:
            by.setdefault(f["role"], []).append(f)
        slow = next(f for f in by["flood"] if f["src"] == "h11")
        self.assertAlmostEqual(slow["rate"] * 1e6 / 8 / slow["pkt"], 1500, delta=1)
        self.assertEqual(len(by["flood"]), 5)
        self.assertEqual(by["voip"][0]["pkt"], 120)
        self.assertNotIn(ping[0], {f["src"] for f in flows})
        self.assertEqual(set(config.features("hard+te").split(",")), {"ddos", "te"})

    def test_tcp_flow_commands(self):
        f = dict(src="h1", dst="h25", rate=4, pkt=1470, role="legit", offset=0, port=5001, proto="tcp")
        self.assertNotIn("-u", traffic.server_cmd(f, "x.log"))
        self.assertNotIn(" -u ", traffic.client_cmd(f, "10.0.0.25", 30))

    def test_transport_tcp_te_and_linkfail_are_bulk_tcp(self):
        for key in ("te", "linkfail"):
            flows, _ = self.plan(key, transport="tcp")
            self.assertTrue(all(f["proto"] == "tcp" and f["greedy"] for f in flows))
            cmd = traffic.client_cmd(dict(flows[0], clog="c.log"), "10.0.0.25", 40)
            self.assertNotIn(" -u ", cmd)
            self.assertNotIn(" -b ", cmd)                         # unpaced: TCP takes what it gets
            self.assertIn(" -e ", cmd)
            self.assertIn("> c.log", cmd)
        lf, _ = self.plan("linkfail", transport="tcp")
        self.assertIn("-i 0.1", traffic.server_cmd(lf[0], "s.log"))
        self.assertEqual(self.plan("te")[0][0].get("proto"), None)     # udp stays the default

    def test_transport_tcp_police_greedy_host_has_parallel_streams(self):
        flows, _ = self.plan("police", transport="tcp", tcp_streams=8)
        greedy, *others = flows
        self.assertIn(" -P 8 ", traffic.client_cmd(greedy, "10.0.0.27", 40))
        self.assertNotIn(" -b ", traffic.client_cmd(greedy, "10.0.0.27", 40))
        for f in others:
            self.assertIn(" -b 3M", traffic.client_cmd(f, "10.0.0.28", 40))    # app-paced TCP

    def test_transport_tcp_ddos_is_a_spoofed_syn_flood(self):
        flows, _ = self.plan("ddos", transport="tcp", syn_pps=12000)
        floods = [f for f in flows if f["role"] == "flood"]
        legit = [f for f in flows if f["role"] == "legit"]
        self.assertEqual(len(floods), 2)
        service = legit[0]["port"]
        for f in floods:
            self.assertEqual(f["dport"], service)                   # aimed at the victim's real service
            cmd = traffic.client_cmd(f, "10.0.0.25", 40)
            self.assertIn("hping3 -S --rand-source", cmd)
            self.assertIn("-i u83 ", cmd)                          # 1e6 / 12000 pkt/s
            self.assertIn("syncount.py spoofsyn", traffic.server_cmd(f, "x.log"))
        self.assertTrue(all(f["proto"] == "tcp" for f in flows if f["role"] != "flood"))
        bulk = next(f for f in flows if f["role"] == "bulk")
        self.assertTrue(bulk["greedy"])

    def test_pulse_scenario(self):
        flows, ping = self.plan("pulse", duration=75)
        pulses = [f for f in flows if f["src"] == "h19"]
        self.assertEqual([(f["offset"], f["length"]) for f in pulses], [(10.0, 12.0), (42.0, 12.0)])
        grey = [f for f in flows if f["src"] in ("h11", "h12")]
        self.assertTrue(all(f["role"] == "flood" and f["pkt"] == 958 for f in grey))
        self.assertAlmostEqual(grey[0]["rate"] * 1e6 / 8 / 958, 500, delta=1)
        self.assertNotIn(ping[0], {f["src"] for f in flows})
        self.assertEqual(config.features("pulse"), "ddos")
        self.assertNotIn("pulse", config.scenarios(config.defaults()))      # long: run only when named

    def test_generator_labels_and_roles(self):
        cfg = config.defaults()
        c, s = fattree.hosts_by_role(cfg)
        attacks = 0
        for seed in range(30):
            flows, attack = traffic.gen_plan(cfg, c, s, random.Random(seed), 120)
            roles = {}
            for f in flows:
                self.assertEqual(roles.setdefault(f["src"], f["role"]), f["role"])   # one role per host
                self.assertLessEqual(f["offset"] + (f.get("length") or 0), 120)
            self.assertEqual(set(attack), {f["src"] for f in flows if f["role"] == "flood"})
            for a, b in attack.values():
                self.assertTrue(0 < a < b <= 120)
            attacks += bool(attack)
        self.assertTrue(10 < attacks < 30)
        f1, _ = traffic.gen_plan(cfg, c, s, random.Random(5), 120)
        f2, _ = traffic.gen_plan(cfg, c, s, random.Random(5), 120)
        self.assertEqual(f1, f2)                                # seeded: repeatable


# Metrics --------------------------------------------------------------------------
class NewMetrics(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_outage(self):
        ticks = [(float(t), t + 1.0, 4.0 if not 20 <= t < 23 else 0.2, 0, 100) for t in range(0, 40)]
        self.assertEqual(measure.outage(ticks, 0, 20), 3)
        slower = [(float(t), t + 1.0, 4.0 if t < 20 else 1.3, 0, 100) for t in range(0, 40)]
        self.assertEqual(measure.outage(slower, 0, 20), 0)      # less capacity is not an outage
        gap = [t for t in ticks if not 20 <= t[0] < 25]          # iperf printed nothing for 5 s
        self.assertEqual(measure.outage(gap, 0, 20), 5)
        flaky = [(float(t), t + 1.0, 4.0 if t not in (20, 21, 25, 30) else 0.1, 0, 100) for t in range(0, 40)]
        self.assertEqual(measure.outage(flaky, 0, 20), 2)       # the longest blackout, not the sum

    def test_outage_at_tenth_of_a_second(self):
        ticks = [(t / 10, t / 10 + 0.1, 4.0, 0, 30) for t in range(0, 400) if not 200 <= t < 203]
        self.assertAlmostEqual(measure.outage(ticks, 0, 20.0), 0.3)

    def test_tcp_server_parallel_streams_are_summed(self):
        text = ("[  1] 0.0000-1.0000 sec  0.375 MBytes  3.00 Mbits/sec\n"
                "[  2] 0.0000-1.0000 sec  0.250 MBytes  2.00 Mbits/sec\n"
                "[SUM] 0.0000-1.0000 sec  0.625 MBytes  5.00 Mbits/sec\n"
                "[  1] 1.0000-2.0000 sec  0.375 MBytes  3.00 Mbits/sec\n"
                "[  2] 1.0000-1.9991 sec  0.250 MBytes  2.00 Mbits/sec\n"
                "[  1] 0.0000-2.0010 sec  0.750 MBytes  3.00 Mbits/sec\n")
        ticks = measure.parse_iperf(text)
        self.assertEqual([round(t[2], 2) for t in ticks], [5.0, 5.0])
        self.assertTrue(all(t[3] == t[4] == 0 for t in ticks))

    def test_tcp_client_retransmits_and_rtt(self):
        head = "[  1] local 10.0.0.1 port 1 connected (icwnd/mss/irtt=14/1448/2000)\n"
        line = "[  1] {a}.0000-{b}.0000 sec  1.38 MBytes  11.6 Mbits/sec  11/0  {r}  60K/{rtt}(500) us  20\n"
        text = head + "".join(line.format(a=a, b=a + 1, r=10 if a >= 2 else 99, rtt=20000) for a in range(4))
        retx, rtt = measure.parse_tcp_client(text, settle=2)
        segs = 2 * 1.38 * 1024 ** 2 / 1448
        self.assertAlmostEqual(retx, round(100 * 20 / segs, 3))       # settle skips the first 2 s
        self.assertEqual(rtt, 20.0)
        self.assertEqual(measure.parse_tcp_client("", 0), (None, None))

    def test_link_load(self):
        p = os.path.join(self.root, "util.csv")
        with open(p, "w") as f:
            f.write("time,link,util\n100,e1-a1,0.9\n100,a1-c1,0.5\n100,c1-a7,0.05\n"
                    "102,e1-a1,0.7\n102,a1-c1,0.6\n102,c2-a7,0.6\n200,e1-a1,1.0\n")
        self.assertEqual(measure.link_load(p, 100, 150), {"util_max": 80.0, "core_links": 1.5})
        self.assertEqual(measure.link_load(os.path.join(self.root, "none.csv"), 0, 1), {})

    def test_quarantine_count_and_longest_hold(self):
        d = fake_phase(self.root, 1, "pulse", "after",
                       [("h17", "h25", "legit", 0, [2] * 6, 0), ("h19", "h25", "flood", 2, [1] * 4, 0),
                        ("h11", "h26", "flood", 2, [4] * 4, 0)],
                       events=[(1004, "ddos", "QUARANTINE", "h11", "P=0.73 (...), meter 1 Mbit/s, hold 10 s"),
                               (1005, "ddos", "BLOCK", "h19", "P=1.00 (...) at e5 port 3, hold 10 s"),
                               (1030, "ddos", "UNBLOCK", "h19", ""),
                               (1050, "ddos", "BLOCK", "h19", "P=1.00 (...) at e5 port 3, hold 20 s")])
        m = measure.phase_metrics(d)[1]
        self.assertEqual((m["quarantined"], m["hold_max"], m["blocked"], m["false_pos"]), (1, 20.0, 2, 0))

    def test_hard_detection_counts_quarantine(self):
        d = fake_phase(self.root, 1, "hard", "after",
                       [("h17", "h25", "legit", 0, [2] * 6, 0), ("h21", "h27", "voip", 0, [3] * 6, 0),
                        ("h11", "h25", "flood", 2, [1] * 4, 0)],
                       events=[(1005.5, "ddos", "QUARANTINE", "h11", ""), (1006, "ddos", "NORMAL", "h21", "")])
        m = measure.phase_metrics(d)[1]
        self.assertEqual((m["blocked"], m["false_pos"], m["detect_s"]), (1, 0, 3.5))
        self.assertEqual(m["voip_goodput"], 3.0)


class Labels(unittest.TestCase):
    def test_attack_window_transitions_and_idle_rows(self):
        import train
        root = tempfile.mkdtemp()
        try:
            d = os.path.join(root, "ds", "run01")
            os.makedirs(d)
            json.dump({"t0": 100.0, "duration": 60, "attack": {"h11": [20, 40]}, "flows": []},
                      open(os.path.join(d, "meta.json"), "w"))
            with open(os.path.join(d, "features.csv"), "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["time", "host", *detect.FEATURES, "tvc", "thr_mbps", "thr_pps", "status",
                            "dst_entropy", "main_is_top"])
                for t in range(0, 60, 2):
                    for h, pps in (("h11", 5000), ("h1", 100), ("h2", 0.2)):
                        w.writerow([100 + t, h, pps, 1, 64, 1, 0, 1, 1, 1, 0, 0, 1, 300, "normal", 1, 0])
            X, y, g, ex = train.load([os.path.join(root, "ds")], 6.0)
            self.assertEqual(len(X), 30 + 30 - 6)                 # h2 idle; h11 loses 20-24 s and 42-46 s
            self.assertEqual(int(y.sum()), 8)                     # h11 at 26, 28, ..., 40 s
            self.assertTrue((X[:, 0] >= train.IDLE_PPS).all())
        finally:
            shutil.rmtree(root)


# App decisions against a fake ONOS -------------------------------------------------
class FakeOnos:
    app_id = "org.dcn.atc"

    def __init__(self):
        self.flows, self.meters, self.n = {}, {}, 0

    def add_flows(self, rules):
        out = []
        for r in rules:
            self.n += 1
            self.flows[(r["deviceId"], str(self.n))] = r
            out.append({"deviceId": r["deviceId"], "flowId": str(self.n)})
        return out

    def delete_flow(self, device, fid):
        del self.flows[(device, fid)]                          # KeyError on a double delete

    def add_meter(self, device, kbps, burst_kb=None):
        self.n += 1
        self.meters[(device, str(self.n))] = kbps
        return str(self.n)

    def delete_meter(self, device, mid):
        del self.meters[(device, mid)]

    down_ports = set()

    def get(self, path):
        dev = path.split("/")[2]
        return {"ports": [{"port": p, "isEnabled": (dev, p) not in self.down_ports}
                          for p in {p for d, p in self.down_ports if d == dev} | set(G.get(dev, {}).values())]}


class AppDecisions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cfg = dict(config.defaults(), model_path=os.path.join(self.tmp, "none.json"))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def make(self, features, **over):
        a = app.App(set(features), outdir=self.tmp, cfg=dict(self.cfg, **over))
        a.onos = FakeOnos()
        a.event = lambda *e: self.events.append(e[1:4])
        self.events = []
        return a

    def test_heavy_user_busy_link_gets_fair_share_then_aimd(self):
        a = self.make({"police"})
        h5, h6 = MAC["h5"], MAC["h6"]
        flows = flows_on((h5, MAC["h27"]), P("e2", "a1", "c1", "a7", "e7"), 9 * MBIT) + \
            flows_on((h6, MAC["h28"]), P("e2", "a1", "c2", "a7", "e7"), 3 * MBIT)
        paths = logic.pair_paths(flows, HOSTLOC, G)
        busy = {(DEV["e2"], DEV["a1"]): 1.0}
        rate = {h5: 30 * MBIT, h6: 3 * MBIT}
        a.flagged = [h5]
        a.run_police_adaptive(HOSTLOC, rate, {}, busy, paths, 0)
        self.assertEqual(a.policed[h5]["rate"], 15 * MBIT)              # max(fair share 8 - 3 = 5, F/2 15)
        self.assertEqual(self.events[-1][0], "METER")
        a.flagged = []
        a.run_police_adaptive(HOSTLOC, rate, {}, busy, paths, 2)
        self.assertEqual(a.policed[h5]["rate"], 7.5 * MBIT)
        a.run_police_adaptive(HOSTLOC, rate, {}, busy, paths, 4)
        self.assertEqual(a.policed[h5]["rate"], 5 * MBIT)               # floor: the fair share of 0.8 x 10
        self.assertEqual(len(a.onos.meters), 1)                          # old meters deleted
        quiet = {(DEV["e2"], DEV["a1"]): 0.5}
        a.run_police_adaptive(HOSTLOC, rate, {}, quiet, paths, 6)
        self.assertEqual(a.policed[h5]["rate"], 5.5 * MBIT)              # additive increase
        low = {h5: 6 * MBIT, h6: 3 * MBIT}                               # demand falls under the meter
        for t in range(8, 22, 2):
            a.run_police_adaptive(HOSTLOC, low, {}, quiet, paths, t)
        self.assertNotIn(h5, a.policed)
        self.assertEqual(self.events[-1][0], "RELEASE")
        self.assertEqual(a.onos.meters, {})

    def test_heavy_user_quiet_network_not_metered(self):
        a = self.make({"police"})
        h13 = MAC["h13"]
        flows = flows_on((h13, MAC["h29"]), P("e4", "a3", "c1", "a7", "e8"), 6 * MBIT)
        a.flagged = [h13]
        a.run_police_adaptive(HOSTLOC, {h13: 6 * MBIT}, {}, {(DEV["e4"], DEV["a3"]): 0.6},
                              logic.pair_paths(flows, HOSTLOC, G), 0)
        self.assertEqual(a.policed, {})
        self.assertEqual(self.events[-1][0], "NO_METER")
        self.assertEqual(a.monitor.tvc.get(h13, 0), 0)                   # police only: verdict resets TVC

    def test_flood_blocked_at_ingress_then_released(self):
        a = self.make({"ddos"})
        bot = MAC["h11"]
        a.flagged = [bot]
        a.feats = {bot: [8000, 4.1, 64, 1, 0, 4, 2, 0.6, 6]}
        a.run_ddos_model(HOSTLOC, {bot: 4.1 * MBIT}, {bot: 8000}, 0)
        self.assertIn(bot, a.blocked)
        rules = list(a.onos.flows.values())
        for rule in rules:
            kinds = {c["type"] for c in rule["selector"]["criteria"]}
            self.assertEqual(kinds, {"ETH_TYPE", "IN_PORT"})              # port match, no MAC to spoof
        self.assertEqual({c["ethType"] for r in rules for c in r["selector"]["criteria"] if c["type"] == "ETH_TYPE"},
                         {"0x800", "0x86dd"})                             # IPv6 floods dropped too, ARP passes
        self.assertEqual(rule["treatment"]["instructions"], [])        # drop
        self.assertEqual(rule["priority"], app.PRIO_BLOCK)
        a.flagged = []
        for t in range(2, 14, 2):
            a.run_ddos_model(HOSTLOC, {bot: 0}, {bot: 0}, t)
        self.assertNotIn(bot, a.blocked)
        self.assertEqual(a.onos.flows, {})
        self.assertEqual([e[0] for e in self.events], ["BLOCK", "UNBLOCK"])

    def test_tcp_receiver_acks_are_not_scored(self):
        a = self.make({"ddos"})
        rx = MAC["h22"]
        a.flagged = [rx]
        # 980 pkt/s of 66 B ACKs, gets 10 x (capped) what it sends: the receiver of a bulk TCP transfer
        a.feats = {rx: [980, 0.52, 66, 1, 10.0, 0.52, 1, 1.0, 6]}
        a.model = detect.RuleModel(pps_limit=500, small_bytes=200)   # a scorer that would block it
        a.run_ddos_model(HOSTLOC, {rx: 0.52 * MBIT}, {rx: 980}, 0)
        self.assertNotIn(rx, a.blocked)
        self.assertEqual(self.events[-1][0], "NORMAL")
        self.assertIn("responder", self.events[-1][2] if len(self.events[-1]) > 2 else "")
        a.feats[rx][4] = 0.0                                          # nothing comes back: a flood
        a.flagged = [rx]
        a.run_ddos_model(HOSTLOC, {rx: 0.52 * MBIT}, {rx: 980}, 2)
        self.assertIn(rx, a.blocked)

    def test_quarantine_then_escalate(self):
        a = self.make({"ddos"})
        h = MAC["h11"]
        scores = iter([0.6, 0.95])
        a.model = type("M", (), {"explain": lambda self, x: (next(scores), [("pps", x[0], 1.0)])})()
        a.flagged, a.feats = [h], {h: [3000, 1, 64, 1, 0, 3, 1, 1, 6]}
        a.run_ddos_model(HOSTLOC, {h: MBIT}, {h: 3000}, 0)
        self.assertEqual(a.policed[h]["kind"], "quarantine")
        self.assertEqual(list(a.onos.meters.values()), [1000])          # 1 Mbit/s
        a.run_ddos_model(HOSTLOC, {h: MBIT}, {h: 3000}, 2)
        self.assertIn(h, a.blocked)
        self.assertNotIn(h, a.policed)
        self.assertEqual(a.onos.meters, {})
        self.assertEqual([e[0] for e in self.events], ["QUARANTINE", "BLOCK"])

    def test_normal_verdict_resets_tvc(self):
        a = self.make({"ddos"})
        h = MAC["h21"]
        a.model = type("M", (), {"explain": lambda self, x: (0.1, [("reverse", 0.3, -1.0)])})()
        a.monitor.tvc[h] = 3
        a.flagged, a.feats = [h], {h: [3100, 3, 162, 1, 0.3, 1, 1, 1, 6]}
        a.run_ddos_model(HOSTLOC, {h: 3 * MBIT}, {h: 3100}, 0)
        self.assertEqual(a.monitor.tvc[h], 0)
        self.assertEqual(self.events[-1][0], "NORMAL")
        self.assertEqual(a.onos.flows, {})

    def test_dashboard_unblock_and_trust(self):
        a = self.make({"ddos"})
        bot = MAC["h11"]
        a.flagged, a.feats = [bot], {bot: [8000, 4.1, 64, 1, 0, 4, 2, 0.6, 6]}
        a.run_ddos_model(HOSTLOC, {bot: 4.1 * MBIT}, {bot: 8000}, 0)
        with open(os.path.join(self.tmp, "commands.jsonl"), "a") as f:
            f.write(json.dumps({"cmd": "trust", "host": "h11"}) + "\n")
        a.read_commands(1)
        self.assertNotIn(bot, a.blocked)
        self.assertIn(bot, a.mitig.trusted)
        a.run_ddos_model(HOSTLOC, {bot: 4.1 * MBIT}, {bot: 8000}, 2)
        self.assertNotIn(bot, a.blocked)                                 # trusted: never blocked again
        a.read_commands(3)                                               # nothing new: no repeat
        self.assertEqual([e[0] for e in self.events], ["BLOCK", "OVERRIDE", "UNBLOCK"])

    def test_link_failure_repath_and_restore(self):
        a = self.make({"te"})
        pair = (MAC["h1"], MAC["h25"])
        live = flows_on(pair, P("e1", "a1", "c1", "a7", "e7"), 4 * MBIT)
        for f in live:
            f["prio"] = 10
        a.run_linkfail(G, HOSTLOC, {}, 0)                                # first round: baseline graph
        a.last_live, a.last_pairs = live, {pair: 4 * MBIT}
        g2 = without(G, ("e1", "a1"))
        a.onos.down_ports = {(DEV["e1"], G[DEV["e1"]][DEV["a1"]]), (DEV["a1"], G[DEV["a1"]][DEV["e1"]])}
        a.run_linkfail(g2, HOSTLOC, {}, 2)
        self.assertEqual([e[0] for e in self.events], ["LINK_DOWN", "LINK_DOWN", "REPATH"])
        st = a.moved[pair]
        self.assertNotIn(DEV["a1"], st["path"])
        self.assertTrue(all(r["priority"] == app.PRIO_TE for r in a.onos.flows.values()))
        pinned = [dict(f, prio=app.PRIO_TE, rate=4 * MBIT) for f in flows_on(pair, st["path"], 4 * MBIT)]
        for t in (4, 30):                                                # link still dead: stays pinned
            a.run_te(g2, HOSTLOC, {}, pinned, t)
        self.assertIn(pair, a.moved)
        a.run_linkfail(G, HOSTLOC, {}, 32)
        self.assertEqual(self.events[-1][0], "LINK_UP")
        for t in (34, 46):
            a.run_te(G, HOSTLOC, {}, pinned, t)
        self.assertNotIn(pair, a.moved)
        self.assertEqual(self.events[-1][0], "RESTORE")
        self.assertEqual(a.onos.flows, {})

    def test_link_watch_repaths_between_rounds(self):
        a = self.make({"te"})
        pair = (MAC["h1"], MAC["h25"])
        a.run_linkfail(G, HOSTLOC, {}, 0)                                  # a round has run
        a.last_live = [dict(f, prio=10) for f in flows_on(pair, P("e1", "a1", "c1", "a7", "e7"), 4 * MBIT)]
        a.last_pairs, a.last_hosts, a.last_util = {pair: 4 * MBIT}, HOSTLOC, {}
        graph = [G]
        a.read_graph = lambda: graph[0]
        a.watch_links()
        self.assertEqual(self.events, [])                                 # nothing changed: nothing done
        graph[0] = without(G, ("e1", "a1"))
        a.onos.down_ports = {(DEV["e1"], G[DEV["e1"]][DEV["a1"]]), (DEV["a1"], G[DEV["a1"]][DEV["e1"]])}
        a.watch_links()                                                   # between rounds, not at the next one
        self.assertEqual([e[0] for e in self.events], ["LINK_DOWN", "LINK_DOWN", "REPATH"])
        self.assertNotIn(DEV["a1"], a.moved[pair]["path"])
        a.onos.down_ports = set()

    def test_link_down_when_only_the_far_port_is_down_yet(self):
        a = self.make({"te"})
        pair = (MAC["h1"], MAC["h25"])
        a.run_linkfail(G, HOSTLOC, {}, 0)
        a.last_live = [dict(f, prio=10) for f in flows_on(pair, P("e1", "a1", "c1", "a7", "e7"), 4 * MBIT)]
        a.last_pairs = {pair: 4 * MBIT}
        a.onos.down_ports = {(DEV["a1"], G[DEV["a1"]][DEV["e1"]])}          # e1's own port still says up
        a.run_linkfail(without(G, ("e1", "a1")), HOSTLOC, {}, 0.2)
        self.assertEqual([e[0] for e in self.events], ["LINK_DOWN", "LINK_DOWN", "REPATH"])
        a.onos.down_ports = set()

    def test_util_csv_logs_busy_links(self):
        a = self.make({"observe"})
        a.write_util(100.0, {(DEV["e1"], DEV["a1"]): 0.5, (DEV["a1"], DEV["c1"]): 0.004})
        a.util_f.flush()
        rows = list(csv.reader(open(os.path.join(self.tmp, "util.csv"))))
        self.assertEqual(rows, [["time", "link", "util"], ["100.0", "e1-a1", "0.5"]])

    def test_vanished_link_with_port_up_is_not_a_failure(self):
        a = self.make({"te"})
        pair = (MAC["h1"], MAC["h25"])
        a.run_linkfail(G, HOSTLOC, {}, 0)
        a.last_live = [dict(f, prio=10) for f in flows_on(pair, P("e1", "a1", "c1", "a7", "e7"), 4 * MBIT)]
        a.run_linkfail(without(G, ("e1", "a1")), HOSTLOC, {}, 2)          # LLDP lost on a full link
        self.assertEqual([e[0] for e in self.events], ["LINK_LOST", "LINK_LOST"])
        self.assertEqual(a.moved, {})
        a.run_linkfail(G, HOSTLOC, {}, 4)
        self.assertEqual(len(self.events), 2)                             # no LINK_UP for a link never down

    def test_absorbed_heavy_user_metered_by_fair_share_trigger(self):
        a = self.make({"police"})
        h5, h6 = MAC["h5"], MAC["h6"]
        flows = flows_on((h5, MAC["h27"]), P("e2", "a1", "c1", "a7", "e7"), 9 * MBIT) + \
            flows_on((h6, MAC["h28"]), P("e2", "a1", "c2", "a7", "e7"), 3 * MBIT)
        paths = logic.pair_paths(flows, HOSTLOC, G)
        busy, rate = {(DEV["e2"], DEV["a1"]): 0.95}, {h5: 30 * MBIT, h6: 3 * MBIT}
        a.flagged = []                                                    # threshold no longer trips
        for t in (0, 2):
            a.run_police_adaptive(HOSTLOC, rate, {}, busy, paths, t)
        self.assertEqual(a.policed, {})
        a.run_police_adaptive(HOSTLOC, rate, {}, busy, paths, 4)          # third round over its share
        self.assertEqual(set(a.policed), {h5})                            # h6 is within its share
        self.assertEqual(a.policed[h5]["rate"], 15 * MBIT)

    def test_light_user_at_its_share_not_metered(self):
        a = self.make({"police"})
        h5, h6 = MAC["h5"], MAC["h6"]
        flows = flows_on((h5, MAC["h27"]), P("e2", "a1", "c1", "a7", "e7"), 9 * MBIT) + \
            flows_on((h6, MAC["h28"]), P("e2", "a1", "c2", "a7", "e7"), 3 * MBIT)
        a.flagged = [h6]
        a.run_police_adaptive(HOSTLOC, {h5: 30 * MBIT, h6: 3.2 * MBIT}, {}, {(DEV["e2"], DEV["a1"]): 1.0},
                              logic.pair_paths(flows, HOSTLOC, G), 0)
        self.assertNotIn(h6, a.policed)
        self.assertEqual(self.events[-1][0], "NO_METER")

    def test_metered_pair_keeps_its_path_after_onos_rule_idles_out(self):
        h5 = MAC["h5"]
        flows = [dict(f, prio=10, id=str(i)) for i, f in enumerate(flows_on((h5, MAC["h27"]), P("e2", "a1", "c1", "a7", "e7"), 9 * MBIT))]
        flows[0] = dict(flows[0], prio=app.PRIO_POLICE)                   # only the metered clone left on e2
        live = app.App.live_flows(flows)
        self.assertIn((h5, MAC["h27"]), logic.pair_paths(live, HOSTLOC, G))

    def test_rule_mode_keeps_16_nov_behaviour(self):
        a = self.make({"ddos"}, detect_mode="rule")
        bot, voip = MAC["h11"], MAC["h21"]
        a.run_ddos_rule(HOSTLOC, {bot: 8000 * 106 * 8, voip: 3100 * 162 * 8}, {bot: 8000, voip: 3100}, 0)
        self.assertEqual(set(a.blocked), {bot, voip})                    # the old rule blocks VoIP too

    def test_features_csv_written(self):
        a = self.make({"record"})
        a.feats = {MAC["h1"]: [10, 0.1, 1200, 1, 0, 1, 1, 1, 0]}
        a.record(5.0, {(MAC["h1"], MAC["h25"]): 1e5})
        a.feat_f.close()
        rows = list(csv.DictReader(open(os.path.join(self.tmp, "features.csv"))))
        self.assertEqual(rows[0]["host"], "h1")
        self.assertEqual(rows[0]["main_is_top"], "1")
        self.assertEqual(set(detect.FEATURES) <= set(rows[0]), True)


if __name__ == "__main__":
    unittest.main()
