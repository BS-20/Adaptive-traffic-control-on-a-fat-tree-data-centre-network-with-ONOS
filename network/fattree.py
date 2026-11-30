#!/usr/bin/env python3
"""k-ary fat-tree for DCN Task 2: OpenFlow 1.3 switches, external ONOS.

Layout (Al-Fares et al., SIGCOMM 2008, with hosts_per_edge hosts on each edge):
    (k/2)^2 core switches          c1..
    k pods, each with k/2 aggregation (a) and k/2 edge (e) switches
    hosts_per_edge hosts per edge switch

Defaults (config.py): k=4, 4 hosts per edge, so 20 switches and 32 hosts.
Host links 100 Mbit/s, fabric links 10 Mbit/s. See oversubscription() for
what that does to capacity: 20:1 at the edge, not 2:1.

Roles used by the experiments:
    pods 1..k-1  clients   (h1..h24 by default)
    pod k        servers   (h25..h32 by default)

Every pair of pods has (k/2)^2 equal-cost paths, one through each core switch.
ONOS reactive forwarding picks one of them per flow and never moves it,
which is the problem the controller app fixes.

    ./run.sh bringup --cli         # start it in Mininet with the CLI (the supported way)
    ./run.sh fattree --netcfg    # print ONOS netcfg JSON for the GUI layout
    ./run.sh fattree --summary   # counts and oversubscription, no Mininet needed
    sudo mn --custom network/fattree.py --topo fattree --link tc --switch ovsk,protocols=OpenFlow13 \
            --controller remote,ip=127.0.0.1,port=6653
All topology flags of config.py work here too (--k 6 --fabric-bw 20 ...).
"""
import json
import os
import sys

try:
    import config
except ImportError:          # `mn --custom network/fattree.py` runs without run.sh's PYTHONPATH
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(globals().get("__file__", "network/fattree.py")))), "controller"))
    import config


def dims(cfg=None):
    cfg = cfg or config.defaults()
    k, hpe = cfg["k"], cfg["hosts_per_edge"]
    d = {"k": k, "pods": k, "cores": (k // 2) ** 2, "agg_per_pod": k // 2, "edge_per_pod": k // 2,
         "hosts_per_edge": hpe}
    d["n_hosts"] = d["pods"] * d["edge_per_pod"] * hpe
    d["n_switches"] = d["cores"] + d["pods"] * (d["agg_per_pod"] + d["edge_per_pod"])
    return d


# DPID scheme, read as hex in ONOS: 0x1000+i core, 0x2000+i agg, 0x3000+i edge.
def dpid(kind, i):
    return "%016x" % ({"c": 0x1000, "a": 0x2000, "e": 0x3000}[kind] + i)


def host_mac(n):
    return "00:00:00:00:00:%02x" % n


def host_ip(n):
    return "10.0.0.%d" % n


def plan(cfg=None):
    """Pure description of the topology: (switches, hosts, links). No Mininet import.

    switches: [(name, dpid)]
    hosts:    [(name, ip, mac, edge switch)]
    links:    [(a, b, kind)] with kind 'host' or 'fabric'
    """
    d = dims(cfg)
    k, half = d["k"], d["k"] // 2
    switches, hosts, links = [], [], []
    for c in range(1, d["cores"] + 1):
        switches.append((f"c{c}", dpid("c", c)))
    n = 0
    for p in range(1, d["pods"] + 1):
        aggs = [f"a{(p - 1) * half + j}" for j in range(1, half + 1)]
        edges = [f"e{(p - 1) * half + j}" for j in range(1, half + 1)]
        for a in aggs:
            switches.append((a, dpid("a", int(a[1:]))))
        for e in edges:
            switches.append((e, dpid("e", int(e[1:]))))
        for j, a in enumerate(aggs):           # agg j reaches cores j*k/2+1 .. (j+1)*k/2
            for c in range(j * half + 1, (j + 1) * half + 1):
                links.append((a, f"c{c}", "fabric"))
        for e in edges:
            for a in aggs:
                links.append((e, a, "fabric"))
            for _ in range(d["hosts_per_edge"]):
                n += 1
                hosts.append((f"h{n}", host_ip(n), host_mac(n), e))
                links.append((f"h{n}", e, "host"))
    return switches, hosts, links


def role(host_name, cfg=None):
    d = dims(cfg)
    first_server = d["n_hosts"] - d["edge_per_pod"] * d["hosts_per_edge"] + 1
    return "server" if int(host_name[1:]) >= first_server else "client"


def hosts_by_role(cfg=None):
    names = [h[0] for h in plan(cfg)[1]]
    return ([h for h in names if role(h, cfg) == "client"],
            [h for h in names if role(h, cfg) == "server"])


def link_params(kind, cfg=None):
    """TCLink keyword arguments for a 'host' or 'fabric' link. Unset options are left out:
    --queue-pkts null builds exactly the links of the 16 to 28 Nov runs (Mininet's 1000-packet queue)."""
    cfg = cfg or config.defaults()
    p = "host" if kind == "host" else "fabric"
    out = {"bw": cfg[p + "_bw"], "delay": cfg[p + "_delay"]}
    if cfg[p + "_loss"]:
        out["loss"] = cfg[p + "_loss"]
    if cfg["queue_pkts"]:
        out["max_queue_size"] = int(cfg["queue_pkts"])
    return out


def oversubscription(cfg=None):
    """Capacity ratio, downlink to uplink, at each layer (Al-Fares definition).

    edge: hosts_per_edge x host_bw  over  k/2 uplinks x fabric_bw
    agg:  k/2 edge links x fabric_bw over k/2 core links x fabric_bw
    pod:  all hosts in a pod x host_bw over all pod-to-core links x fabric_bw
    ports: the same edge ratio counted in ports only, ignoring link speed
    """
    cfg = cfg or config.defaults()
    d = dims(cfg)
    half = d["k"] // 2
    edge = d["hosts_per_edge"] * cfg["host_bw"] / (half * cfg["fabric_bw"])
    agg = (half * cfg["fabric_bw"]) / (half * cfg["fabric_bw"])
    pod_hosts = d["edge_per_pod"] * d["hosts_per_edge"]
    pod = pod_hosts * cfg["host_bw"] / (d["agg_per_pod"] * half * cfg["fabric_bw"])
    return {"edge": edge, "agg": agg, "pod": pod, "ports": d["hosts_per_edge"] / half}


def netcfg(cfg=None):
    """ONOS network config: names and grid positions, so the GUI draws a clean tree."""
    d = dims(cfg)
    switches, hosts, _ = plan(cfg)
    devices, hcfg = {}, {}
    width = 1600
    rows = {"c": 100, "a": 300, "e": 480}
    counts = {"c": d["cores"], "a": d["pods"] * d["agg_per_pod"], "e": d["pods"] * d["edge_per_pod"]}
    for name, dp in switches:
        kind, i = name[0], int(name[1:])
        x = width * (i - 0.5) / counts[kind]
        devices[f"of:{dp}"] = {"basic": {"name": name, "locType": "grid",
                                         "gridX": round(x), "gridY": rows[kind]}}
    for name, ip, mac, edge in hosts:
        n = int(name[1:])
        x = width * (n - 0.5) / d["n_hosts"]
        hcfg[f"{mac}/None"] = {"basic": {"name": name, "locType": "grid",
                                         "gridX": round(x), "gridY": 640 + 40 * (n % 2)}}
    return {"devices": devices, "hosts": hcfg}


try:
    from mininet.topo import Topo
except ImportError:          # lets plan() and --netcfg run on a machine without Mininet
    Topo = object


class FatTree(Topo):
    def build(self, cfg=None):
        switches, hosts, links = plan(cfg)
        for name, d in switches:
            self.addSwitch(name, dpid=d, protocols="OpenFlow13")
        for name, ip, mac, _ in hosts:
            self.addHost(name, ip=ip + "/24", mac=mac)
        for a, b, kind in links:
            self.addLink(a, b, **link_params(kind, cfg))


topos = {"fattree": FatTree}


def start_net(cfg):
    """Mininet net for cfg with the external controller. Caller calls net.start()."""
    from functools import partial
    from mininet.net import Mininet
    from mininet.node import RemoteController, OVSSwitch
    from mininet.link import TCLink
    net = Mininet(topo=FatTree(cfg=cfg), switch=partial(OVSSwitch, datapath="kernel"),
                  link=TCLink, controller=None, autoSetMacs=False)
    net.addController("c0", controller=RemoteController, ip=cfg["controller_ip"], port=cfg["controller_port"])
    return net


def run(cfg):
    from mininet.cli import CLI
    from mininet.log import setLogLevel
    setLogLevel("info")
    net = start_net(cfg)
    net.start()
    CLI(net)
    net.stop()


def summary(cfg):
    d = dims(cfg)
    o = oversubscription(cfg)
    return (f"k={d['k']}: {d['n_switches']} switches ({d['cores']} core), {d['n_hosts']} hosts, "
            f"{len([l for l in plan(cfg)[2] if l[2] == 'fabric'])} fabric links\n"
            f"oversubscription edge {o['edge']:g}:1, agg {o['agg']:g}:1, pod {o['pod']:g}:1 "
            f"(ports only {o['ports']:g}:1)")


if __name__ == "__main__":
    ap = config.parser("fat-tree topology")
    ap.add_argument("--netcfg", action="store_true")
    ap.add_argument("--summary", action="store_true")
    c, ns = config.resolve(ap=ap)
    if ns.netcfg:
        print(json.dumps(netcfg(c), indent=2))
    elif ns.summary:
        print(summary(c))
    else:
        run(c)
