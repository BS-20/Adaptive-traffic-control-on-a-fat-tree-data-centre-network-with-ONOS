"""TC13: Alamri's hping3 test scaled down 50x. Offline, no Mininet."""
import os, random, subprocess, sys, tempfile, time, unittest
import config, fattree, measure, traffic

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # task2/


def plan(*flags):
    cfg, _ = config.resolve(["--scenario", "hping", *flags])
    cl, sv = fattree.hosts_by_role(cfg)
    return cfg, *traffic.plan(cfg, "hping", cl, sv, random.Random(1))


class Hping(unittest.TestCase):
    def test_layout_matches_alamri(self):
        cfg, flows, ping = plan()
        legit = [(f["src"], f["dst"]) for f in flows if f["role"] == "legit"]
        flood = [f for f in flows if f["role"] == "flood"]
        self.assertEqual(legit, [("h1", "h9"), ("h2", "h9")])
        self.assertEqual([(f["src"], f["dst"]) for f in flood], [("h4", "h9")])
        self.assertEqual(flood[0]["offset"], 5.0)
        self.assertEqual(flood[0]["rate"], 500 / 50)
        self.assertEqual(ping, ("h3", "h9"))

    def test_not_in_all_and_uses_ddos(self):
        cfg, _ = config.resolve([])
        self.assertNotIn("hping", config.scenarios(cfg))
        self.assertEqual(config.features("hping"), "ddos")

    def test_hping_command_rate(self):
        cfg, flows, _ = plan()                               # default: UDP, 64 B payload like the iperf floods
        f = [f for f in flows if f["role"] == "flood"][0]
        cmd = traffic.client_cmd(f, "10.0.0.9", cfg["duration"])
        self.assertIn("hping3 --udp -d 64 -p 9999 -i u85 -q 10.0.0.9", cmd)   # 106 B x 8 / 10 Mbit/s = 85 us
        self.assertIn("sleep 5;", cmd)
        self.assertIn("timeout 35", cmd)
        self.assertTrue(traffic.server_cmd(f, "x.log").startswith("python3 network/syncount.py udp x.log"))
        cfg, flows, _ = plan("--hping-mode", "syn")
        f = [f for f in flows if f["role"] == "flood"][0]
        self.assertIn("hping3 -S -p 9999 -i u43 -q", traffic.client_cmd(f, "10.0.0.9", cfg["duration"]))
        self.assertEqual(traffic.hping_interval_us(1.0, "syn"), 432)
        with self.assertRaises(SystemExit):
            plan("--hping-mode", "icmp")

    def test_syncount_log_parses_like_iperf(self):
        line = "[  3]  2.0- 3.0 sec  1220.6 KBytes  10.000 Mbits/sec   0.000 ms    0/ 23148 (0%)\n"
        self.assertEqual(measure.parse_iperf(line), [(2.0, 3.0, 10.0, 0, 23148)])

    def test_syncount_stops_when_nothing_arrives(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "s.log")
            t = time.time()
            subprocess.run([sys.executable, os.path.join(HERE, "network", "syncount.py"), "udp", log, "0.3"], check=True)
            self.assertLess(time.time() - t, 3)
            self.assertTrue(open(log).read().startswith("syncount:"))


if __name__ == "__main__":
    unittest.main()
