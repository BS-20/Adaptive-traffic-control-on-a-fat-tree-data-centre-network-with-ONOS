"""DDoS stage 2: features, model scoring and graded mitigation. Standard library only.

Runs inside the Mininet image, which has no xgboost. The trained model is the
JSON file xgboost writes (train.py); XGBModel walks its trees in plain Python.

    FEATURES        the 9 per-host features (docs/PROJECT_EXPLAINED.md section 7)
    host_features   computes them from one round of ONOS counters
    XGBModel        P(attack) from an xgboost JSON model, plus the top features behind it
    RuleModel       the old fixed rule as a scorer (fallback when no model file exists)
    Mitigator       score -> quarantine or block, hold time, doubling for repeat offenders
"""
import json
import math
from collections import defaultdict

FEATURES = ("pps", "mbps", "avg_bytes", "n_dst", "reverse", "growth", "fan_in", "dst_share", "over_s")
ACTIVE_BPS = 8e3          # a pair under 1 kB/s counts as idle


def pair_rates(flows):
    """{(src, dst): bit/s}, the highest rate over the switches that carry the pair."""
    out = defaultdict(float)
    for f in flows:
        k = (f["src"], f["dst"])
        out[k] = max(out[k], f["rate"])
    return dict(out)


def host_features(host_rate, host_pps, pairs, mean_bps, over_s, floor_bps=1e6):
    """{mac: [9 floats in FEATURES order]} for every host that sent anything.

    host_rate, host_pps: offered rate at the host port (before any meter or drop rule)
    pairs:    {(src, dst): bit/s} from flow rules
    mean_bps: {mac: baseline mean bit/s}   over_s: {mac: seconds over threshold, last 30 s}
    """
    active = {k: r for k, r in pairs.items() if r >= ACTIVE_BPS}
    sent = defaultdict(dict)     # src -> {dst: bit/s}
    inbound = defaultdict(dict)  # dst -> {src: bit/s}
    for (s, d), r in active.items():
        sent[s][d] = r
        inbound[d][s] = r
    out = {}
    for mac, bps in host_rate.items():
        pps = host_pps.get(mac, 0.0)
        if bps <= 0 and pps <= 0:
            continue
        dsts = sent.get(mac, {})
        out_bps = sum(dsts.values())
        back = sum(sent.get(d, {}).get(mac, 0.0) for d in dsts)
        main = max(dsts, key=lambda d: (dsts[d], d)) if dsts else None
        fan = inbound.get(main, {}) if main else {}
        out[mac] = [
            round(pps, 1),
            round(bps / 1e6, 4),
            round(bps / 8 / pps, 1) if pps > 0 else 0.0,
            len(dsts),
            round(min(10.0, back / out_bps), 4) if out_bps > 0 else 0.0,
            round(min(100.0, bps / max(mean_bps.get(mac, 0.0), floor_bps)), 3),
            len(fan),
            round(fan[mac] / sum(fan.values()), 4) if fan else 0.0,
            over_s.get(mac, 0.0),
        ]
    return out


def dst_entropy(pairs):
    """Normalised entropy of traffic over destinations (Mousavi's detector, bit/s instead of packets).

    Returns (entropy 0..1, top destination). 1 = spread evenly, near 0 = one destination takes all.
    """
    by_dst = defaultdict(float)
    for (_, d), r in pairs.items():
        if r >= ACTIVE_BPS:
            by_dst[d] += r
    total = sum(by_dst.values())
    if len(by_dst) < 2 or total <= 0:
        return 1.0, (next(iter(by_dst)) if by_dst else None)
    h = -sum(r / total * math.log(r / total) for r in by_dst.values())
    return round(h / math.log(len(by_dst)), 4), max(by_dst, key=by_dst.get)


class XGBModel:
    """Binary xgboost model read from its JSON dump. predict() gives P(attack).

    Each tree: go left when x[split] < condition (missing value: default_left).
    A leaf's value is in split_conditions. Margin = base margin + sum of leaves,
    P = sigmoid(margin). explain() splits the margin over features along the
    decision path (Saabas): each split credits its feature with the change in
    node weight, so the top 3 features behind a score can be shown to a human.
    """

    def __init__(self, path):
        with open(path) as f:
            m = json.load(f)
        learner = m["learner"]
        self.names = learner.get("feature_names") or list(FEATURES)
        base = str(learner["learner_model_param"]["base_score"]).strip("[]").split(",")[0]
        p = float(base)
        objective = learner.get("objective", {}).get("name", "binary:logistic")
        if objective != "binary:logistic":
            raise ValueError(f"{path}: objective {objective}, want binary:logistic")
        self.base = math.log(p / (1 - p)) if 0 < p < 1 else 0.0
        self.trees = [(t["left_children"], t["right_children"], t["split_indices"],
                       t["split_conditions"], t["default_left"], t["base_weights"])
                      for t in learner["gradient_booster"]["model"]["trees"]]

    def margin(self, x, contrib=None):
        total = self.base
        for left, right, idx, cond, dflt, w in self.trees:
            n = 0
            while left[n] != -1:
                v = x[idx[n]]
                nxt = (left[n] if dflt[n] else right[n]) if v is None or v != v else \
                      (left[n] if v < cond[n] else right[n])
                if contrib is not None:
                    contrib[idx[n]] += w[nxt] - w[n]
                n = nxt
            total += cond[n]
        return total

    def predict(self, x):
        return 1.0 / (1.0 + math.exp(-self.margin(x)))

    def explain(self, x, top=3):
        c = [0.0] * len(self.names)
        p = 1.0 / (1.0 + math.exp(-self.margin(x, c)))
        order = sorted(range(len(c)), key=lambda i: -c[i])[:top]
        return p, [(self.names[i], x[i], round(c[i], 3)) for i in order]


class RuleModel:
    """The 18 Nov fixed rule as a scorer: 1.0 if pps >= limit and average packet <= size, else 0.0."""

    def __init__(self, pps_limit=2000, small_bytes=200):
        self.pps_limit, self.small = pps_limit, small_bytes

    def predict(self, x):
        return 1.0 if x[0] >= self.pps_limit and 0 < x[2] <= self.small else 0.0

    def explain(self, x, top=3):
        return self.predict(x), [("pps", x[0], 0), ("avg_bytes", x[2], 0)][:top]


def load_model(path, pps_limit=2000, small_bytes=200):
    """(model, description). Falls back to the fixed rule when the file is missing."""
    try:
        return XGBModel(path), f"xgboost {path}"
    except (OSError, ValueError, KeyError) as e:
        return RuleModel(pps_limit, small_bytes), f"fixed rule (no model: {e.__class__.__name__})"


class Mitigator:
    """Graded response. Score >= block: drop at the ingress port. Score >= quarantine: 1 Mbit/s meter.

    A mitigation is lifted once the host's offered rate stays below release
    level for its hold time. A host mitigated again within `repeat_window`
    seconds of its last release gets double the previous hold (10, 20, 40 s).
    Trusted hosts (dashboard button) are never mitigated.
    """

    def __init__(self, quarantine=0.5, block=0.9, hold=10, repeat_window=60):
        self.q, self.b, self.hold, self.window = quarantine, block, hold, repeat_window
        self.active = {}     # mac -> {"kind", "since", "calm", "hold", "score"}
        self.history = {}    # mac -> {"end", "strikes"}
        self.trusted = set()

    def decide(self, mac, score):
        """'block', 'quarantine' or None for a flagged host with this score."""
        if mac in self.trusted:
            return None
        cur = self.active.get(mac, {}).get("kind")
        if score >= self.b and cur != "block":
            return "block"
        if score >= self.q and cur is None:
            return "quarantine"
        return None

    def start(self, mac, kind, now, score):
        h = self.history.get(mac)
        cur = self.active.get(mac)
        if cur:                                   # quarantine escalated to block keeps its hold
            hold = cur["hold"]
        elif h and now - h["end"] <= self.window:
            h["strikes"] += 1
            hold = self.hold * 2 ** h["strikes"]
        else:
            self.history[mac] = {"end": now, "strikes": 0}
            hold = self.hold
        self.active[mac] = {"kind": kind, "since": now, "calm": None, "hold": hold, "score": score}
        return hold

    def releases(self, calm, now):
        """Hosts whose mitigation can end. calm: {mac: True if below release level this round}."""
        out = []
        for mac, st in self.active.items():
            if calm.get(mac, False):
                st["calm"] = st["calm"] or now
                if now - st["calm"] >= st["hold"]:
                    out.append(mac)
            else:
                st["calm"] = None
        return out

    def end(self, mac, now):
        st = self.active.pop(mac, None)
        h = self.history.setdefault(mac, {"end": now, "strikes": 0})
        h["end"] = now
        return st
