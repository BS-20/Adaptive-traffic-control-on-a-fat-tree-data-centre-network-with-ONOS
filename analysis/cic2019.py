#!/usr/bin/env python3
"""CICDDoS2019 (Sharafaldin et al. 2019, the dataset Alamri [A1] trains on) in our 9-feature format.

CICFlowMeter gives one row per flow. ONOS gives per-host counters every 2 s. This script
replays the flows as if ONOS were watching: each flow's bytes and packets are spread evenly
over its lifetime in 1 s bins, rates are taken over the same 6 s window, and every 2 s round
goes through the same logic.Monitor and detect.host_features that app.py uses. So the rows
have exactly the columns of a collect.py features.csv and train.py reads them unchanged.

    ./run.sh cic2019 RAW.csv [RAW.csv ...] --out results/datasets/cic2019
    ./run.sh cic2019 --check results/datasets/cic2019 --model models/xgb.json

Per input file: <out>/<name>/{features.csv, meta.json}. features.csv adds a `label` column
(1 when over half the bytes a host sent in the window came from attack-labelled flows).
meta.json holds each host's attack window, so train.py labels it the same way as Mininet runs.

Approximations, stated so nobody over-reads the numbers:
- Only lab hosts (192.168.50.x victims and users, 172.16.0.x attacker) get feature rows.
  Internet servers still count as destinations and as senders of reply traffic.
- Bytes = payload + header length + 14 B Ethernet per packet, close to what a switch port counts.
- A flow's rate is assumed constant over its life. Short bursts inside a long flow are smoothed.
- CIC attacks run at hundreds of Mbit/s on a real network. Our links are 10 Mbit/s. So pps and
  mbps are on a different scale; avg_bytes, n_dst, reverse, fan_in, dst_share are scale-free.
"""
import argparse, csv, json, math, os
from collections import defaultdict
from datetime import datetime

import detect, logic

POLL, WINDOW = 2, 6                    # config.py poll and rate_window
LOCAL = ("192.168.50.", "172.16.0.")
COLS = ["time", "host", *detect.FEATURES, "tvc", "thr_mbps", "thr_pps", "status",
        "dst_entropy", "main_is_top", "label"]


def ts(s):
    s = s.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y %I:%M:%S %p", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(s, fmt).timestamp()
        except ValueError:
            pass
    raise ValueError(f"timestamp {s!r}")


def num(row, i, default=0.0):
    try:
        v = float(row[i])
        return v if math.isfinite(v) else default
    except (ValueError, IndexError):
        return default


def bin_flows(path):
    """{second: {(src, dst): [bytes, pkts, attack_bytes]}}, plus row and label counts."""
    bins = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0]))
    counts, bad = defaultdict(int), 0
    with open(path, newline="", errors="replace") as f:
        r = csv.reader(f)
        h = [x.strip() for x in next(r)]
        ix = {k: h.index(k) for k in ("Source IP", "Destination IP", "Timestamp", "Flow Duration",
                                       "Total Fwd Packets", "Total Backward Packets",
                                       "Total Length of Fwd Packets", "Total Length of Bwd Packets",
                                       "Fwd Header Length", "Bwd Header Length", "Label")}
        for row in r:
            try:
                t0 = ts(row[ix["Timestamp"]])
            except (ValueError, IndexError):
                bad += 1          # a range-cut download ends mid-row
                continue
            src, dst = row[ix["Source IP"]].strip(), row[ix["Destination IP"]].strip()
            label = row[ix["Label"]].strip()
            counts[label] += 1
            attack = label.upper() != "BENIGN"
            dur = max(num(row, ix["Flow Duration"]) / 1e6, 0.0)
            dirs = []
            for pk, ln, hl, a, b in (("Total Fwd Packets", "Total Length of Fwd Packets", "Fwd Header Length", src, dst),
                                     ("Total Backward Packets", "Total Length of Bwd Packets", "Bwd Header Length", dst, src)):
                p = num(row, ix[pk])
                if p <= 0:
                    continue
                hdr = num(row, ix[hl])
                if hdr <= 0 or hdr > 120 * p:     # CICFlowMeter header counts are sometimes garbage
                    hdr = 40 * p
                dirs.append(((a, b), num(row, ix[ln]) + hdr + 14 * p, p))
            s0, s1 = int(t0), int(t0 + dur)
            n = s1 - s0 + 1
            for key, by, p in dirs:
                for s in range(s0, s1 + 1):
                    c = bins[s][key]
                    c[0] += by / n
                    c[1] += p / n
                    if attack and key[0] == src:     # the victim's replies are not attack traffic
                        c[2] += by / n
    return bins, dict(counts), bad


def convert(path, out_root):
    name = os.path.splitext(os.path.basename(path))[0]
    bins, counts, bad = bin_flows(path)
    if not bins:
        raise SystemExit(f"{path}: no rows")
    d = os.path.join(out_root, name)
    os.makedirs(d, exist_ok=True)
    mon = logic.Monitor(rounds=15, beta=1.2, floor_bps=1e6, floor_pps=300.0, tvc_max=3)
    first, last = min(bins), max(bins)
    windows, rows = defaultdict(list), 0
    with open(os.path.join(d, "features.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(COLS)
        for now in range(first + WINDOW, last + 1, POLL):
            pairs_b, pairs_atk = defaultdict(float), defaultdict(float)
            host_rate, host_pps, host_atk = defaultdict(float), defaultdict(float), defaultdict(float)
            for s in range(now - WINDOW + 1, now + 1):
                for (a, b), (by, p, ab) in bins.get(s, {}).items():
                    pairs_b[(a, b)] += by * 8 / WINDOW
                    if a.startswith(LOCAL):
                        host_rate[a] += by * 8 / WINDOW
                        host_pps[a] += p / WINDOW
                        host_atk[a] += ab * 8 / WINDOW
            if not host_rate:
                continue
            pairs = dict(pairs_b)
            mon.observe(host_rate, host_pps)
            feats = detect.host_features(host_rate, host_pps, pairs,
                                         {m: mon.bps.mean(m) for m in host_rate},
                                         {m: mon.over_rounds(m) * POLL for m in host_rate}, 1e6)
            ent, top = detect.dst_entropy(pairs)
            for mac, x in sorted(feats.items()):
                mine = {b: r for (a, b), r in pairs.items() if a == mac and r >= detect.ACTIVE_BPS}
                main = max(mine, key=mine.get) if mine else None
                lab = int(host_rate[mac] > 0 and host_atk[mac] / host_rate[mac] > 0.5)
                if lab:
                    windows[mac].append(now - first)
                w.writerow([float(now), mac, *x, mon.tvc.get(mac, 0),
                            round(mon.bps.threshold(mac) / 1e6, 3), round(mon.pps.threshold(mac), 1),
                            "normal", ent, int(main is not None and main == top), lab])
                rows += 1
    meta = {"source": os.path.abspath(path), "dataset": "CICDDoS2019", "t0": float(first),
            "duration": float(last - first), "flow_rows": counts, "bad_rows": bad,
            "attack": {h: [min(t), max(t)] for h, t in windows.items()}}
    json.dump(meta, open(os.path.join(d, "meta.json"), "w"), indent=2)
    pos = sum(len(t) for t in windows.values())
    print(f"{name}: {sum(counts.values())} flows {counts}, {bad} bad rows -> {rows} host-rounds, "
          f"{pos} attack, {last - first} s, attackers {sorted(windows)}")


def check(root, model_path, window=WINDOW):
    """Score every converted row with a model trained on our Mininet data, plus the fixed rule."""
    model = detect.XGBModel(model_path)
    print(f"model {model_path} on {root}")
    print("| File | Rows | Attack rows | Rule P / R / F1 | Model P / R / F1 | Model FPR |")
    print("|---|---|---|---|---|---|")
    tot = defaultdict(lambda: [0, 0, 0, 0])
    for name in sorted(os.listdir(root)):
        f = os.path.join(root, name, "features.csv")
        if not os.path.exists(f):
            continue
        c = {"rule": [0, 0, 0, 0], "model": [0, 0, 0, 0]}   # tp fp fn tn
        n = pos = 0
        for r in csv.DictReader(open(f)):
            if float(r["pps"]) < 10:                       # train.py IDLE_PPS
                continue
            y = int(r["label"])
            x = [float(r[k]) for k in detect.FEATURES]
            preds = {"rule": int(x[0] >= 2000 and x[2] <= 200), "model": int(model.predict(x) >= 0.5)}
            for k, p in preds.items():
                c[k][(0 if y else 1) if p else (2 if y else 3)] += 1
                tot[k][(0 if y else 1) if p else (2 if y else 3)] += 1
            n += 1
            pos += y
        print(f"| {name} | {n} | {pos} | {prf(c['rule'])} | {prf(c['model'])} | {fpr(c['model'])} |")
    print(f"| **all** | | | {prf(tot['rule'])} | {prf(tot['model'])} | {fpr(tot['model'])} |")


def prf(c):
    tp, fp, fn, _ = c
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return f"{p:.2f} / {r:.2f} / {2 * p * r / (p + r) if p + r else 0.0:.2f}"


def fpr(c):
    _, fp, _, tn = c
    return f"{fp / (fp + tn):.4f}" if fp + tn else "n/a"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csvs", nargs="*")
    ap.add_argument("--out", default="results/datasets/cic2019")
    ap.add_argument("--check", metavar="DIR")
    ap.add_argument("--model", default="models/xgb.json")
    a = ap.parse_args()
    if a.check:
        return check(a.check, a.model)
    if not a.csvs:
        ap.error("give CIC CSV files, or --check DIR")
    for p in a.csvs:
        convert(p, a.out)


if __name__ == "__main__":
    main()
