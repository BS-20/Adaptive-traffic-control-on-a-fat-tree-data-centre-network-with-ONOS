#!/usr/bin/env python3
"""Bring-up check for the fat-tree. Run inside Mininet (run.sh bringup).

1. Pushes the netcfg so the ONOS GUI shows names and a tree layout.
2. Starts the fat-tree (20 switches, 32 hosts by default) and waits for ONOS discovery.
3. Runs pingall and compares ONOS device, link and host counts to the plan.
4. Probes OpenFlow meter support on e1 (needed by the policing feature).
Writes results/runs/bringup_<date>/bringup.txt (never over the 16 Nov file).
Add --cli to stay in the Mininet CLI afterwards. Every topology flag of config.py works.
"""
import json, os, subprocess, sys, time
from mininet.log import setLogLevel
from mininet.cli import CLI
import config, fattree, logic
from onos_client import Onos

METER_PROBE_KBPS, PROBE_OFFER = 2000, "8M"   # meter probe: offer 8 Mbit/s through 2 Mbit/s


def log(f, *a):
    line = " ".join(str(x) for x in a)
    print(line, flush=True)
    f.write(line + "\n")


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--cli", action="store_true")
    cfg, ns = config.resolve(ap=ap)
    out_dir = os.path.join("results", "runs", "bringup_" + time.strftime("%Y-%m-%d_%H%M%S"))
    os.makedirs(out_dir, exist_ok=True)
    config.save(cfg, os.path.join(out_dir, "config.json"))
    OUT = os.path.join(out_dir, "bringup.txt")
    onos = Onos(cfg["onos_url"])
    onos.post("/network/configuration", fattree.netcfg(cfg))
    switches, hosts, links = fattree.plan(cfg)
    fabric = [l for l in links if l[2] == "fabric"]
    setLogLevel("warning")
    net = fattree.start_net(cfg)
    t0 = time.time()
    net.start()
    with open(OUT, "w") as f:
        log(f, f"started {len(switches)} switches, {len(hosts)} hosts in {time.time() - t0:.1f} s")
        log(f, fattree.summary(cfg))
        want_links = 2 * len(fabric)
        for _ in range(60):
            d = sum(x["available"] for x in onos.get("/devices")["devices"])
            l = len(onos.get("/links")["links"])
            if d == len(switches) and l == want_links:
                break
            time.sleep(1)
        log(f, f"ONOS devices available: {d} of {len(switches)}")
        log(f, f"ONOS directed links:    {l} of {want_links}")
        loss = net.pingAll(timeout="1")
        log(f, f"pingall loss: {loss} %")
        log(f, f"ONOS hosts:             {len(onos.get('/hosts')['hosts'])} of {len(hosts)}")

        e1 = "of:" + fattree.dpid("e", 1)
        feat = subprocess.run(["ovs-ofctl", "-O", "OpenFlow13", "meter-features", "e1"],
                              capture_output=True, text=True).stdout.strip()
        log(f, "ovs meter-features e1:", feat.replace("\n", " | "))
        try:
            m = onos.add_meter(e1, kbps=METER_PROBE_KBPS)
            time.sleep(3)
            state = onos.get(f"/meters/{e1}/{m}")
            log(f, f"ONOS meter {m} on e1 state: {state.get('state')}")
            dump = subprocess.run(["ovs-ofctl", "-O", "OpenFlow13", "dump-meters", "e1"],
                                  capture_output=True, text=True).stdout.strip()
            log(f, "ovs dump-meters e1:", dump.replace("\n", " | "))
            # A metered rule h1 -> h2 (both on e1, host ports 3 and 4 after the 2 uplinks).
            h1, h2 = fattree.host_mac(1), fattree.host_mac(2)
            port = next(h["locations"][0]["port"] for h in onos.get("/hosts")["hosts"] if h["mac"].lower() == h2)
            ids = onos.add_flows([logic.flow_rule(e1, 45000, [("ETH_SRC", h1), ("ETH_DST", h2)], port, meter=m)])
            time.sleep(3)
            fl = onos.get(f"/flows/{e1}/{ids[0]['flowId']}")["flows"][0]
            log(f, "metered rule state:", fl["state"], json.dumps(fl["treatment"]))
            net.get("h2").cmd("iperf -s -u -p 5001 > /tmp/srv.txt 2>&1 &")
            time.sleep(1)
            net.get("h1").cmd(f"iperf -c 10.0.0.2 -u -p 5001 -b {PROBE_OFFER} -t 8 > /dev/null 2>&1")
            time.sleep(1)
            net.get("h2").cmd("pkill -f 'iperf -s'")
            srv = [l for l in open("/tmp/srv.txt").read().splitlines() if "/sec" in l]
            log(f, f"{PROBE_OFFER}bit/s offered through a {METER_PROBE_KBPS / 1000:g} Mbit/s meter, server saw:", srv[-1].strip() if srv else "nothing")
            onos.delete_flow(e1, ids[0]["flowId"])
            onos.delete(f"/meters/{e1}/{m}")
        except Exception as ex:
            log(f, "meter probe failed:", repr(ex))
        delta = onos.get("/statistics/delta/ports")["statistics"][0]
        log(f, "delta port stats sample:", json.dumps(delta["ports"][0]))
        onos.set_component("org.onosproject.provider.of.device.impl.OpenFlowDeviceProvider",
                           {"portStatsPollFrequency": cfg["poll"]})
        onos.set_component("org.onosproject.provider.of.flow.impl.OpenFlowRuleProvider",
                           {"flowPollFrequency": cfg["poll"]})
        cfg = onos.get("/configuration/org.onosproject.provider.of.flow.impl.OpenFlowRuleProvider")
        log(f, "flow poll config:", json.dumps(cfg)[:200])
    if ns.cli:
        CLI(net)
    net.stop()


if __name__ == "__main__":
    main()
