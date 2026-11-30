#!/usr/bin/env python3
"""Offline tests of the demo dashboard. No ONOS or Mininet needed.

Covers demo_cmds.py (command validation, caps), demo.py (command channel with a
fake Mininet net), dashboard.py (replay built from the recorded runs, RESULTS.md
parsing and weak spots, live/stale detection, HTTP endpoints and their checks).

    /usr/bin/python3 -m pytest -q test_dashboard.py      (or ./run.sh test)
"""
import json, os, shutil, tempfile, threading, time, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer

import config, dashboard, demo, demo_cmds, measure

CFG = config.defaults()
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # task2/
FINAL = os.path.join(HERE, "results", "runs", "final")


class TestCommands(unittest.TestCase):
    def test_flood_normalised(self):
        c = demo_cmds.validate({"action": "flood", "srcs": ["h11", "h15"], "dst": "h25"}, CFG)
        self.assertEqual(c["pairs"], [("h11", "h25"), ("h15", "h25")])
        self.assertEqual((c["rate"], c["pkt"], c["duration"]), (4.0, 64, 60))

    def test_flood_pps_sets_rate(self):
        c = demo_cmds.validate({"action": "flood", "srcs": ["h11"], "dst": "h25", "pps": 1500, "pkt": 64}, CFG)
        self.assertAlmostEqual(c["rate"], 1500 * 64 * 8 / 1e6, places=4)

    def test_rejects(self):
        bad = [
            {"action": "flood", "srcs": ["h33"], "dst": "h25"},          # no h33 at k=4
            {"action": "flood", "srcs": ["h0"], "dst": "h25"},
            {"action": "flood", "srcs": ["h25"], "dst": "h25"},          # victim floods itself
            {"action": "flood", "srcs": ["h1", "h1"], "dst": "h25"},
            {"action": "flood", "srcs": ["h1"], "dst": "h25", "rate": 50},   # over the 8 Mbit/s cap
            {"action": "flood", "srcs": ["h1"], "dst": "h25", "pps": 30000},
            {"action": "flood", "srcs": ["h1; rm -rf /"], "dst": "h25"},  # shell text never reaches a host
            {"action": "greedy", "src": "h5", "dst": "h27", "rate": 500},
            {"action": "greedy", "src": "h5", "dst": "h5"},
            {"action": "elephants", "pairs": [["h1", "h99"]]},
            {"action": "link", "a": "e1", "b": "e2", "state": "down"},  # not a fabric link
            {"action": "link", "a": "e1", "b": "a2", "state": "sideways"},
            {"action": "probe", "src": "h1", "dst": "h1"},
            {"action": "rm"}, {"action": None}, [], "flood",
            {"action": "flood", "srcs": ["h1"], "dst": "h25", "duration": 10_000},
            {"action": "flood", "srcs": ["h1"], "dst": "h25", "rate": float("nan")},
        ]
        for cmd in bad:
            with self.assertRaises(ValueError, msg=cmd):
                demo_cmds.validate(cmd, CFG)

    def test_presets_and_links(self):
        e = demo_cmds.validate({"action": "elephants", "pairs": "preset"}, CFG)
        self.assertEqual(len(e["pairs"]), 6)
        l = demo_cmds.validate({"action": "link", "a": "a2", "b": "e1", "state": "down"}, CFG)
        self.assertEqual((l["a"], l["b"]), ("a2", "e1"))
        self.assertEqual(len(demo_cmds.fabric_links(CFG)), 32)

    def test_k6_host_range(self):
        k6 = dict(CFG, k=6, hosts_per_edge=3)       # configs/k6.json: 54 hosts
        demo_cmds.validate({"action": "probe", "src": "h54", "dst": "h1"}, k6)
        with self.assertRaises(ValueError):
            demo_cmds.validate({"action": "probe", "src": "h55", "dst": "h1"}, k6)

    def test_budget(self):
        c = demo_cmds.validate({"action": "greedy", "src": "h5", "dst": "h27", "rate": 50}, CFG)
        flows = demo_cmds.flows_for(c, [6001])
        demo_cmds.check_budget([], flows)
        with self.assertRaises(ValueError):
            demo_cmds.check_budget(flows * 3, flows)          # 200 Mbit/s offered

    def test_override(self):
        self.assertEqual(demo_cmds.validate_override({"cmd": "trust", "host": "h9"}, CFG), {"cmd": "trust", "host": "h9"})
        for bad in ({"cmd": "trust", "host": "h99"}, {"cmd": "kill", "host": "h9"}, {"cmd": "trust"}):
            with self.assertRaises(ValueError):
                demo_cmds.validate_override(bad, CFG)


class FakeHost:
    def __init__(self, name, log):
        self.name, self.log = name, log

    def cmd(self, s):
        self.log.append((self.name, s))
        return "[1] 4242\n4242\n"

    def IP(self):
        return "10.0.0.%d" % int(self.name[1:])


class FakeNet:
    def __init__(self):
        self.log, self.links = [], []

    def get(self, name):
        return FakeHost(name, self.log)

    def configLinkStatus(self, a, b, state):
        self.links.append((a, b, state))


class TestDriver(unittest.TestCase):
    """demo.py command channel, with a fake net instead of Mininet."""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.d = demo.Driver(CFG, self.tmp, {"te", "police", "ddos"})
        self.d.net = FakeNet()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def send(self, *cmds, raw=None):
        with open(self.d.cmd_path, "a") as f:
            for c in cmds:
                f.write(json.dumps(c) + "\n")
            if raw:
                f.write(raw)
        self.d.read_commands()

    def test_flood_starts_server_then_client(self):
        self.send({"id": "c1", "action": "flood", "srcs": ["h11", "h15"], "dst": "h25", "rate": 4, "pkt": 64})
        self.assertTrue(self.d.results[-1]["ok"], self.d.results)
        servers = [s for h, s in self.d.net.log if h == "h25"]
        self.assertEqual(len(servers), 2)
        self.assertIn("iperf -s -u -p 6001", servers[0])
        self.assertEqual([f["status"] for f in self.d.flows], ["pending", "pending"])
        self.d.start_due(time.time() + 1)
        clients = [s for h, s in self.d.net.log if h in ("h11", "h15")]
        self.assertEqual(len(clients), 2)
        self.assertIn("-l 64", clients[0])
        self.assertIn("10.0.0.25", clients[0])

    def test_refusals_are_reported_not_raised(self):
        self.send({"id": "bad", "action": "flood", "srcs": ["h99"], "dst": "h25"}, raw="{not json\n")
        self.assertEqual([r["ok"] for r in self.d.results], [False, False])
        self.assertEqual(self.d.net.log, [])

    def test_half_line_waits(self):
        self.send(raw='{"id": "c2", "action": "link", "a": "e1", ')
        self.assertEqual(self.d.results, [])
        self.send(raw='"b": "a2", "state": "down"}\n')
        self.assertEqual(self.d.net.links, [("e1", "a2", "down")])
        self.assertEqual(self.d.down, {("a2", "e1")})

    def test_reset_brings_links_up_and_stops(self):
        self.send({"id": "a", "action": "link", "a": "e1", "b": "a2", "state": "down"},
                  {"id": "b", "action": "greedy", "src": "h5", "dst": "h27"},
                  {"id": "c", "action": "reset"})
        self.assertEqual(self.d.net.links[-1], ("a2", "e1", "up"))
        self.assertEqual(self.d.active(), [])

    def test_status_file(self):
        self.send({"id": "p", "action": "probe", "src": "h19", "dst": "h25"})
        self.d.write_status()
        with open(os.path.join(self.tmp, "demo.json")) as f:
            st = json.load(f)
        self.assertEqual(st["probes"][0]["src"], "h19")
        self.assertNotIn("pid", st["probes"][0])
        self.assertEqual(st["cfg"]["n_hosts"], 32)

    @unittest.skipUnless(os.path.isdir(FINAL), "recorded runs not present")
    def test_goodput_from_iperf_log(self):
        self.send({"id": "g", "action": "legit", "pairs": [["h17", "h25"]]})
        f = self.d.flows[0]
        src = os.path.join(FINAL, "rep1", "ddos_after", "iperf_0_h17-h25.log")
        shutil.copy(src, f["log"])
        self.d.read_goodput(f)
        with open(src) as fh:
            ticks = measure.parse_iperf(fh.read())
        self.assertEqual(f["mbps"], round(ticks[-1][2], 3))
        self.assertEqual(len(f["series"]), min(len(ticks), demo.SERIES))


@unittest.skipUnless(os.path.isdir(FINAL), "recorded runs not present")
class TestReplay(unittest.TestCase):
    def test_runs_listed(self):
        runs = {r["set"]: r for r in dashboard.list_runs()}
        self.assertIn("ddos", runs["final"]["scenarios"])
        self.assertEqual(runs["final"]["reps"], [1, 2, 3])
        if "k6" in runs:
            self.assertEqual(runs["k6"]["k"], 6)

    def test_replay_numbers_are_the_recorded_ones(self):
        r = dashboard.replay("final", 1, "ddos")
        after = r["phases"]["after"]
        rows, metrics, timeline = measure.phase_metrics(os.path.join(FINAL, "rep1", "ddos_after"))
        self.assertEqual(after["metrics"], metrics)
        self.assertEqual(sum(len(s["pts"]) for s in after["series"].values()), len(timeline))
        blocks = [e for e in after["events"] if e["event"] == "BLOCK"]
        self.assertEqual({e["subject"] for e in blocks}, {"h19", "h20"})
        self.assertTrue(after["recorded"]["features"])
        self.assertFalse(r["phases"]["before"]["events"])          # app off: no app, no events
        self.assertEqual(len(r["topology"]["hosts"]), 32)

    def test_replay_refuses_paths(self):
        for args in (("../..", 1, "ddos"), ("final", 1, "../../etc"), ("final", 99, "ddos"), ("final", "x", "ddos")):
            with self.assertRaises(ValueError):
                dashboard.replay(*args)

    def test_reroute_paths_parse(self):
        r = dashboard.replay("final", 1, "te")
        rr = [e for e in r["phases"]["after"]["events"] if e["event"] == "REROUTE"]
        self.assertTrue(rr and "->" in rr[0]["detail"])


class TestResults(unittest.TestCase):
    def setUp(self):
        self.R = dashboard.parse_results()

    def test_tc8_outage_is_a_weak_spot(self):
        w = [x for x in self.R["weak"] if "linkfail" in x["where"] and x["metric"].startswith("Outage")]
        self.assertEqual(sorted(x["where"].split()[0] for x in w), ["TC8", "TC8T"])   # UDP and TCP both flagged
        w = [x for x in w if x["where"].startswith("TC8 ")]
        self.assertIn("worse with the app", w[0]["kind"])
        self.assertEqual((w[0]["a"], w[0]["b"]), ("0.33 ± 0.58", "1.67 ± 1.53"))

    def test_sections(self):
        tcs = {s["tc"] for s in self.R["sections"] if s["tc"]}
        self.assertTrue({"TC1", "TC4", "TC8", "TC10", "TC12"} <= tcs)
        tc4 = next(s for s in self.R["sections"] if s["scenario"] == "ddos")
        row = next(r for r in tc4["tables"][0]["rows"] if r[0].startswith("False positives"))
        self.assertEqual(row[2]["mean"], 0.0)

    def test_cells_and_verdicts(self):
        self.assertEqual(dashboard.cell("17.90 ± 0.65"), {"raw": "17.90 ± 0.65", "mean": 17.9, "std": 0.65})
        self.assertEqual(dashboard.cell("-"), {"raw": "-"})
        self.assertEqual(dashboard.cell("2.69 %")["mean"], 2.69)
        self.assertEqual(dashboard.cell("1.00 / 0.01 / 0.02")["triple"], [1.0, 0.01, 0.02])
        a, b = dashboard.cell("0.33"), dashboard.cell("1.67")
        self.assertEqual(dashboard.verdict("Outage (s)", a, b), "worse")
        self.assertEqual(dashboard.verdict("Goodput (Mbit/s)", a, b), "better")
        self.assertEqual(dashboard.verdict("Hosts metered", a, b), None)
        self.assertEqual(dashboard.verdict("Heavy user (Mbit/s)", dashboard.cell("6.29"), dashboard.cell("6.29")), "same")

    def test_missed_families(self):
        missed = {w["metric"] for w in self.R["weak"] if w["kind"] == "attack family missed"}
        self.assertIn("NetBIOS recall", missed)


class TestLiveAndHttp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        config.save(CFG, os.path.join(self.tmp, "config.json"))
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), dashboard.handler(self.tmp, dashboard.REPLAY_SETS))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        shutil.rmtree(self.tmp)

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=5) as r:
            return r.status, r.read()

    def post(self, path, obj):
        req = urllib.request.Request(self.base + path, data=json.dumps(obj).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "X-DCN": "1"})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def write_state(self, age=0.0):
        p = os.path.join(self.tmp, "state.json")
        with open(p, "w") as f:
            json.dump({"time": time.time(), "hosts": {}, "links": {}, "events": []}, f)
        os.utime(p, (time.time() - age, time.time() - age))

    def write_demo(self, phase="ready"):
        with open(os.path.join(self.tmp, "demo.json"), "w") as f:
            json.dump({"phase": phase, "detail": "", "flows": [], "results": []}, f)

    def test_stale_state_is_not_live(self):
        self.write_state(age=3600)
        self.assertEqual(dashboard.live_payload(self.tmp)["mode"], "stale")
        self.write_state(age=0)
        self.assertEqual(dashboard.live_payload(self.tmp)["mode"], "live")

    def test_pages(self):
        self.assertEqual(self.get("/")[0], 200)
        self.assertEqual(self.get("/dashboard/app.js")[0], 200)
        self.assertEqual(self.get("/api/runs")[0], 200)
        self.assertEqual(self.get("/api/results")[0], 200)
        self.assertEqual(self.get("/api/topology")[0], 200)
        self.assertEqual(json.loads(self.get("/api/live")[1])["mode"], "none")
        for bad in ("/dashboard/../dashboard.py", "/dashboard/%2e%2e/demo.py", "/dashboard/fonts/LICENSE.txt"):
            with self.assertRaises(urllib.error.HTTPError):
                self.get(bad)

    def test_post_needs_dashboard_header(self):
        req = urllib.request.Request(self.base + "/api/steps/run", data=b'{"id": "check"}', method="POST",
                                     headers={"Content-Type": "text/plain"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(e.exception.code, 403)
        self.assertEqual(json.loads(self.get("/api/testcases")[1])[3]["tc"], "TC4")

    def test_demo_command_channel(self):
        code, body = self.post("/api/demo", {"action": "flood", "srcs": ["h11"], "dst": "h25"})
        self.assertEqual(code, 409)                                    # no driver
        self.write_demo("discovery")
        self.assertEqual(self.post("/api/demo", {"action": "reset"})[0], 409)
        self.write_demo("ready")
        code, body = self.post("/api/demo", {"action": "flood", "srcs": ["h11"], "dst": "h99"})
        self.assertEqual(code, 400)
        code, body = self.post("/api/demo", {"action": "flood", "srcs": ["h11"], "dst": "h25", "rate": 4})
        self.assertEqual(code, 200, body)
        with open(os.path.join(self.tmp, "demo_cmds.jsonl")) as f:
            lines = [json.loads(l) for l in f]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["pairs"], [["h11", "h25"]])
        self.assertEqual(lines[0]["id"], body["id"])

    def test_override_needs_fresh_state(self):
        self.assertEqual(self.post("/api/override", {"cmd": "trust", "host": "h9"})[0], 409)
        self.write_state(age=0)
        self.assertEqual(self.post("/api/override", {"cmd": "trust", "host": "h99"})[0], 400)
        self.assertEqual(self.post("/cmd", {"cmd": "unblock", "host": "h9"})[0], 200)
        with open(os.path.join(self.tmp, "commands.jsonl")) as f:
            self.assertEqual(json.loads(f.read()), {"cmd": "unblock", "host": "h9"})


if __name__ == "__main__":
    unittest.main()


class NewDashboardParts(unittest.TestCase):
    """Setup steps, test-case catalogue, new demo commands, POST guard."""

    def test_new_commands(self):
        c = config.defaults()
        self.assertEqual(demo_cmds.validate({"action": "transfer", "src": "h1", "dst": "h25", "size_mb": 20}, c)["size_mb"], 20)
        self.assertEqual(demo_cmds.validate({"action": "scenario", "key": "ddos"}, c), {"action": "scenario", "key": "ddos"})
        self.assertEqual(demo_cmds.validate({"action": "app", "state": "off"}, c)["state"], "off")
        for bad in ({"action": "transfer", "src": "h1", "dst": "h1"}, {"action": "transfer", "src": "h1", "dst": "h2", "size_mb": 9999},
                    {"action": "scenario", "key": "rm -rf"}, {"action": "app", "state": "maybe"}):
            with self.assertRaises(ValueError):
                demo_cmds.validate(bad, c)
        with self.assertRaises(ValueError):                 # k=2 has only h1..h8
            demo_cmds.validate({"action": "scenario", "key": "ddos"}, dict(c, k=2))

    def test_catalogue(self):
        import testcases
        cases = {t["tc"]: t for t in testcases.catalogue()}
        self.assertEqual(len(cases), 14)
        self.assertIn("h25$ iperf -s -u -p 5001", cases["TC4"]["commands"][0])
        self.assertTrue(any("hping3 --udp" in l for l in cases["TC13"]["commands"]))
        self.assertTrue(cases["TC8"]["commands"][-1].startswith("# at 20 s"))
        self.assertFalse(cases["TC10"]["live"])
        self.assertIn("h25", cases["TC4"]["focus"])

    def test_steps_refuse_without_onos(self):
        import steps
        net = steps.BY_ID["live"]
        self.assertIn("ONOS", steps.refuse(net, {"onos": False, "network": False, "studio": False}))
        self.assertIn("Studio", steps.refuse(net, {"onos": True, "network": False, "studio": True}))
        self.assertIn("network", steps.refuse(steps.BY_ID["studio"], {"onos": True, "network": True, "studio": False}))
        self.assertIsNone(steps.refuse(net, {"onos": True, "network": False, "studio": False}))
        with self.assertRaises(ValueError):
            steps.Jobs().start("no-such-step")


class Idempotent(unittest.TestCase):
    """The dashboard writes validate()'s output; demo.py validates it again. Same result both times."""

    def test_validate_twice(self):
        c = config.defaults()
        for cmd in ({"action": "flood", "srcs": ["h11", "h15"], "dst": "h25"}, {"action": "greedy", "src": "h5", "dst": "h28"},
                    {"action": "voip", "src": "h23", "dst": "h25"}, {"action": "elephants"}, {"action": "legit"},
                    {"action": "transfer", "src": "h1", "dst": "h25", "size_mb": 3}, {"action": "scenario", "key": "te"},
                    {"action": "app", "state": "on"}, {"action": "link", "a": "e1", "b": "a2", "state": "down"},
                    {"action": "probe", "src": "h1", "dst": "h2"}, {"action": "flood", "srcs": ["h11"], "dst": "h25", "pps": 1500, "pkt": 64}):
            once = demo_cmds.validate(cmd, c)
            twice = demo_cmds.validate(json.loads(json.dumps(once)), c)
            self.assertEqual(json.loads(json.dumps(once)), json.loads(json.dumps(twice)), cmd)
