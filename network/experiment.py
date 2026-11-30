#!/usr/bin/env python3
"""Before/after experiments on the fat-tree. Run through run.sh:

    ./run.sh experiment --scenario te               congestion-aware rerouting
    ./run.sh experiment --scenario police           bandwidth policing
    ./run.sh experiment --scenario ddos             flood blocking (benign load test, emulated hosts only)
    ./run.sh experiment --scenario linkfail         TC8: te traffic, link_fail goes down mid-phase
    ./run.sh experiment --scenario burst            TC9: heavy user on a quiet network, bursty user
    ./run.sh experiment --scenario hard             TC11: low-rate flood, distributed flood, VoIP-like host
    ./run.sh experiment --scenario all --repeats 3  everything, 3 times, mean and spread
    ./run.sh experiment --help                      every parameter (see config.py)

Each scenario runs the same traffic twice: app off (ONOS forwarding only), then app on.
Each repeat starts a fresh Mininet. Output goes to a new folder, never over old results:
    results/runs/<tag>/config.json        the exact parameters, reusable with --config
    results/runs/<tag>/rep<r>/<scenario>_<phase>/   raw iperf, ping, app events
    results/runs/<tag>/summary_mean_std.csv, summary.md   tables (measure.py)
Figures: ./run.sh analyse results/runs/<tag>   (on the host, needs matplotlib)
"""
import json, os, subprocess, sys, time
import config, fattree, measure, traffic
from onos_client import Onos


def log(run_dir, *a):
    line = " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(os.path.join(run_dir, "run_log.txt"), "a") as f:
        f.write(line + "\n")


def run_phase(net, cfg, phase_dir, key, phase, rep, flows, ping):
    phase_dir = os.path.abspath(phase_dir)   # host shells write the logs, so no relative paths
    os.makedirs(phase_dir, exist_ok=True)
    meta = {"scenario": key, "phase": phase, "rep": rep, "settle": cfg["settle"],
            "duration": cfg["duration"], "flows": [], "ping": {}}
    for i, f in enumerate(flows):
        f = dict(f, log=f"iperf_{i}_{f['src']}-{f['dst']}.log")
        if f.get("proto") == "tcp":             # client side: retransmits and TCP RTT
            f["clog"] = f"client_{i}_{f['src']}-{f['dst']}.log"
        meta["flows"].append(f)
        net.get(f["dst"]).cmd(traffic.server_cmd(f, os.path.join(phase_dir, f["log"])))
    time.sleep(cfg["server_lead"])
    ps, pd = ping
    meta["ping"] = {"src": ps, "dst": pd, "log": f"ping_{ps}-{pd}.log"}
    meta["t0"] = time.time()
    net.get(ps).cmd(traffic.ping_cmd(net.get(pd).IP(), cfg, os.path.join(phase_dir, meta["ping"]["log"])))
    for f in meta["flows"]:
        cf = dict(f, clog=os.path.join(phase_dir, f["clog"])) if f.get("clog") else f
        net.get(f["src"]).cmd(traffic.client_cmd(cf, net.get(f["dst"]).IP(), cfg["duration"]))
    fail = cfg["link_fail"] if "linkfail" in key.split("+") else ""
    if fail:
        meta["link_fail"], meta["link_fail_at"] = fail, float(cfg["link_fail_at"])
    with open(os.path.join(phase_dir, "meta.json"), "w") as fh:
        json.dump(meta, fh, indent=2)
    if fail:                                  # TC8: one fabric link dies mid-phase
        a, b = fail.split(":")
        time.sleep(max(0.0, meta["t0"] + meta["link_fail_at"] - time.time()))
        net.configLinkStatus(a, b, "down")
        print(f"*** link {a}-{b} down at {time.time() - meta['t0']:.1f} s", flush=True)
        time.sleep(max(0.0, meta["t0"] + cfg["duration"] + cfg["drain"] - time.time()))
        net.configLinkStatus(a, b, "up")
    else:
        time.sleep(cfg["duration"] + cfg["drain"])
    for f in meta["flows"]:
        net.get(f["dst"]).cmd("pkill -f 'iperf -s'")
    if fail:
        time.sleep(5)                         # LLDP finds the link again before the next phase


def scenario(net, cfg, cfg_path, rep_dir, key, rep, rng, onos):
    clients, servers = fattree.hosts_by_role(cfg)
    flows, ping = traffic.plan(cfg, key, clients, servers, rng)
    for w in traffic.warnings(flows, servers):
        log(os.path.dirname(rep_dir), "warning:", w)
    for phase in ("before", "after"):
        phase_dir = os.path.join(rep_dir, f"{key}_{phase}")
        log(os.path.dirname(rep_dir), f"*** rep {rep} {key}_{phase}: {cfg['duration']} s of traffic")
        # App off = observe only: the same ONOS polling, link load logged to util.csv, no rule or meter.
        feats = config.features(key) if phase == "after" else "observe"
        app = subprocess.Popen([sys.executable, "controller/app.py", "--features", feats,
                                "--out", phase_dir, "--config", cfg_path])
        time.sleep(cfg["app_warmup"])
        run_phase(net, cfg, phase_dir, key, phase, rep, flows, ping)
        if phase == "after":
            time.sleep(cfg["quiet"])
        left = len(onos.own_flows())
        app.terminate()
        app.wait(15)
        log(os.path.dirname(rep_dir), f"*** {key}_{phase}: own rules left after quiet period: {left}, "
                                      f"after app exit: {len(onos.own_flows())}")
        time.sleep(cfg["idle_gap"])


def legacy_args(argv):
    """The old form `experiment.py te police` still works: bare names become --scenario."""
    names = []
    while argv and not argv[0].startswith("-"):
        names.append(argv.pop(0))
    return (["--scenario", ",".join(names)] if names else []) + argv


def main():
    cfg, _ = config.resolve(legacy_args(sys.argv[1:]), ap=config.parser(__doc__))
    tag = cfg["tag"] or time.strftime("%Y-%m-%d_%H%M%S")
    run_dir = os.path.join("results", "runs", tag)
    if os.path.exists(run_dir) and os.listdir(run_dir):
        raise SystemExit(f"{run_dir} already has results. Pick another --tag; old results are never overwritten.")
    os.makedirs(run_dir, exist_ok=True)
    cfg_path = os.path.join(run_dir, "config.json")
    config.save(cfg, cfg_path)
    log(run_dir, fattree.summary(cfg))
    from mininet.log import setLogLevel
    setLogLevel("warning")
    onos = Onos(cfg["onos_url"])
    onos.post("/network/configuration", fattree.netcfg(cfg))
    subprocess.run([sys.executable, "controller/app.py", "--cleanup", "--config", cfg_path, "--out", run_dir])
    for rep in range(1, cfg["repeats"] + 1):
        rep_dir = os.path.join(run_dir, f"rep{rep}")
        rng = config.rng_for(cfg, rep)
        net = fattree.start_net(cfg)
        net.start()
        try:
            time.sleep(cfg["discovery_wait"])
            log(run_dir, f"rep {rep} pingall loss %:", net.pingAll(timeout="1"))
            for key in config.scenarios(cfg):
                scenario(net, cfg, cfg_path, rep_dir, key, rep, rng, onos)
        finally:
            subprocess.run([sys.executable, "controller/app.py", "--cleanup", "--config", cfg_path, "--out", run_dir])
            net.stop()
    measure.write_tables(run_dir)
    with open(os.path.join(run_dir, "summary.md")) as f:
        log(run_dir, f.read())
    log(run_dir, f"figures: ./run.sh analyse {run_dir}")


if __name__ == "__main__":
    main()
