#!/usr/bin/env python3
"""Adaptive traffic control on ONOS: one control loop, four jobs (docs/PROJECT_EXPLAINED.md sections 5 to 9).

Every `poll` seconds the loop reads ONOS (topology, port stats, flow stats), then:
    monitor  every host: adaptive threshold max(floor, beta (mu + 3 sigma)) on bit/s and pkt/s,
             TVC counts rounds over it. TVC >= 3 (6 s) flags the host
    ddos     a flagged host is scored by the model (detect.py). P >= 0.9: drop at its edge
             ingress port. P >= 0.5: quarantine meter. Else normal: TVC reset
    police   a flagged host on a link >= te_high gets a meter at max(fair share, F/2), then AIMD:
             +0.5 Mbit/s a round, halve while the link stays busy, removed once above demand
    te       a vanished link: pinned and stranded flows are re-pinned around it (REPATH).
             The topology is also re-read every link_watch s between rounds, so a dead
             link is repathed within about 0.2 s, not at the next round.
             A link >= te_high has its heaviest flow moved to the least-loaded path
    observe  none of the above: read ONOS and log link load only (the "app off" phase)
Mitigations lift after `hold` s below release level; a repeat offender's hold doubles.
police_mode fixed and detect_mode rule give the 16 Nov behaviour, for comparison.
Events go to <out>/events.csv, live state to <out>/state.json, link load per round to
<out>/util.csv, per-host features to
<out>/features.csv. Dashboard commands (unblock, trust) are read from <out>/commands.jsonl.

    ./run.sh app                         # all features, output in results/runs/live
    ./run.sh app --features te,police    # a subset
    ./run.sh app --features record       # observe only: features.csv for training, no actions
    ./run.sh app --te-high 0.6 --hold 5  # any config.py flag
    ./run.sh app --cleanup               # remove every rule and meter this app owns
"""
import csv, json, os, signal, sys, time
from collections import defaultdict
import config, detect, fattree, logic
from onos_client import Onos, OnosError

PRIO_TE, PRIO_POLICE, PRIO_BLOCK = 40000, 45000, 50000   # rule priorities. ONOS fwd uses 10
FLOW_ENDED = 0.01        # a moved flow under 1 % of link capacity has ended


def short(x):
    """of:...3001 -> e1, 00:00:00:00:00:1a -> h26."""
    if x.startswith("of:"):
        v = int(x[3:], 16)
        return "cae"[v // 0x1000 - 1] + str(v % 0x1000)
    return "h%d" % int(x.replace(":", ""), 16)


def lname(link):
    return f"{short(link[0])}-{short(link[1])}" if link else "-"


class App:
    def __init__(self, features, outdir="results/runs/live", cfg=None, logging=True):
        cfg = cfg or config.defaults()
        self.cfg = cfg
        self.onos, self.features, self.outdir = Onos(cfg["onos_url"]), features, outdir
        self.capacity = cfg["fabric_bw"] * 1e6          # bit/s of every fabric link
        self.moved = {}      # pair -> {"link", "path", "ids", "calm", "down"}
        self.policed = {}    # mac -> {"since", "calm", "device", "meter", "clones", "kind", "rate", "link", "above"}
        self.blocked = {}    # mac -> {"since", "calm", "device", "id"}
        self.port_win = logic.RateWindow(window=cfg["rate_window"])   # (device, port) -> bytes sent, rx, pkts rx
        self.flow_win = logic.RateWindow(window=cfg["rate_window"])   # flow id -> bytes
        self.limits = {fattree.host_mac(int(h[1:])): cfg["police_limit"] * 1e6
                       for h, *_ in fattree.plan(cfg)[1] if fattree.role(h, cfg) == "client"}
        self.monitor = logic.Monitor(cfg["thr_rounds"], cfg["thr_beta"], cfg["thr_floor"] * 1e6,
                                     cfg["thr_pps_floor"], cfg["tvc_max"], cfg["thr_sigmas"])
        self.mitig = detect.Mitigator(cfg["score_quarantine"], cfg["score_block"], cfg["hold"], cfg["repeat_window"])
        if cfg["detect_mode"] == "model":
            self.model, self.model_desc = detect.load_model(cfg["model_path"], cfg["flood_pps"], cfg["flood_avg_bytes"])
        else:
            self.model, self.model_desc = None, "fixed rule on every host"
        self.prev_graph, self.last_live, self.last_pairs = None, [], {}
        self.last_hosts, self.last_util = {}, {}
        self.flagged, self.scores, self.feats, self.no_meter_said, self.share_tvc = [], {}, {}, set(), {}
        self.dead = set()    # links confirmed down: they vanished and their port is down
        self.cmd_pos = 0
        self.recent, self.log_w, self.feat_w, self.util_w = [], None, None, None
        if not logging:      # --cleanup writes nothing
            return
        os.makedirs(outdir, exist_ok=True)
        new = not os.path.exists(f"{outdir}/util.csv")
        self.util_f = open(f"{outdir}/util.csv", "a", newline="")
        self.util_w = csv.writer(self.util_f)
        if new:
            self.util_w.writerow(["time", "link", "util"])
        new = not os.path.exists(f"{outdir}/events.csv")
        self.log_f = open(f"{outdir}/events.csv", "a", newline="")
        self.log_w = csv.writer(self.log_f)
        if new:
            self.log_w.writerow(["time", "feature", "event", "subject", "detail"])
        if features & {"record", "ddos"}:
            new = not os.path.exists(f"{outdir}/features.csv")
            self.feat_f = open(f"{outdir}/features.csv", "a", newline="")
            self.feat_w = csv.writer(self.feat_f)
            if new:
                self.feat_w.writerow(["time", "host", *detect.FEATURES, "tvc", "thr_mbps", "thr_pps",
                                      "status", "dst_entropy", "main_is_top"])

    def event(self, feature, ev, subject, detail=""):
        row = [round(time.time(), 2), feature, ev, subject, detail]
        if self.log_w:
            self.log_w.writerow(row)
            self.log_f.flush()
        self.recent = (self.recent + [row])[-30:]
        print(" ".join(map(str, row)), flush=True)

    # Observe -------------------------------------------------------------
    def read_graph(self):
        """{device: {neighbour: output port}} of the ACTIVE links ONOS knows now."""
        graph = defaultdict(dict)
        for l in self.onos.get("/links")["links"]:
            if l.get("state", "ACTIVE") == "ACTIVE":
                graph[l["src"]["device"]][l["dst"]["device"]] = str(l["src"]["port"])
        return dict(graph)

    def snapshot(self):
        o = self.onos
        graph = self.read_graph()
        hosts = {h["mac"].lower(): (h["locations"][0]["elementId"], str(h["locations"][0]["port"]))
                 for h in o.get("/hosts")["hosts"] if h["locations"]}
        port_rate, port_rx, port_pps = {}, {}, {}
        for d in o.get("/statistics/ports")["statistics"]:
            for p in d["ports"]:
                key = (d["device"], str(p["port"]))
                self.port_win.update(key, p.get("durationSec", 0),
                                     (p["bytesSent"], p["bytesReceived"], p["packetsReceived"]))
                r = self.port_win.rate(key) or (0.0, 0.0, 0.0)
                port_rate[key], port_rx[key], port_pps[key] = r[0] * 8, r[1] * 8, r[2]
        util = {(a, b): port_rate.get((a, port), 0) / self.capacity
                for a, nb in graph.items() for b, port in nb.items()}
        host_rate = {m: port_rx.get(loc, 0) for m, loc in hosts.items()}
        host_pps = {m: port_pps.get(loc, 0) for m, loc in hosts.items()}
        flows, seen = [], {}
        for f in o.get("/flows")["flows"]:
            crit = {c["type"]: c for c in f["selector"]["criteria"]}
            outs = [i["port"] for i in f["treatment"]["instructions"] if i["type"] == "OUTPUT"]
            if "ETH_SRC" not in crit or "ETH_DST" not in crit or not outs or not outs[0].isdigit():
                continue
            self.flow_win.update(f["id"], f.get("life", 0), (f["bytes"],))
            seen[f["id"]] = True
            rate = (self.flow_win.rate(f["id"]) or (0.0,))[0] * 8
            flows.append({"id": f["id"], "src": crit["ETH_SRC"]["mac"].lower(),
                          "dst": crit["ETH_DST"]["mac"].lower(), "device": f["deviceId"],
                          "port": outs[0], "rate": rate, "prio": f["priority"],
                          "app": f.get("appId", "")})
        self.flow_win.forget(seen)
        return graph, hosts, util, host_rate, host_pps, flows

    @staticmethod
    def live_flows(flows):
        """The rule carrying each pair's traffic on each switch: the highest priority one.

        Metered clones count. Once a meter is on, the ONOS rule under it gets no
        packets and idles out, and the pair's path would vanish without the clone.
        """
        top = {}
        for f in flows:
            if f["prio"] >= PRIO_BLOCK:
                continue
            k = (f["src"], f["dst"], f["device"])
            if k not in top or f["prio"] > top[k]["prio"]:
                top[k] = f
        return list(top.values())

    # Meters (shared by fixed policing, adaptive policing and quarantine) ---
    def meter(self, mac, dev, rate, now, kind, link=None):
        m = self.onos.add_meter(dev, kbps=max(8, int(rate / 1000)))
        self.policed[mac] = {"since": now, "calm": None, "device": dev, "meter": m, "clones": {},
                             "kind": kind, "rate": rate, "link": link, "above": None}

    def set_meter(self, mac, rate):
        """New rate: new meter, metered clones re-pointed to it, old meter deleted."""
        st = self.policed[mac]
        old, st["meter"], st["rate"] = st["meter"], self.onos.add_meter(st["device"], kbps=max(8, int(rate / 1000))), rate
        for pair, (fid, port) in list(st["clones"].items()):
            rule = logic.flow_rule(st["device"], PRIO_POLICE, [("ETH_SRC", pair[0]), ("ETH_DST", pair[1])],
                                   port, meter=st["meter"])
            nid = self.onos.add_flows([rule])[0]["flowId"]
            if nid != fid:
                self.onos.delete_flow(st["device"], fid)
            st["clones"][pair] = (nid, port)
        self.onos.delete_meter(st["device"], old)

    def unmeter(self, mac):
        st = self.policed.pop(mac)
        for fid, _ in st["clones"].values():
            self.onos.delete_flow(st["device"], fid)
        self.onos.delete_meter(st["device"], st["meter"])
        return st

    def sync_clones(self, flows):
        """Keep one metered copy of the current forwarding rule for every pair a metered host sends."""
        for mac, st in self.policed.items():
            best = {}
            for f in flows:
                if f["src"] == mac and f["device"] == st["device"] and f["prio"] < PRIO_POLICE:
                    pair = (f["src"], f["dst"])
                    if pair not in best or f["prio"] > best[pair][0]:
                        best[pair] = (f["prio"], f["port"])
            for pair, (_, port) in best.items():
                old = st["clones"].get(pair)
                if old and old[1] == port:
                    continue
                if old:
                    self.onos.delete_flow(st["device"], old[0])
                rule = logic.flow_rule(st["device"], PRIO_POLICE, [("ETH_SRC", pair[0]), ("ETH_DST", pair[1])],
                                       port, meter=st["meter"])
                st["clones"][pair] = (self.onos.add_flows([rule])[0]["flowId"], port)

    # DDoS, 16 Nov rule (detect_mode rule) -----------------------------------
    def run_ddos_rule(self, hosts, host_rate, host_pps, now):
        c = self.cfg
        for mac, pps, avg in logic.flood_suspects(host_pps, host_rate, c["flood_pps"], c["flood_avg_bytes"], self.blocked):
            if mac in self.mitig.trusted:
                continue
            dev, port = hosts[mac]
            rule = logic.flow_rule(dev, PRIO_BLOCK, [("ETH_SRC", mac)], port=None, in_port=port)
            ids = self.onos.add_flows([rule])
            self.blocked[mac] = {"since": now, "calm": None, "device": dev, "id": ids[0]["flowId"]}
            self.event("ddos", "BLOCK", short(mac), f"{pps} pkt/s avg {avg} B at {short(dev)} port {port}")
        for mac, st in list(self.blocked.items()):
            # Port rx counters see packets before the drop rule, so a blocked host is still measured.
            if host_pps.get(mac, 0) < c["flood_pps"] * c["flood_release"]:
                st["calm"] = st["calm"] or now
                if now - st["calm"] >= c["hold"]:
                    self.onos.delete_flow(st["device"], st["id"])
                    del self.blocked[mac]
                    self.event("ddos", "UNBLOCK", short(mac), f"quiet for {c['hold']} s")
            else:
                st["calm"] = None

    # DDoS, proposal (detect_mode model): score flagged hosts, graded response --
    def run_ddos_model(self, hosts, host_rate, host_pps, now):
        c = self.cfg
        for mac in self.flagged:
            if mac not in hosts or mac not in self.feats or mac in self.mitig.trusted:
                continue
            cur = self.mitig.active.get(mac, {}).get("kind")
            if cur == "block":
                continue
            back = self.feats[mac][detect.FEATURES.index("reverse")]
            if cur is None and c["responder_ratio"] and back >= c["responder_ratio"]:
                # It gets more from its peers than it sends them: ACKs of a big TCP transfer to it.
                # The model never saw a fast TCP receiver (30 Nov: it blocked one at P=0.90).
                self.monitor.normal(mac, host_rate.get(mac, 0.0), host_pps.get(mac, 0.0))
                self.event("ddos", "NORMAL", short(mac), f"responder: gets {back:g} x what it sends (TCP ACKs), not scored")
                continue
            score, top = self.model.explain(self.feats[mac])
            self.scores[mac] = (round(score, 3), top)
            why = ", ".join(f"{n}={v:g}" for n, v, _ in top)
            action = self.mitig.decide(mac, score)
            if action == "block":
                self.block(mac, hosts, now, score, why)
            elif action == "quarantine":
                self.quarantine(mac, hosts, now, score, why)
            elif cur is None:
                self.monitor.normal(mac, host_rate.get(mac, 0.0), host_pps.get(mac, 0.0))
                self.event("ddos", "NORMAL", short(mac), f"P={score:.2f} ({why})")
        calm = {m: host_rate.get(m, 0) < c["release_ratio"] * self.monitor.bps.threshold(m)
                and host_pps.get(m, 0) < c["release_ratio"] * self.monitor.pps.threshold(m)
                for m in self.mitig.active}
        for mac in self.mitig.releases(calm, now):
            self.lift(mac, now, f"below {c['release_ratio']:g} x threshold for "
                                f"{self.mitig.active[mac]['hold']:g} s")

    def block(self, mac, hosts, now, score, why):
        dev, port = hosts[mac]
        if mac in self.policed:                 # the drop rule overrides any meter on the host
            self.unmeter(mac)
        # IPv4 and IPv6 from the port, so an IPv6 flood is dropped too. ARP still passes: dropping it
        # starves the host's ARP cache, it goes quiet, and the block is lifted mid-flood (30 Nov run).
        rules = [logic.flow_rule(dev, PRIO_BLOCK, [], port=None, in_port=port, eth_type=t) for t in ("0x800", "0x86dd")]
        ids = self.onos.add_flows(rules)
        self.blocked[mac] = {"since": now, "calm": None, "device": dev, "id": ids[0]["flowId"],
                             "ids": [r["flowId"] for r in ids]}
        hold = self.mitig.start(mac, "block", now, score)
        self.event("ddos", "BLOCK", short(mac), f"P={score:.2f} ({why}) at {short(dev)} port {port}, hold {hold:g} s")

    def quarantine(self, mac, hosts, now, score, why):
        rate = self.cfg["quarantine_rate"] * 1e6
        if mac in self.policed:
            self.policed[mac]["kind"] = "quarantine"
            self.set_meter(mac, rate)
        else:
            self.meter(mac, hosts[mac][0], rate, now, "quarantine")
        hold = self.mitig.start(mac, "quarantine", now, score)
        self.event("ddos", "QUARANTINE", short(mac), f"P={score:.2f} ({why}), meter {rate / 1e6:g} Mbit/s, hold {hold:g} s")

    def lift(self, mac, now, why, manual=False):
        st = self.mitig.end(mac, now)
        if mac in self.blocked:
            b = self.blocked.pop(mac)
            for fid in b.get("ids", [b["id"]]):
                self.onos.delete_flow(b["device"], fid)
        if mac in self.policed and self.policed[mac]["kind"] == "quarantine":
            self.unmeter(mac)
        self.monitor.reset(mac)
        kind = st["kind"] if st else "block"
        self.event("ddos", "UNBLOCK" if kind == "block" else "UNQUARANTINE", short(mac),
                   ("engineer: " if manual else "") + why)

    # Bandwidth control, 16 Nov fixed cap (police_mode fixed) -----------------
    def run_police_fixed(self, hosts, host_rate, flows, now):
        c = self.cfg
        limits = {m: l for m, l in self.limits.items()
                  if m in hosts and m not in self.blocked and self.policed.get(m, {}).get("kind", "fixed") == "fixed"}
        policed = {m: st for m, st in self.policed.items() if st["kind"] == "fixed"}
        start, stop = logic.police_actions(host_rate, limits, policed, now, c["hold"],
                                           c["police_release"], c["police_margin"])
        for mac in start:
            dev = hosts[mac][0]
            self.meter(mac, dev, self.limits[mac], now, "fixed")
            self.event("police", "METER", short(mac),
                       f"{host_rate[mac] / 1e6:.1f} Mbit/s > {self.limits[mac] / 1e6:.0f}, "
                       f"meter {self.policed[mac]['meter']} on {short(dev)}")
        for mac in stop:
            self.unmeter(mac)
            self.event("police", "RELEASE", short(mac), f"below {c['police_release']:.0%} of limit for {c['hold']} s")

    # Bandwidth control, proposal (police_mode adaptive) ------------------------
    def run_police_adaptive(self, hosts, host_rate, host_pps, util, paths, now):
        c = self.cfg
        cap, step, busy_at, margin = self.capacity * c["fair_cap"], c["aimd_step"] * 1e6, c["te_high"], c["police_margin"]
        # A host whose baseline has learnt its heavy rate no longer trips its threshold. So a host
        # above its max-min share of a busy link for tvc_max rounds in a row is a candidate as well.
        where = {}
        for mac in hosts:
            if mac in self.policed or mac in self.blocked or mac in self.mitig.active:
                self.share_tvc.pop(mac, None)
                continue
            where[mac] = link, u, share = logic.bottleneck_share(mac, paths, util, host_rate, cap)
            hot = link is not None and u >= busy_at and host_rate.get(mac, 0.0) > share * margin
            self.share_tvc[mac] = self.share_tvc.get(mac, 0) + 1 if hot else 0
        candidates = sorted(set(self.flagged) | {m for m, n in self.share_tvc.items() if n >= c["tvc_max"]})
        self.no_meter_said &= set(candidates)
        for mac in candidates:
            if mac not in where:
                continue
            link, u, share = where[mac]
            demand = host_rate.get(mac, 0.0)
            if link is not None and u >= busy_at and demand > share * margin:
                rate = max(share, demand / 2)
                self.meter(mac, hosts[mac][0], rate, now, "bw", link)
                self.share_tvc[mac] = 0
                self.event("police", "METER", short(mac),
                           f"{demand / 1e6:.1f} Mbit/s, {lname(link)} at {u:.0%}, "
                           f"fair share {share / 1e6:.1f}, meter {rate / 1e6:.1f} Mbit/s")
            elif mac not in self.no_meter_said:
                self.no_meter_said.add(mac)
                why = (f"busiest link {lname(link)} at {u:.0%}" if link is None or u < busy_at
                       else f"within its fair share {share / 1e6:.1f} of {lname(link)}")
                self.event("police", "NO_METER", short(mac), f"{demand / 1e6:.1f} Mbit/s, {why}")
            if "ddos" not in self.features and mac in self.flagged:   # no stage 2: this is the verdict
                self.monitor.normal(mac, demand, host_pps.get(mac, 0.0))
        for mac, st in list(self.policed.items()):
            if st["kind"] != "bw" or st["since"] == now:      # AIMD starts the round after the meter
                continue
            link, u, share = logic.bottleneck_share(mac, paths, util, host_rate, cap)
            if link is None:
                link, u, share = st["link"], util.get(st["link"], 0.0), 0.0
            demand = host_rate.get(mac, 0.0)
            new = logic.aimd(st["rate"], share, u >= busy_at, step)
            if new > demand:
                st["above"] = st["above"] or now
                if now - st["above"] >= c["hold"]:
                    self.unmeter(mac)
                    self.event("police", "RELEASE", short(mac),
                               f"meter above demand {demand / 1e6:.1f} Mbit/s for {c['hold']} s")
                    continue
                if st["rate"] > demand:          # meter already above demand: it drops nothing
                    continue
            else:
                st["above"] = None
            if abs(new - st["rate"]) >= 1e3:
                if new < st["rate"]:
                    self.event("police", "DECREASE", short(mac),
                               f"{lname(link)} at {u:.0%}: {st['rate'] / 1e6:.1f} -> {new / 1e6:.1f} Mbit/s "
                               f"(share {share / 1e6:.1f})")
                self.set_meter(mac, new)
                st["link"] = link

    # Traffic management: link failure ------------------------------------------
    def run_linkfail(self, graph, hosts, util, now):
        prev, self.prev_graph = self.prev_graph, {a: dict(nb) for a, nb in graph.items()}
        if prev is None:
            return
        gone, back = logic.link_changes(prev, graph)
        for l in sorted(back & self.dead):
            self.event("te", "LINK_UP", lname(l))
        self.dead -= back
        down = set()
        for l in sorted(gone):
            # Either end's port: ONOS drops a link when the first of its two ports goes down,
            # and the quick link check can see that before the other port reports down.
            back_port = prev.get(l[1], {}).get(l[0])
            if self.port_down(l[0], prev[l[0]][l[1]]) or (back_port is not None and self.port_down(l[1], back_port)):
                down.add(l)
                self.event("te", "LINK_DOWN", lname(l))
            else:
                self.event("te", "LINK_LOST", lname(l), "LLDP lost but port up: congestion, not a failure")
        self.dead |= down
        if not down:
            return
        stranded = logic.stranded_pairs(self.last_live, down, prev)
        stranded |= {p for p, st in self.moved.items() if logic.uses_link(st["path"], down)}
        for pair, path, worst in logic.repath_targets(stranded, graph, hosts, util, self.last_pairs, self.capacity):
            old = self.moved.pop(pair, None)
            rules = logic.path_rules(pair[0], pair[1], path, graph, hosts[pair[1]][1], PRIO_TE)
            ids = self.onos.add_flows(rules)
            keep = {(r["deviceId"], r["flowId"]) for r in ids}
            for r in (old or {}).get("ids", []):
                if (r["deviceId"], r["flowId"]) not in keep:
                    self.onos.delete_flow(r["deviceId"], r["flowId"])
            dead = sorted(down)
            self.moved[pair] = {"link": dead[0], "path": path, "ids": ids, "calm": None, "down": dead}
            self.event("te", "REPATH", f"{short(pair[0])}>{short(pair[1])}",
                       f"{lname(dead[0])} down: -> {'-'.join(map(short, path))} (max {worst:.0%})")

    def port_down(self, device, port):
        try:
            ports = self.onos.get(f"/devices/{device}/ports").get("ports", [])
        except OnosError:
            return False
        return any(str(p.get("port")) == str(port) and not p.get("isEnabled", True) for p in ports)

    # Traffic management: congestion ---------------------------------------------
    def run_te(self, graph, hosts, util, live, now):
        c = self.cfg
        links = logic.links_of(graph)
        for pair, old, new, link, worst in logic.choose_reroutes(util, live, graph, hosts, self.moved, c["te_high"],
                                                                       self.capacity, c["max_moves"], c["elephant"]):
            rules = logic.path_rules(pair[0], pair[1], new, graph, hosts[pair[1]][1], PRIO_TE)
            ids = self.onos.add_flows(rules)
            self.moved[pair] = {"link": link, "path": new, "ids": ids, "calm": None, "down": None}
            self.event("te", "REROUTE", f"{short(pair[0])}>{short(pair[1])}",
                       f"{lname(link)} at {util[link]:.0%}: "
                       f"{'-'.join(map(short, old))} -> {'-'.join(map(short, new))} (max {worst:.0%})")
        for pair, st in list(self.moved.items()):
            path_links = set(zip(st["path"], st["path"][1:]))
            if (st.get("down") and not any(tuple(l) in links for l in st["down"])) or \
                    st["link"] not in links or not path_links <= links:
                st["calm"] = None          # its link is dead or not in the topology: stay pinned
                continue
            rate = max((f["rate"] for f in live if (f["src"], f["dst"]) == pair and f["prio"] == PRIO_TE), default=0)
            ended = rate < FLOW_ENDED * self.capacity
            fits = util.get(st["link"], 0) + rate / self.capacity < c["te_low"]
            if ended or fits:
                st["calm"] = st["calm"] or now
                if now - st["calm"] >= c["hold"]:
                    for r in st["ids"]:
                        self.onos.delete_flow(r["deviceId"], r["flowId"])
                    del self.moved[pair]
                    self.event("te", "RESTORE", f"{short(pair[0])}>{short(pair[1])}",
                               "flow ended" if ended else f"{lname(st['link'])} has room")
            else:
                st["calm"] = None

    # Engineer overrides from the dashboard --------------------------------------
    def read_commands(self, now):
        path = f"{self.outdir}/commands.jsonl"
        if not os.path.exists(path):
            return
        with open(path) as f:
            f.seek(self.cmd_pos)
            lines = f.readlines()
            self.cmd_pos = f.tell()
        for line in lines:
            try:
                cmd = json.loads(line)
                mac = fattree.host_mac(int(str(cmd["host"]).lstrip("h")))
            except (ValueError, KeyError, TypeError):
                continue
            what = cmd.get("cmd")
            if what == "trust":
                self.mitig.trusted.add(mac)
            elif what == "untrust":
                self.mitig.trusted.discard(mac)
            elif what != "unblock":
                continue
            self.event("ddos", "OVERRIDE", short(mac), what)
            if what in ("unblock", "trust") and (mac in self.mitig.active or mac in self.blocked):
                self.lift(mac, now, what, manual=True)

    # Loop ---------------------------------------------------------------
    def status(self, mac):
        if mac in self.blocked:
            return "blocked"
        if mac in self.policed:
            return {"quarantine": "quarantined"}.get(self.policed[mac]["kind"], "metered")
        if mac in self.mitig.trusted:
            return "trusted"
        return "normal"

    def record(self, now, pairs):
        ent, top = detect.dst_entropy(pairs)
        for mac, x in sorted(self.feats.items()):
            mine = {d: r for (s, d), r in pairs.items() if s == mac and r >= detect.ACTIVE_BPS}
            main = max(mine, key=mine.get) if mine else None
            self.feat_w.writerow([round(now, 2), short(mac), *x, self.monitor.tvc.get(mac, 0),
                                  round(self.monitor.bps.threshold(mac) / 1e6, 3),
                                  round(self.monitor.pps.threshold(mac), 1), self.status(mac), ent,
                                  int(main is not None and main == top)])
        self.feat_f.flush()

    def write_state(self, hosts_at, util, host_rate, host_pps):
        hosts = {}
        for m, r in host_rate.items():
            score = self.scores.get(m)
            hosts[short(m)] = {"mbps": round(r / 1e6, 2), "pps": round(host_pps.get(m, 0)),
                               "thr_mbps": round(self.monitor.bps.threshold(m) / 1e6, 2),
                               "thr_pps": round(self.monitor.pps.threshold(m)),
                               "tvc": self.monitor.tvc.get(m, 0), "status": self.status(m),
                               "score": score[0] if score else None,
                               "why": [f"{n}={v:g}" for n, v, _ in score[1]] if score else [],
                               "meter_mbps": round(self.policed[m]["rate"] / 1e6, 2) if m in self.policed else None}
        state = {"time": time.time(), "features": sorted(self.features), "model": self.model_desc,
                 "modes": {"police": self.cfg["police_mode"], "detect": self.cfg["detect_mode"]},
                 "links": {lname((a, b)): round(u, 3) for (a, b), u in util.items()},
                 "host_at": {short(m): short(loc[0]) for m, loc in hosts_at.items()},
                 "hosts": hosts,
                 "moved": [f"{short(p[0])}>{short(p[1])}" for p in self.moved],
                 "policed": [short(m) for m in self.policed],
                 "blocked": [short(m) for m in self.blocked],
                 "quarantined": [short(m) for m, st in self.policed.items() if st["kind"] == "quarantine"],
                 "trusted": [short(m) for m in self.mitig.trusted],
                 "events": self.recent}
        tmp = f"{self.outdir}/state.json.tmp"
        with open(tmp, "w") as f:
            json.dump(state, f)
        os.replace(tmp, f"{self.outdir}/state.json")

    def step(self):
        now = time.time()
        c = self.cfg
        graph, hosts, util, host_rate, host_pps, flows = self.snapshot()
        live = self.live_flows(flows)
        pairs = detect.pair_rates(live)
        if self.log_w:
            self.read_commands(now)
        if "te" in self.features:
            self.run_linkfail(graph, hosts, util, now)
        adaptive = ("police" in self.features and c["police_mode"] == "adaptive") or \
                   ("ddos" in self.features and c["detect_mode"] == "model") or "record" in self.features
        if adaptive:
            frozen = set(self.mitig.active) | set(self.blocked)
            self.flagged = self.monitor.observe(host_rate, host_pps, frozen=frozen)
            self.feats = detect.host_features(
                host_rate, host_pps, pairs, {m: self.monitor.bps.mean(m) for m in host_rate},
                {m: self.monitor.over_rounds(m) * c["poll"] for m in host_rate}, c["thr_floor"] * 1e6)
        if "ddos" in self.features:
            if c["detect_mode"] == "model":
                self.run_ddos_model(hosts, host_rate, host_pps, now)
            else:
                self.run_ddos_rule(hosts, host_rate, host_pps, now)
        if "police" in self.features:
            if c["police_mode"] == "adaptive":
                self.run_police_adaptive(hosts, host_rate, host_pps, util, logic.pair_paths(live, hosts, graph), now)
            else:
                self.run_police_fixed(hosts, host_rate, flows, now)
        if self.policed:
            self.sync_clones(flows)
        if "te" in self.features:
            self.run_te(graph, hosts, util, live, now)
        if self.feat_w and adaptive:
            self.record(now, pairs)
        self.last_live, self.last_pairs, self.last_hosts, self.last_util = live, pairs, hosts, util
        self.write_util(now, util)
        self.write_state(hosts, util, host_rate, host_pps)

    def write_util(self, now, util):
        """util.csv: one row per round and busy fabric link (>= 1 %), for link-load results."""
        if self.util_w is None:
            return
        for link, u in sorted(util.items()):
            if u >= 0.01:
                self.util_w.writerow([round(now, 2), lname(link), round(u, 3)])
        self.util_f.flush()

    def watch_links(self):
        """Between rounds: re-read the topology only. A link whose port went down is repathed
        now, instead of at the next round up to `poll` s later. Pinned rules would point
        into the dead link until then, which is what made TC8 worse with the app (25 Nov)."""
        graph = self.read_graph()
        if self.prev_graph is not None and graph != self.prev_graph:
            self.run_linkfail(graph, self.last_hosts, self.last_util, time.time())

    def run(self):
        for comp, prop in [("org.onosproject.provider.of.device.impl.OpenFlowDeviceProvider", "portStatsPollFrequency"),
                           ("org.onosproject.provider.of.flow.impl.OpenFlowRuleProvider", "flowPollFrequency")]:
            self.onos.set_component(comp, {prop: self.cfg["poll"]})
        self.event("app", "START", ",".join(sorted(self.features)),
                   f"poll {self.cfg['poll']} s, police {self.cfg['police_mode']}, detect {self.model_desc}")
        # loop.csv: one line per round, step time and rules installed so far (TC12 scale metrics)
        loop_f = open(f"{self.outdir}/loop.csv", "a", buffering=1)
        watch = self.cfg["link_watch"] if "te" in self.features else 0
        while True:
            t = time.time()
            try:
                self.step()
            except (OnosError, OSError, KeyError) as e:   # keep the loop alive across ONOS hiccups
                print("step failed:", e, file=sys.stderr, flush=True)
            loop_f.write(f"{t:.2f},{(time.time() - t) * 1000:.1f},{self.onos.rules_added}\n")
            next_round = max(t + self.cfg["poll"], time.time() + 0.2)
            while watch and time.time() + watch < next_round:     # quick link checks until the next round
                time.sleep(watch)
                try:
                    self.watch_links()
                except (OnosError, OSError, KeyError) as e:
                    print("link check failed:", e, file=sys.stderr, flush=True)
            time.sleep(max(0.0, next_round - time.time()))

    def cleanup(self):
        for f in self.onos.own_flows():
            self.onos.delete_flow(f["deviceId"], f["id"])
        for m in self.onos.get("/meters").get("meters", []):
            if m.get("appId") == self.onos.app_id:
                self.onos.delete_meter(m["deviceId"], m["id"])


def main():
    ap = config.parser("ONOS adaptive traffic control app")
    ap.add_argument("--features", default="te,police,ddos")
    ap.add_argument("--out", default="results/runs/live")
    ap.add_argument("--cleanup", action="store_true")
    cfg, a = config.resolve(ap=ap)
    app = App(set(a.features.split(",")), a.out, cfg, logging=not a.cleanup)
    if a.cleanup:
        app.cleanup()
        return
    signal.signal(signal.SIGTERM, lambda *_: (app.cleanup(), sys.exit(0)))
    try:
        app.run()
    except KeyboardInterrupt:
        app.cleanup()


if __name__ == "__main__":
    main()
