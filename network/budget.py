"""Offered load per edge switch, into and out of the fabric, for each test case.
'after' assumes the app works: floods blocked, policed hosts capped at police_limit.
Counts payload bits only. Pure Python, no Mininet:
    ./run.sh budget                       defaults
    ./run.sh budget --te-rate 2.5         any config.py flag works"""
import random, sys, config, fattree, traffic

def edge_of(cfg):
    return {n: e for n, _, _, e in fattree.plan(cfg)[1]}

def budget(cfg, key):
    edge, cap = edge_of(cfg), 2 * cfg["fabric_bw"]          # 2 uplinks per edge (k=4)
    clients, servers = fattree.hosts_by_role(cfg)
    flows, _ = traffic.plan(cfg, key, clients, servers, random.Random(cfg["seed"]))
    rows = {}
    for phase in ("before", "after"):
        load = {}
        for f in flows:
            s, d = edge[f["src"]], edge[f["dst"]]
            if s == d:
                continue                                    # stays inside one edge switch
            r = f["rate"]
            if phase == "after" and f["role"] == "flood" and "ddos" in config.parts(key):
                r = 0.0
            if phase == "after" and "police" in config.parts(key) and f["src"] in clients:
                r = min(r, cfg["police_limit"])
            load[("up", s)] = load.get(("up", s), 0) + r
            load[("down", d)] = load.get(("down", d), 0) + r
        rows[phase] = {k: v / cap for k, v in load.items()}
    return rows

if __name__ == "__main__":
    cfg, _ = config.resolve(sys.argv[1:])
    for key in config.MATRIX:
        b = budget(cfg, key)
        hot = sorted(b["before"], key=lambda k: -b["before"][k])[:3]
        worst = max(b["after"].values())
        flag = "fits after actions" if worst < 1.0 else "OVER CAPACITY even after actions"
        print(f"{key:15} " + "  ".join(f"{d}-{e} {b['before'][(d, e)]:.0%}->{b['after'].get((d, e), 0):.0%}"
                                       for d, e in hot) + f"   [{flag}]")
