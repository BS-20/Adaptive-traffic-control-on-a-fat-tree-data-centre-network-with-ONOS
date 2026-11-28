#!/usr/bin/env python3
"""Labelled training data for the DDoS detector. Runs inside the Mininet image:

    ./run.sh collect --gen-runs 40 --gen-duration 120 --tag data_full    # about 2 h, on mains power
    ./run.sh collect --gen-runs 4 --gen-duration 60 --tag data_smoke     # 6 min check

Each run plays one random mix from traffic.gen_plan (normal users of five kinds,
and in about 70 % of runs a flood from 1 to 6 hosts). app.py runs with
--features record: it observes and writes features.csv, and takes no action,
so the features are what the detector will see before it acts.
Output: results/datasets/<tag>/run<NN>/{features.csv, meta.json}. meta.json has
each flood host's attack window in phase seconds; train.py turns that into labels.
"""
import json, os, random, subprocess, sys, time
import config, fattree, traffic
from experiment import log


def main():
    cfg, _ = config.resolve(ap=config.parser(__doc__))
    tag = cfg["tag"] or time.strftime("data_%Y-%m-%d_%H%M%S")
    run_dir = os.path.join("results", "datasets", tag)
    start = int(cfg["gen_start"])
    if start == 1 and os.path.exists(run_dir) and os.listdir(run_dir):
        raise SystemExit(f"{run_dir} already has data. Pick another --tag.")
    if start > 1 and os.path.exists(os.path.join(run_dir, f"run{start:02d}")):
        raise SystemExit(f"{run_dir}/run{start:02d} exists. Move the partial run aside first.")
    os.makedirs(run_dir, exist_ok=True)
    # Same seeds as an unbroken run: run i always uses seed * 1000 + i.
    cfg_path = os.path.join(run_dir, "config.json" if start == 1 else f"config_resume{start:02d}.json")
    config.save(cfg, cfg_path)
    from mininet.log import setLogLevel
    from onos_client import Onos
    setLogLevel("warning")
    onos = Onos(cfg["onos_url"])
    onos.post("/network/configuration", fattree.netcfg(cfg))
    subprocess.run([sys.executable, "controller/app.py", "--cleanup", "--config", cfg_path, "--out", run_dir])
    clients, servers = fattree.hosts_by_role(cfg)
    dur = int(cfg["gen_duration"])
    net = fattree.start_net(cfg)
    net.start()
    try:
        time.sleep(cfg["discovery_wait"])
        log(run_dir, "pingall loss %:", net.pingAll(timeout="1"))
        for i in range(start, cfg["gen_runs"] + 1):
            rng = random.Random(cfg["seed"] * 1000 + i)
            flows, attack = traffic.gen_plan(cfg, clients, servers, rng, dur)
            d = os.path.abspath(os.path.join(run_dir, f"run{i:02d}"))
            os.makedirs(d)
            app = subprocess.Popen([sys.executable, "controller/app.py", "--features", "record", "--out", d,
                                    "--config", cfg_path], stdout=subprocess.DEVNULL)
            time.sleep(cfg["app_warmup"])
            for j, f in enumerate(flows):
                f["log"] = f"iperf_{j}_{f['src']}-{f['dst']}.log"
                net.get(f["dst"]).cmd(traffic.server_cmd(f, os.path.join(d, f["log"])))
            time.sleep(cfg["server_lead"])
            t0 = time.time()
            for f in flows:
                net.get(f["src"]).cmd(traffic.client_cmd(f, net.get(f["dst"]).IP(), dur))
            meta = {"run": i, "t0": t0, "duration": dur, "flows": flows,
                    "attack": {h: list(w) for h, w in attack.items()}}
            with open(os.path.join(d, "meta.json"), "w") as fh:
                json.dump(meta, fh, indent=2)
            kinds = sorted({f["role"] for f in flows})
            log(run_dir, f"run {i}/{cfg['gen_runs']}: {len(flows)} flows {kinds}, "
                         f"flooders {sorted(attack)}")
            time.sleep(dur + cfg["drain"])
            for h in {f["dst"] for f in flows}:
                net.get(h).cmd("pkill -f 'iperf -s'")
            app.terminate()
            app.wait(15)
            time.sleep(cfg["idle_gap"])
    finally:
        subprocess.run([sys.executable, "controller/app.py", "--cleanup", "--config", cfg_path, "--out", run_dir])
        net.stop()
    log(run_dir, f"done: {cfg['gen_runs']} runs in {run_dir}. Train: ./run.sh train {run_dir}")


if __name__ == "__main__":
    main()
