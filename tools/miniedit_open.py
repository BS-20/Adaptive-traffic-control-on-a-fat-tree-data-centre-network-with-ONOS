#!/usr/bin/env python3
"""Open the fat-tree in MiniEdit, Mininet's own GUI, already drawn.

    ./run.sh miniedit_open --k 4        writes results/fattree_k4.mn and opens it

The .mn file comes from network/fattree.py, so it is the same topology the experiments run.
MiniEdit only draws here: running the network from it needs root and is not part of the demo.
"""
import argparse, json, os, sys

import config, fattree

HERE = os.path.dirname(os.path.abspath(__file__))


def mn_file(cfg):
    switches, hosts, links = fattree.plan(cfg)
    rows = {"c": 70, "a": 210, "e": 330}
    by_kind = {k: [s for s, _ in switches if s[0] == k] for k in rows}
    width = max(1100, 36 * len(hosts) + 80)
    pos = {}
    for kind, names in by_kind.items():
        for i, n in enumerate(names):
            pos[n] = ((i + 0.5) * width / len(names), rows[kind])
    for i, (h, *_) in enumerate(hosts):
        pos[h] = ((i + 0.5) * width / len(hosts), 470 + 40 * (i % 2))
    return {
        "version": "2",
        "application": {"ipBase": "10.0.0.0/8", "startCLI": "0", "terminalType": "xterm", "switchType": "ovs",
                        "dpctl": "", "openFlowVersions": {"ovsOf10": "0", "ovsOf11": "0", "ovsOf12": "0", "ovsOf13": "1"}},
        "controllers": [{"x": str(width / 2), "y": "15", "opts": {
            "hostname": "onos", "controllerType": "remote", "controllerProtocol": "tcp",
            "remoteIP": "127.0.0.1", "remotePort": 6653}}],
        "switches": [{"number": str(i + 1), "x": str(pos[s][0]), "y": str(pos[s][1]),
                      "opts": {"hostname": s, "nodeNum": i + 1, "switchType": "default", "dpid": dpid,
                               "controllers": ["onos"]}} for i, (s, dpid) in enumerate(switches)],
        "hosts": [{"number": h[1:], "x": str(pos[h][0]), "y": str(pos[h][1]),
                   "opts": {"hostname": h, "nodeNum": int(h[1:]), "sched": "host", "ip": f"10.0.0.{int(h[1:])}/8"}}
                  for h, *_ in hosts],
        "links": [{"src": a, "dest": b, "opts": {"bw": cfg["fabric_bw"] if kind == "fabric" else cfg["host_bw"]}}
                  for a, b, kind in links],
    }


def main():
    cfg, _ = config.resolve(sys.argv[1:], ap=config.parser(__doc__))
    out = os.path.join("results", f"fattree_k{cfg['k']}.mn")
    with open(out, "w") as f:
        json.dump(mn_file(cfg), f, indent=1)
    print("wrote", out, flush=True)
    sys.path.insert(0, HERE)
    import miniedit                                   # Mininet's MiniEdit, unchanged (tools/miniedit.py)
    from mininet.log import setLogLevel
    setLogLevel("info")
    path = os.path.abspath(out)
    miniedit.tkFileDialog.askopenfile = lambda **kw: open(path, "rb")   # File > Open, answered for you
    app = miniedit.MiniEdit()
    app.after(400, app.loadTopology)
    print("MiniEdit is open. Close its window to finish this step.", flush=True)
    app.mainloop()


if __name__ == "__main__":
    main()
