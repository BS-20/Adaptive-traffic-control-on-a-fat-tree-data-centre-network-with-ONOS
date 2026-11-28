"""Command protocol of the live demo. Pure, so it unit-tests offline.

The dashboard (host Python) and demo.py (inside the Mininet image) both call
validate(). The dashboard rejects a bad command with HTTP 400 before it writes
anything. demo.py checks again, because demo_cmds.jsonl is a plain file.

One command is one JSON line in <run>/demo_cmds.jsonl:
    {"id": "c12", "action": "flood", "srcs": ["h11", "h15"], "dst": "h25", "rate": 4, "pkt": 64}

Every flow is UDP iperf between emulated Mininet hosts, built by traffic.py.
Nothing leaves the emulation.
"""
import random
import re

import config
import fattree
import traffic

HOST = re.compile(r"^h([1-9][0-9]{0,3})$")

MAX_FLOWS = 24            # concurrent demo flows
MAX_OFFERED = 160.0       # Mbit/s offered by all demo flows together
MAX_DURATION = 300        # seconds one flow may run
MAX_DELAY = 30            # seconds a flow may wait before it starts

# action -> (rate cap Mbit/s, default rate, default packet bytes)
TRAFFIC = {
    "flood":     (8.0, 4.0, 64),      # small packets at a high packet rate
    "greedy":    (50.0, 30.0, 1470),  # one host far above its fair share
    "elephants": (8.0, 4.0, 1470),    # flows that cross the core and congest links
    "legit":     (8.0, 2.0, 1470),    # normal clients
    "voip":      (5.0, 3.0, 120),     # legitimate small-packet host (false positive check)
}
ROLE = {"flood": "flood", "greedy": "main", "elephants": "main", "legit": "legit", "voip": "voip"}
CONTROL = ("probe", "link", "stop", "reset", "restart_app", "shutdown", "app")
RUNS = ("scenario", "transfer")        # a whole test case, a sized file transfer
SCENARIOS = config.MATRIX + ("linkfail", "burst", "hard", "hping")
MAX_TRANSFER_MB = 500
OVERRIDES = ("trust", "untrust", "unblock")      # go to commands.jsonl, read by app.py
ACTIONS = tuple(TRAFFIC) + CONTROL + RUNS


def n_hosts(cfg):
    return fattree.dims(cfg)["n_hosts"]


def fabric_links(cfg):
    """Every switch-to-switch link of the plan as a sorted pair: {('a1', 'e1'), ...}."""
    return {tuple(sorted((a, b))) for a, b, kind in fattree.plan(cfg)[2] if kind == "fabric"}


def host(name, cfg, what="host"):
    m = HOST.match(str(name))
    if not m or not 1 <= int(m.group(1)) <= n_hosts(cfg):
        raise ValueError(f"{what} {name!r} is not a host of this topology (h1..h{n_hosts(cfg)})")
    return f"h{int(m.group(1))}"


def number(cmd, key, default, lo, hi, cast=float):
    v = cmd.get(key, default)
    try:
        v = cast(v)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a number, got {v!r}") from None
    if v != v or not lo <= v <= hi:          # v != v catches NaN
        raise ValueError(f"{key} must be between {lo:g} and {hi:g}, got {v:g}")
    return v


def pairs_of(cmd, cfg, preset_key):
    """[(src, dst)] from cmd['pairs'] or from the config preset (te_pairs, ddos_legit)."""
    if cmd.get("pairs") in (None, "preset"):
        spec = cfg[preset_key]
        if spec.startswith("random:"):
            raise ValueError(f"{preset_key} is random in this config: send explicit pairs")
        raw = [(s, d) for s, d, _ in config.parse_flows(spec, 1.0)]
    else:
        raw = cmd["pairs"]
        if not isinstance(raw, list) or not raw:
            raise ValueError("pairs must be a non-empty list of [src, dst]")
    out = []
    for p in raw:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise ValueError(f"bad pair {p!r}, want [src, dst]")
        s, d = host(p[0], cfg, "source"), host(p[1], cfg, "destination")
        if s == d:
            raise ValueError(f"{s} cannot send to itself")
        out.append((s, d))
    if len(out) > 8:
        raise ValueError("at most 8 pairs per command")
    return out


def validate(cmd, cfg):
    """Normalised copy of one command, or ValueError with a message for the operator."""
    if not isinstance(cmd, dict):
        raise ValueError("a command is a JSON object")
    action = cmd.get("action")
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action!r}. Known: {', '.join(ACTIONS)}")
    out = {"action": action}
    if "id" in cmd:
        out["id"] = str(cmd["id"])[:40]
    if action in TRAFFIC:
        cap, rate, pkt = TRAFFIC[action]
        out["rate"] = number(cmd, "rate", rate, 0.01, cap)
        out["pkt"] = int(number(cmd, "pkt", pkt, 32, 1470, int))
        out["duration"] = int(number(cmd, "duration", 60, 5, MAX_DURATION, int))
        out["delay"] = number(cmd, "delay", 0, 0, MAX_DELAY)
        if action == "flood":
            srcs = cmd.get("srcs")
            if not isinstance(srcs, list) or not 1 <= len(srcs) <= 8:
                raise ValueError("srcs must list 1 to 8 flooding hosts")
            srcs = [host(s, cfg, "source") for s in srcs]
            if len(set(srcs)) != len(srcs):
                raise ValueError("a source is listed twice")
            dst = host(cmd.get("dst"), cfg, "victim")
            if dst in srcs:
                raise ValueError(f"victim {dst} cannot flood itself")
            if "pps" in cmd:                  # packet rate given: rate follows from it, cap still applies
                pps = number(cmd, "pps", 0, 50, 20000)
                out["rate"] = round(pps * out["pkt"] * 8 / 1e6, 4)
                if out["rate"] > cap:
                    raise ValueError(f"{pps:g} pkt/s of {out['pkt']} B is {out['rate']:g} Mbit/s, cap is {cap:g}")
                out["pps"] = pps
            out.update(srcs=srcs, dst=dst, pairs=[(s, dst) for s in srcs])   # srcs/dst kept: validate() of this output is the same
        elif action in ("greedy", "voip"):
            s, d = host(cmd.get("src"), cfg, "source"), host(cmd.get("dst"), cfg, "destination")
            if s == d:
                raise ValueError(f"{s} cannot send to itself")
            out.update(src=s, dst=d, pairs=[(s, d)])
        else:
            out["pairs"] = pairs_of(cmd, cfg, "te_pairs" if action == "elephants" else "ddos_legit")
    elif action == "probe":
        s, d = host(cmd.get("src"), cfg, "source"), host(cmd.get("dst"), cfg, "destination")
        if s == d:
            raise ValueError(f"{s} cannot ping itself")
        out.update(src=s, dst=d, duration=int(number(cmd, "duration", 120, 5, MAX_DURATION, int)))
    elif action == "link":
        a, b = str(cmd.get("a", "")), str(cmd.get("b", ""))
        if tuple(sorted((a, b))) not in fabric_links(cfg):
            raise ValueError(f"{a}-{b} is not a fabric link of this topology")
        state = cmd.get("state")
        if state not in ("up", "down"):
            raise ValueError("state must be up or down")
        out.update(a=a, b=b, state=state)
    elif action == "stop":
        if cmd.get("group") is not None:
            out["group"] = str(cmd["group"])[:40]
    elif action == "app":
        if cmd.get("state") not in ("on", "off"):
            raise ValueError("state must be on or off")
        out["state"] = cmd["state"]
    elif action == "transfer":
        s, d = host(cmd.get("src"), cfg, "sender"), host(cmd.get("dst"), cfg, "receiver")
        if s == d:
            raise ValueError(f"{s} cannot send a file to itself")
        out.update(src=s, dst=d, size_mb=number(cmd, "size_mb", 20, 0.1, MAX_TRANSFER_MB),
                   delay=number(cmd, "delay", 0, 0, MAX_DELAY))
    elif action == "scenario":
        key = cmd.get("key")
        if key not in SCENARIOS:
            raise ValueError(f"unknown test case {key!r}. Known: {', '.join(SCENARIOS)}")
        try:
            scenario_plan(cfg, key)
        except SystemExit as e:                # traffic.plan names a host this topology lacks
            raise ValueError(f"{key} needs the k=4 network ({e})") from None
        out["key"] = key
    return out


def all_hosts(cfg):
    return [h[0] for h in fattree.plan(cfg)[1]]


def scenario_plan(cfg, key):
    """The exact flows and probe ping that experiment.py runs for test case `key` (same seed)."""
    clients, servers = fattree.hosts_by_role(cfg)
    return traffic.plan(cfg, key, clients, servers, random.Random(cfg["seed"]))


def validate_override(cmd, cfg):
    """Engineer override for app.py (commands.jsonl): {cmd: trust|untrust|unblock, host: hN}."""
    if not isinstance(cmd, dict) or cmd.get("cmd") not in OVERRIDES:
        raise ValueError(f"want {{cmd: {'|'.join(OVERRIDES)}, host: hN}}")
    return {"cmd": cmd["cmd"], "host": host(cmd.get("host"), cfg)}


def flows_for(cmd, ports):
    """traffic.py flow dicts of a validated traffic command, one port of `ports` each.

    offset stays 0: demo.py waits out cmd['delay'] itself, so a stop before the
    start leaves no sleeping shell behind that would start the flow later.
    """
    return [dict(src=s, dst=d, rate=cmd["rate"], pkt=cmd["pkt"], role=ROLE[cmd["action"]],
                 offset=0.0, length=cmd["duration"], port=port, kind=cmd["action"])
            for (s, d), port in zip(cmd["pairs"], ports)]


def check_budget(active, new):
    """ValueError if starting `new` flows next to `active` ones breaks the demo caps."""
    if len(active) + len(new) > MAX_FLOWS:
        raise ValueError(f"at most {MAX_FLOWS} demo flows at once ({len(active)} running). Stop some first")
    offered = sum(f["rate"] for f in active) + sum(f["rate"] for f in new)
    if offered > MAX_OFFERED:
        raise ValueError(f"offered load would be {offered:.0f} Mbit/s, cap is {MAX_OFFERED:g}. Stop some flows first")
