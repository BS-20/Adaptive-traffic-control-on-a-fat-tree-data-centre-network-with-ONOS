# DCN Project Task 2: Team Guide

**Adaptive traffic control on a fat-tree data-centre network, with ONOS**

Group: Abeer Ansari, Bareera Junaid Shaikh, Azyan Ahmed
Written 18 Nov 2026. Code folder: `task2/` (share it as a zip or repo).

Read this whole guide once. Any of us can be picked to present or answer viva questions, so everyone must be able to explain every section.

---

## 0. Status at a glance

| Item | Status on 18 Nov |
|---|---|
| Fat-tree topology (20 switches, 32 hosts) in Mininet, seen by ONOS | Done. ONOS sees 20/20 devices, 64/64 links, 32/32 hosts, pingall 0 % loss |
| Controller app with 3 features (congestion, bandwidth, DDoS) | Done (`app.py`, `logic.py`) |
| Single-feature tests: congestion, bandwidth | Ran once on 16 Nov. Numbers in section 7 and 8 |
| Single-feature test: DDoS | Ran once as a smoke test on 16 Nov. Numbers in section 10 |
| Combined tests (TC3, TC5, TC6, TC7) | Code applied to `task2/` on 18 Nov, 62 tests pass. TC6 ran live once (`results/runs/smoke_combo_2026-11-18/`). TC3, TC5, TC7 not run yet |
| 3 repeats of every test for mean and spread | Not run |
| Slides | Not started |

### Dates (from the Canvas announcement of 17 Nov)

| Date | What |
|---|---|
| **Mon 30 Nov** | Submit everything: Mininet/SDN Python files and slides. Viva slots are booked from this |
| Tue 1 Dec to Thu 3 Dec | Viva (one slot for the group) |
| Fri 4 Dec | Class presentation |

---

## 1. What is graded and what it means for us

From the Task 2 announcement:

| Weight | Area | What the instructor wants | How we meet it |
|---|---|---|---|
| 20 % | Network topology | "as close as possible as commercial data networks", researched and cited. "You can't make any random topology" | k=4 fat-tree (Al-Fares 2008). Same Clos family as Google Jupiter and Facebook's data-centre fabric. Section 4 |
| 30 % | SDN topic research | WHAT, WHY and HOW of the topic. Good papers are the core of the slides and the viva | Three problems, each tied to a paper: Hedera (congestion), meter-based QoS (bandwidth), flow-statistics DDoS detection. Section 15 |
| 30 % | Results and analysis | "reproduce the similar results as paper/research work", using performance parameters from the course | Before/after runs with throughput, loss, latency, Jain fairness, detection time, false positives. Section 15 maps each test to its paper |
| 20 % | Presentation | Slides plus live demo. Any member can be picked | Section 16 |

The handout also says pingall or a bare topology earns nothing. The demo must show the controller **observe, decide, act**.

---

## 2. The big picture

```
Mininet fat-tree (32 hosts, 20 OVS switches, OpenFlow 1.3)
        |  OpenFlow
        v
ONOS 2.7 controller (reactive forwarding app "fwd" = our baseline)
        |  REST API every 2 s: /links /hosts /statistics/ports /flows
        v
Our app: app.py (observe + act) and logic.py (decide)
   Feature 1  congestion  -> reroute heavy flows       (flow rules, priority 40000)
   Feature 2  bandwidth   -> OpenFlow meter on a host  (meter + rule, priority 45000)
   Feature 3  DDoS        -> drop rule at the attacker (drop rule,   priority 50000)
        |
        v
experiment.py runs the same traffic twice (app off, then app on)
measure.py + analyse.py turn raw iperf/ping logs into tables and plots
```

**One sentence for the viva:** ONOS forwards traffic but never looks at load. Our app reads switch counters every 2 seconds, decides if there is congestion, a greedy host or a flood, and pushes flow rules or meters back through ONOS.

### Why three priorities

OpenFlow picks the highest-priority rule that matches. ONOS's own forwarding rules use priority 10. Ours sit above it, and the more drastic the action, the higher the priority:

| Rule | Priority | Wins over |
|---|---|---|
| ONOS reactive forwarding | 10 | nothing |
| Reroute (te) | 40000 | ONOS path |
| Meter (police) | 45000 | reroute at the first hop |
| Block (ddos) | 50000 | everything. A blocked host's packets die at its own edge port |

```python
# app.py line 24
PRIO_TE, PRIO_POLICE, PRIO_BLOCK = 40000, 45000, 50000   # ONOS forwarding uses 10
```

---

## 3. Setup

### 3.1 Azyan's machine (already working)

Azyan runs Mininet inside a Docker image called `mininet-studio`, and ONOS in another container. `run.sh` hides the Docker command.

```bash
docker start onos
```

```bash
cd "task2" && ./run.sh bringup
```

You do **not** need Mininet Studio. It is Azyan's GUI tool. Everything in this guide runs with plain Mininet.

### 3.2 Your machine: Ubuntu 22.04 or 24.04 (native or in a VM)

Mininet needs a Linux kernel with Open vSwitch. WSL2 on Windows usually lacks the OVS kernel module, so Windows users should use VirtualBox with an Ubuntu VM. Give the VM at least 4 GB RAM (6 GB is better) and 2 CPUs. ONOS alone uses about 1.5 GB.

**Step 1. Install Mininet, OVS, iperf, Docker, Python tools.**

```bash
sudo apt update && sudo apt install -y mininet openvswitch-switch iperf iputils-ping python3-pytest python3-matplotlib docker.io curl
```

If `apt install mininet` fails, install from source instead:

```bash
git clone https://github.com/mininet/mininet && sudo PYTHON=python3 mininet/util/install.sh -nv
```

**Step 2. Let your user run Docker, then log out and back in.**

```bash
sudo usermod -aG docker $USER
```

**Step 3. Start ONOS 2.7 with the same apps we use.** First time only:

```bash
docker run -d --name onos -p 8181:8181 -p 6653:6653 -p 8101:8101 -e ONOS_APPS=drivers,openflow,fwd,gui2 onosproject/onos:2.7.0
```

Every later boot:

```bash
docker start onos
```

**Step 4. Check ONOS answers.** Wait about 60 s after start. It should print `200`.

```bash
curl -s -o /dev/null -w "%{http_code}\n" -u onos:rocks http://127.0.0.1:8181/onos/v1/devices
```

GUI: open http://127.0.0.1:8181/onos/ui and log in with `onos` / `rocks`.

**Step 5. Run our scripts without `run.sh`.** `run.sh` needs the `mininet-studio` image, which you do not have. Call the scripts with sudo from inside `task2/` instead:

```bash
sudo mn -c && sudo python3 -u bringup.py
```

```bash
sudo python3 -u experiment.py --scenario te --tag te_yourname
```

```bash
sudo chown -R $USER results
```

The offline tests and plots need no sudo and no ONOS:

```bash
python3 -m pytest -q test_logic.py
```

```bash
python3 analyse.py results/runs/te_yourname
```

Apple Silicon Macs: the ONOS image is built for x86. Under emulation it may be too slow or may not start. If so, use Azyan's machine for live runs.

### 3.3 No Linux at all

You can still do your share. Read the code, run `python3 -m pytest -q test_logic.py` and, once section 13 is applied, `python3 budget.py` (any Python 3), open the result folders Azyan shares, and build slides from `summary.md` and `plots/`.

---

## 4. Step 0: the topology

### WHAT

A k=4 fat-tree with 4 hosts per edge switch.

```
                 c1      c2      c3      c4          core (4)
               /    \  /    \  /    \  /    \
   pod 1:  a1  a2   pod 2: a3 a4   pod 3: a5 a6   pod 4: a7 a8     aggregation (8)
           e1  e2          e3 e4          e5 e6          e7 e8     edge (8)
         h1-4 h5-8      h9-12 h13-16   h17-20 h21-24  h25-28 h29-32
         \______ clients h1-h24 (pods 1-3) ______/    servers h25-h32 (pod 4)
```

| Property | Value |
|---|---|
| Switches | 20 (4 core, 8 aggregation, 8 edge), OVS, OpenFlow 1.3 |
| Hosts | 32. h1-h24 clients, h25-h32 servers. IPs 10.0.0.1-32 |
| Host links | 100 Mbit/s, 1 ms |
| Fabric links (switch to switch) | 10 Mbit/s, 2 ms |
| Paths between two pods | 4 equal-cost paths |
| Edge oversubscription | 20:1 (4 x 100 Mbit/s hosts over 2 x 10 Mbit/s uplinks) |

### WHY this topology

1. **It is what real data centres use.** Al-Fares et al. (SIGCOMM 2008) proposed the fat-tree built from cheap identical switches. Google's Jupiter network (Singh et al., SIGCOMM 2015) and Facebook's data-centre fabric (Andreyev, 2014) are multi-stage Clos networks of the same family. This answers "it has to replicate practical network".
2. **It has path diversity.** 4 equal-cost paths between pods means rerouting has somewhere to go. A tree or a single switch would make our congestion feature pointless.
3. **The congestion paper uses it.** Hedera (NSDI 2010) solved the same rerouting problem on a fat-tree, so our results can be compared with theirs.

### Why 10 Mbit/s fabric and 20:1

Real fabrics run 10-100 Gbit/s with oversubscription around 1:1 to a few to one. A laptop cannot push gigabits through 52 emulated links. So we scaled link speeds down and made the edge tight on purpose, so a few iperf flows create real congestion. Say this openly in the viva. The scaled ratios are printed by:

```bash
python3 fattree.py --summary
```

### HOW (code)

The topology is built from a pure description, so it is testable without Mininet. `fattree.py`:

```python
def plan(cfg=None):
    """Pure description of the topology: (switches, hosts, links). No Mininet import."""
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


class FatTree(Topo):
    def build(self, cfg=None):
        switches, hosts, links = plan(cfg)
        for name, d in switches:
            self.addSwitch(name, dpid=d, protocols="OpenFlow13")
        for name, ip, mac, _ in hosts:
            self.addHost(name, ip=ip + "/24", mac=mac)
        for a, b, kind in links:
            self.addLink(a, b, **link_params(kind, cfg))   # TCLink: bw, delay per link kind


def start_net(cfg):
    """Mininet net for cfg with the external controller."""
    net = Mininet(topo=FatTree(cfg=cfg), switch=partial(OVSSwitch, datapath="kernel"),
                  link=TCLink, controller=None, autoSetMacs=False)
    net.addController("c0", controller=RemoteController, ip=cfg["controller_ip"], port=cfg["controller_port"])
    return net
```

### Run it and what to screenshot

```bash
./run.sh bringup
```

Expected (16 Nov, `results/bringup.txt`): start-up 4 s, ONOS sees 20/20 devices, 64/64 links (32 cables, each counted both ways), 32/32 hosts, pingall 0 % loss. Screenshot the ONOS GUI topology view for the topology slide. `onos-netcfg.json` lays the switches out as layers in the GUI.

---

## 5. The controller app: how observe, decide, act works

### Observe: turning counters into rates

Every 2 s the app calls four ONOS REST endpoints. Switch counters are cumulative byte and packet totals, so a rate needs two readings: rate = (bytes now - bytes before) / (time now - time before). `RateWindow` in `logic.py` keeps a few readings and measures over 6 s of switch time, because counters update in 1 s steps and a shorter window is noisy.

```python
# app.py, snapshot() (shortened)
for l in o.get("/links")["links"]:                       # topology graph: who connects to whom on which port
    graph[l["src"]["device"]][l["dst"]["device"]] = str(l["src"]["port"])
hosts = {h["mac"].lower(): (h["locations"][0]["elementId"], str(h["locations"][0]["port"]))
         for h in o.get("/hosts")["hosts"] if h["locations"]}   # host MAC -> (edge switch, port)
for d in o.get("/statistics/ports")["statistics"]:      # per-port byte/packet counters
    for p in d["ports"]:
        key = (d["device"], str(p["port"]))
        self.port_win.update(key, p.get("durationSec", 0),
                             (p["bytesSent"], p["bytesReceived"], p["packetsReceived"]))
        r = self.port_win.rate(key) or (0.0, 0.0, 0.0)
        port_rate[key], port_rx[key], port_pps[key] = r[0] * 8, r[1] * 8, r[2]
util = {(a, b): port_rate.get((a, port), 0) / self.capacity          # link utilisation 0..1
        for a, nb in graph.items() for b, port in nb.items()}
host_rate = {m: port_rx.get(loc, 0) for m, loc in hosts.items()}      # bit/s each host sends
host_pps = {m: port_pps.get(loc, 0) for m, loc in hosts.items()}      # packets/s each host sends
# /flows gives per-rule byte counters -> per-flow rates (used by rerouting)
```

### Decide and act: one loop, three features

```python
# app.py
def step(self):
    now = time.time()
    graph, hosts, util, host_rate, host_pps, flows = self.snapshot()   # OBSERVE
    if "ddos" in self.features:
        self.run_ddos(hosts, host_rate, host_pps, now)                 # DECIDE + ACT
    if "police" in self.features:
        self.run_police(hosts, host_rate, flows, now)
    if "te" in self.features:
        self.run_te(graph, hosts, util, flows, now)
    self.write_state(util, host_rate, host_pps)                        # state.json for the dashboard
```

The order matters. DDoS runs first, so a flood is blocked before the bandwidth feature tries to meter it or the congestion feature tries to reroute it. Every action is logged to `events.csv` with its reason, for example `BLOCK h9 4510 pkt/s avg 106 B at e3 port 3`. That log line is the proof of "observe, decide, act" in the demo.

Every action is undone when the problem goes away (after `hold` = 10 s of calm). Rules do not pile up forever.

All thresholds live in `config.py`. Every one can be changed with a flag, for example `--te-high 0.7`.

---

## 6. The test plan

We test each feature alone, then combinations, in the order we will present them:

| Test | Scenario key | Features on | What it proves |
|---|---|---|---|
| TC0 | `bringup` | none | Topology works and ONOS sees all of it |
| TC1 | `te` | congestion | Rerouting removes loss caused by bad path choices |
| TC2 | `police` | bandwidth | Meters stop one greedy host from starving others |
| TC3 | `te+police` | congestion + bandwidth | The two features cooperate and do not undo each other |
| TC4 | `ddos` | DDoS | A distributed small-packet flood is detected and blocked, with no false positive |
| TC5 | `ddos+te` | DDoS + congestion | Blocking fixes an attack that rerouting alone cannot |
| TC6 | `ddos+police` | DDoS + bandwidth | The right tool for each offender: flooders blocked, heavy user metered |
| TC7 | `ddos+te+police` | all three | Everything on at once, the final system |

### How every test runs

`experiment.py` runs each scenario in two phases with **identical traffic**:

1. **before**: app off. Only ONOS reactive forwarding. This is the baseline.
2. **after**: app on with that scenario's features.

Each phase sends traffic for 40 s and measures from second 15 (`settle`), so start-up effects are left out. A probe `ping` runs alongside to measure latency. Results never overwrite old ones: every run goes to `results/runs/<tag>/`.

All traffic is UDP from `iperf`. UDP keeps the offered load fixed, so congestion shows up as **packet loss** we can measure. TCP would slow itself down and hide the problem inside lower throughput.

### Who sends what (host map)

| Role | Hosts | Edge switch |
|---|---|---|
| te flows (6 x 4 Mbit/s) | h1>h25, h2>h26, h3>h29, h4>h30, h9>h27, h10>h31 | e1, e3 to e7, e8 |
| te probe ping | h5>h28 | e2 to e7 |
| police greedy host (30 Mbit/s) | h5>h27 | e2 to e7 |
| police normal hosts (3 Mbit/s each) | h6>h28, h7>h31 | e2 to e7, e8 |
| police probe ping | h8>h32 | e2 to e8 |
| ddos legit clients (2 Mbit/s each) | h17>h25, h18>h25 | e5 to e7 |
| ddos heavy legit user (30 Mbit/s, big packets) | h21>h22 | inside e6 |
| ddos flooders (4 Mbit/s each, 64 B packets, start at 10 s) | h11>h25, h15>h25 | e3 and e4 to e7 |
| ddos probe ping (victim response time) | h19>h25 | e5 to e7 |

The DDoS hosts above are **new** (section 13). On 16 Nov the smoke run used h1, h2 as legit clients and h9, h10 as flooders. Those collide with the te senders, so the combined tests could not run. No host sends traffic for two features at once, so every action in a combined run can be traced to one feature.

### Measured metrics (`measure.py`)

| Metric | Meaning | Course topic |
|---|---|---|
| `goodput_total` | Sum of received rate of the measured flows, Mbit/s | Throughput |
| `loss_mean` | Mean UDP loss over measured flows, % | Packet loss |
| `jain` | Jain fairness index, 1 = equal shares | Fairness |
| `worst_goodput` | Goodput of the worst flow | Starvation |
| `ping_ms`, `ping_loss` | Probe RTT and loss | Latency, queueing delay |
| `flood_goodput` | Flood traffic that reached the victim | Attack impact |
| `detect_s` | Seconds from flood start to first BLOCK | Detection time |
| `blocked`, `false_pos` | Flooders blocked, innocent hosts blocked | Detection accuracy |
| `actions` | REROUTE + METER + BLOCK events | Controller overhead |

Jain index for n flows with rates x1..xn: J = (x1 + ... + xn)² / (n · (x1² + ... + xn²)). It is 1 when all are equal and 1/n when one flow takes everything.

---

## 7. TC1: Congestion (traffic engineering)

### WHAT

Six 4 Mbit/s flows cross the core from pods 1 and 2 to the server pod. ONOS picks one of the 4 equal-cost paths per flow when the flow starts and **never moves it**. If two or three flows land on the same 10 Mbit/s link, that link overflows and drops packets, while other paths sit idle.

### WHY

This is the exact problem Hedera (Al-Fares et al., NSDI 2010) attacked: static hashing (ECMP) puts large "elephant" flows on the same link. Hedera's abstract reports bisection bandwidth up to 113 % better than static load balancing and within a few percent of optimal (check the exact figures in the paper before putting them on a slide). Our test reproduces the shape of that result: same traffic, dynamic placement, higher throughput and lower loss.

### HOW (decision)

1. Find links at or above 80 % utilisation (`te_high`), worst first.
2. On each, take the heaviest flow above 10 % of link capacity. Hedera's elephant threshold is also 10 %. Small flows are not worth moving.
3. Remove that flow's load from its current path, then search the equal-length paths for the one whose busiest link stays lowest (a bottleneck shortest-path search, `best_path`).
4. Move it only if the new path stays below 80 % and is better. At most 2 moves per round, one per congested link, so the network does not oscillate.
5. Undo the move when the flow ends or the old link has room again (below 50 %, `te_low`) for 10 s.

```python
# logic.py
def choose_reroutes(util, flows, graph, hosts, moved, high, capacity, max_moves=2, elephant=0.1):
    by_pair = defaultdict(dict)
    rate = defaultdict(float)
    for f in flows:
        key = (f["src"], f["dst"])
        by_pair[key][f["device"]] = f["port"]
        rate[key] = max(rate[key], f["rate"])
    planned_util = dict(util)
    out, taken = [], set(moved)
    for link in sorted((l for l, u in util.items() if u >= high), key=lambda l: -util[l]):
        a, b = link
        candidates = [k for k, devs in by_pair.items()
                      if devs.get(a) == graph.get(a, {}).get(b) and k not in taken
                      and rate[k] >= elephant * capacity]
        for key in sorted(candidates, key=lambda k: -rate[k]):
            if len(out) >= max_moves:
                return out
            if key[0] not in hosts or key[1] not in hosts:
                continue
            s, d = hosts[key[0]][0], hosts[key[1]][0]
            old = path_of(s, d, by_pair[key], graph)
            if not old:
                continue
            frac = rate[key] / capacity
            # Take this flow's load off its current path before costing alternatives.
            trial = dict(planned_util)
            for x, y in zip(old, old[1:]):
                trial[(x, y)] = max(0.0, trial.get((x, y), 0) - frac)
            new, worst = best_path(s, d, graph, trial, frac, max_hops=len(old) - 1)
            if not new or new == old or worst >= high:
                continue
            for x, y in zip(new, new[1:]):
                trial[(x, y)] = trial.get((x, y), 0) + frac
            planned_util = trial
            taken.add(key)
            out.append((key, old, new, link, worst))
            break                      # one move per congested link per round
    return out
```

### HOW (action)

The move is a set of OpenFlow rules, one per switch on the new path, matching the MAC pair at priority 40000:

```python
# app.py, run_te()
for pair, old, new, link, worst in logic.choose_reroutes(util, live, graph, hosts, self.moved, c["te_high"],
                                                          self.capacity, c["max_moves"], c["elephant"]):
    rules = logic.path_rules(pair[0], pair[1], new, graph, hosts[pair[1]][1], PRIO_TE)
    ids = self.onos.add_flows(rules)
    self.moved[pair] = {"link": link, "path": new, "ids": ids, "calm": None}
    self.event("te", "REROUTE", ...)

# logic.py
def path_rules(src, dst, path, graph, host_port, priority, meter=None):
    """OpenFlow rules that pin one MAC pair to `path`, ending at the host port."""
    rules = []
    for i, dev in enumerate(path):
        port = graph[dev][path[i + 1]] if i + 1 < len(path) else host_port
        rules.append(flow_rule(dev, priority, [("ETH_SRC", src), ("ETH_DST", dst)], port,
                               meter=meter if i == 0 else None))
    return rules
```

### Run

```bash
./run.sh experiment --scenario te --tag tc1
```

### Expected and pass criteria

- `events.csv` in `te_after/` shows at least one `REROUTE` line naming a link above 80 %.
- `loss_mean` after is lower than before. `goodput_total` after is higher.
- No flapping: the same flow is not rerouted and restored again and again.

### Result so far (16 Nov, 1 run)

| | App off | App on |
|---|---|---|
| Total goodput (24 Mbit/s offered) | 17.29 Mbit/s | 25.24 Mbit/s |
| Mean loss | 33.5 % | 0 % |

One run only. The app moved h9>h27 and h10>h31, and h1, h2 recovered too because they shared links into pod 4. One run cannot rule out a luckier ONOS path choice, which is why we need 3 repeats.

---

## 8. TC2: Bandwidth fairness (policing)

### WHAT

h5 sends 30 Mbit/s. h6 and h7 send 3 Mbit/s each. They share e2's 20 Mbit/s of uplinks, and h5 crowds the others out. The fix: cap any client above its 5 Mbit/s allowance with an OpenFlow meter on its edge switch.

### WHY

Rerouting cannot fix this, because the greedy host overloads its own edge uplinks whatever path it takes. It needs a rate limit at the source. OpenFlow 1.3 meters do this in the switch, at line rate. Deo, Chaudhary and Assaf (PeerJ Computer Science 2024) use OpenFlow meters driven by switch statistics to cut packet loss. That is the result shape we reproduce: lower loss and fairer shares for the well-behaved flows.

### HOW (decision)

```python
# logic.py
def police_actions(host_rate, limits, policed, now, hold, release_ratio, margin=1.10):
    start, stop = [], []
    for mac, limit in limits.items():
        r = host_rate.get(mac, 0.0)
        if mac not in policed:
            if r > limit * margin:        # 10 % margin against counter noise
                start.append(mac)
        else:
            st = policed[mac]
            if r < limit * release_ratio:  # below 70 % of the limit ...
                st["calm"] = st["calm"] or now
                if now - st["calm"] >= hold:   # ... for 10 s: release
                    stop.append(mac)
            else:
                st["calm"] = None
    return start, stop
```

The rate comes from the host's edge port **receive** counter. That counter sees packets before the meter drops them, so it measures what the host offers, not what the meter lets through. Otherwise the meter would release itself as soon as it worked.

### HOW (action)

```python
# app.py, run_police() (shortened)
for mac in start:
    dev = hosts[mac][0]
    meter = self.onos.add_meter(dev, kbps=int(self.limits[mac] / 1000))   # drop band at 5000 kbit/s
    self.policed[mac] = {"since": now, "calm": None, "device": dev, "meter": meter, "clones": {}}
    self.event("police", "METER", ...)
# Then, for every pair the policed host sends, copy the current forwarding rule at priority 45000
# and add the METER instruction. If the forwarding rule's output port changes (for example after a
# reroute), the metered copy is rebuilt with the new port.
```

### Run

```bash
./run.sh experiment --scenario police --tag tc2
```

### Expected and pass criteria

- `METER h5` appears in `events.csv`. h6 and h7 are never metered.
- h5's goodput after is close to 5 Mbit/s. Jain index after is close to 1 and well above before.

### Result so far (16 Nov, 1 run)

| | App off | App on |
|---|---|---|
| Jain fairness | 0.41 | 0.95 |
| h5 goodput | most of the link | 4.87 Mbit/s |
| Total goodput | 11.1 Mbit/s | 11.1 Mbit/s |

Total goodput did not change. Policing fixes **shares**, not total load. Probe RTT stayed near 600 ms because the probe still crossed a full 10 Mbit/s link with a 1000-packet queue. That is a queue-length effect, a good analysis point.

---

## 9. TC3: Congestion + bandwidth together

### WHAT

TC1 and TC2 traffic at the same time. Features `te,police`. Probe ping h8>h32.

### WHY

A real network has both problems at once. We must show the features do not fight. Two interactions are built in:

1. **Meter beats reroute at the first hop.** The metered rule (45000) outranks the reroute rule (40000) at the policed host's edge switch. The rerouting feature only looks at rules below 45000, so it never tries to move metered traffic by itself.
2. **A reroute updates the meter rule.** If a policed host's flow is rerouted, the forwarding port changes. `run_police` sees that and rebuilds the metered copy with the new port, so the meter and the new path agree.

### Capacity check first

Before trusting any result, check if the network **can** carry the traffic after every action. Section 13 has `budget.py` for this. For TC3 it prints:

```
te+police       down-e7 225%->100%  up-e2 180%->55%  up-e1 80%->80%   [OVER CAPACITY even after actions]
```

Into e7 (servers h25-h28) the offered load is 225 % of its two 10 Mbit/s downlinks. After metering h5 it is still 100 %. Rerouting cannot help, because every path into e7 ends on those same two links. **Expect some loss to remain on flows into e7.** That is not a bug. It shows SDN control can share capacity, not create it. Say this in the analysis.

Optional "fits" variant, so the demo can also show a clean fix (prints 70 % for e7 after actions):

```bash
./run.sh experiment --scenario te+police --te-rate 3 --police-flows h5:h27@30,h6:h30@3,h7:h31@3 --tag tc3_fit
```

### Run

```bash
./run.sh experiment --scenario te+police --tag tc3
```

### Pass criteria

- Both `REROUTE` and `METER h5` appear. No `METER` on te senders (they send 4 Mbit/s, under the 5.5 Mbit/s trigger).
- Per-flow table (`rep1/te+police_summary.csv`): h6 and h7 loss lower than before. te flows into e8 near 0 % loss.
- Status: **prediction only, not run yet.**

---

## 10. Choosing the DDoS type

We promised DDoS mitigation. We must say which DDoS, and why.

| Type | How it hurts | Can we emulate and measure it here? | Our detector catches it? |
|---|---|---|---|
| **UDP flood, small packets** (chosen) | Fills links and switch queues with packets | Yes, iperf with 64 B payload. iperf also measures what got through | Yes: high packets/s, small average size |
| TCP SYN flood | Fills the server's half-open connection table | Needs `hping3` (not in our image) and a TCP server | Yes in principle: SYN packets are about 60 B at a high rate |
| ICMP (ping) flood | Same as UDP flood | Yes (`ping -f`) | Yes |
| Amplification (DNS, NTP, memcached) | Small requests trigger huge replies to the victim | No real reflectors in Mininet | No: replies are big packets |
| Low-and-slow (Slowloris) | Holds connections open with tiny traffic | Needs an HTTP server | No: the rate is far below any threshold |
| HTTP flood (layer 7) | Valid-looking requests | Needs a web stack | No: needs application-layer inspection |

### Decision: distributed volumetric UDP flood

- **Two attackers on two different edge switches** (h11 on e3, h15 on e4) attack one server (h25). Two sources on two switches make it *distributed*, and the app must block each at its own edge.
- 64 B payload at 4 Mbit/s each. The 16 Nov smoke run measured about 4500 packets/s per attacker at about 106 B on the wire.
- It starts 10 s after legitimate traffic, so the plots show the attack arriving.
- **Why this type:** volumetric floods (UDP, SYN, ICMP) are the network-layer vectors that dominate public DDoS reports, for example Cloudflare's quarterly DDoS threat reports (cite the current one). The OpenFlow-statistics detection papers we cite (Braga 2010, Giotis 2014) target flooding attacks too. A switch-counter detector fits floods. It cannot see layer-7 attacks, and we say so.
- **The false-positive trap:** h21 sends 30 Mbit/s of *big* packets. That is more bits than an attacker, but few packets. A naive "too many bits" rule would block it. Ours must not.

### Safety note

Every packet stays inside Mininet on 10.0.0.0/24 on our own laptop. Nothing leaves the emulation. Never run the flood commands outside Mininet.

---

## 11. TC4: DDoS alone

### WHAT

Legit clients h17, h18 send 2 Mbit/s each to h25. At 10 s, h11 and h15 start flooding h25. h21 sends 30 Mbit/s of big packets to h22. Features `ddos`.

### HOW (decision)

```python
# logic.py
def flood_suspects(host_pps, host_rate, pps_limit, small_pkt_bytes, blocked):
    """Flags hosts that send many small packets per second.
    A flood shows as a high packet rate with a low average size. A large
    transfer at the same bit rate has few, big packets and is left alone."""
    out = []
    for mac, pps in host_pps.items():
        if mac in blocked or pps < pps_limit:              # 2000 pkt/s
            continue
        avg = host_rate.get(mac, 0.0) / 8 / pps if pps else 0
        if avg <= small_pkt_bytes:                          # 200 B
            out.append((mac, round(pps), round(avg)))
    return sorted(out, key=lambda x: -x[1])
```

h21 at 30 Mbit/s with 1470 B packets sends about 2500 packets/s at about 1500 B average. It passes the packet-rate test but fails the size test, so it is left alone.

### HOW (action)

A drop rule at the attacker's own edge port. An OpenFlow rule with no output instruction drops the packet. Matching the input port too means a spoofed source MAC from another port cannot get someone else blocked.

```python
# app.py, run_ddos()
for mac, pps, avg in logic.flood_suspects(host_pps, host_rate, c["flood_pps"], c["flood_avg_bytes"], self.blocked):
    dev, port = hosts[mac]
    rule = logic.flow_rule(dev, PRIO_BLOCK, [("ETH_SRC", mac)], port=None, in_port=port)   # port=None: drop
    ids = self.onos.add_flows([rule])
    self.blocked[mac] = {"since": now, "calm": None, "device": dev, "id": ids[0]["flowId"]}
    self.event("ddos", "BLOCK", short(mac), f"{pps} pkt/s avg {avg} B at {short(dev)} port {port}")
for mac, st in list(self.blocked.items()):
    # Port rx counters see packets before the drop rule, so a blocked host is still measured.
    if host_pps.get(mac, 0) < c["flood_pps"] * c["flood_release"]:
        st["calm"] = st["calm"] or now
        if now - st["calm"] >= c["hold"]:                  # quiet for 10 s: unblock
            self.onos.delete_flow(st["device"], st["id"])
            del self.blocked[mac]
            self.event("ddos", "UNBLOCK", short(mac), f"quiet for {c['hold']} s")
    else:
        st["calm"] = None
```

### Run

```bash
./run.sh experiment --scenario ddos --tag tc4
```

### Pass criteria

- `blocked` = 2, `false_pos` = 0 (h21 never blocked).
- `detect_s` under 10 s. The smoke run took 5.2 s: one 2 s poll gap plus a few seconds for the rate window to fill.
- `flood_goodput` after near 0. Legit loss and probe RTT after back near no-attack values.

### Result so far (16 Nov smoke run, old hosts h9/h10 as attackers, 1 run)

| Metric | App off | App on |
|---|---|---|
| Legit goodput | 1.66 Mbit/s | 4.18 Mbit/s |
| Legit loss | 60.4 % | 0.75 % |
| Probe RTT | 78 ms | 26 ms |
| Probe ping loss | 38.8 % | 7.5 % |
| Flood reaching victim | 5.01 Mbit/s | 0.06 Mbit/s |
| Detection time | | 5.16 s |
| Blocked / false positives | 0 / 0 | 2 / 0 |

Note: flood plus legit traffic offered only about 60 % of e7's link bandwidth in payload bits, yet legit loss hit 60 %. Small packets cost far more than their bits: each one takes a queue slot and carries 42 B of headers. That is why the detector looks at packets/s, not bits/s.

---

## 12. TC5, TC6, TC7: DDoS combined with the other features

### TC5: DDoS + congestion

```bash
./run.sh experiment --scenario ddos+te --tag tc5
```

- **Why:** an attack also looks like congestion. If only rerouting existed, the app would try to spread the flood across paths. All paths into the victim's edge end on the same two links, so rerouting cannot win. Blocking can.
- **Look for:** `BLOCK h11` and `BLOCK h15` before or instead of any `REROUTE` of h11 or h15 (DDoS runs first in each round). te flows still get rerouted if their links are hot. `false_pos` = 0 (te flows send about 340 packets/s, far below 2000).
- **Capacity check:** e7 downlinks 120 % before, 80 % after. Fits after the block.

### TC6: DDoS + bandwidth

```bash
./run.sh experiment --scenario ddos+police --tag tc6
```

- **Why:** shows each offender gets the right action. Flooders send only 4 Mbit/s, under the 5 Mbit/s policy, so bandwidth policing alone would **miss** them. The heavy user h21 sends 30 Mbit/s, so policing **meters** it, but DDoS must **not block** it.
- **Look for:** `BLOCK h11`, `BLOCK h15`, `METER h5`, `METER h21`. No `BLOCK h21`. No `METER h11` or `METER h15` (blocked hosts are taken out of policing).
- **Capacity check:** e7 225 % before, 60 % after. Fits.

### TC7: all three

```bash
./run.sh experiment --scenario ddos+te+police --tag tc7
```

- **Why:** this is the final system the Task 1 slides promised.
- **Look for:** every action type from TC3 to TC6 in one `events.csv`, each with its own reason. After the run, `run_log.txt` should say `own rules left after quiet period: ..., after app exit: 0`. That shows cleanup worked.
- **Capacity check:** e7 285 % before, 120 % after. **Over capacity even after every action.** Expect residual loss into e7, and explain it as in TC3. For a clean demo run use the fit variant (prints 90 % for e7 after actions):

```bash
./run.sh experiment --scenario ddos+te+police --te-rate 3 --police-flows h5:h27@30,h6:h30@3,h7:h31@3 --tag tc7_fit
```

Status: TC6 ran once on 18 Nov. Exactly the predicted actions: METER h5, METER h21, BLOCK h11, BLOCK h15, no false positive. Jain 0.32 to 0.90, mean loss 78 % to 17 %, probe RTT 471 to 165 ms, detection 3.1 s, flood reaching victim 3.64 to 0 Mbit/s. TC5 and TC7 are predictions only.

---

## 13. Code change needed for the combined tests

`experiment.py` today accepts only `te`, `police`, `ddos`. The change below adds combined keys like `ddos+te` and a `matrix` keyword for all seven tests. Status: **applied to a copy and tested offline (60 tests pass). Not yet applied to `task2/`, not yet run live.**

### config.py

New DDoS hosts, so no host sends for two features:

```python
    "ddos_legit": ("h17:h25@2,h18:h25@2", "legitimate clients of the victim server"),
    "ddos_flooders": ("h11:h25,h15:h25", "hosts that send the small-packet flood"),
    "ddos_ping": ("h19:h25", "probe flow: response time of a legitimate client"),
```

After `SCENARIOS` and `FEATURES`:

```python
# The test matrix, in demo order. A combined key runs the traffic of every part at once
# and turns on the app feature of every part.
MATRIX = ("te", "police", "te+police", "ddos", "ddos+te", "ddos+police", "ddos+te+police")


def parts(key):
    """'police+ddos+te' -> ['ddos', 'te', 'police']. One fixed order, so one folder name per combination."""
    order = ("ddos", "te", "police")
    got = {p.strip() for p in key.split("+") if p.strip()}
    return [s for s in order if s in got] + sorted(got - set(order))


def features(key):
    """App features for a scenario key: 'ddos+te' -> 'ddos,te'."""
    return ",".join(FEATURES[p] for p in parts(key))
```

In `validate()`, check every part:

```python
    for s in scenarios(cfg):
        for p in parts(s):
            if p not in SCENARIOS:
                raise SystemExit(f"unknown scenario {p!r} in {s!r}, choose from {SCENARIOS}, "
                                 f"a combination like ddos+te, all, or matrix")
```

`scenarios()`:

```python
def scenarios(cfg):
    s = cfg["scenario"]
    if s in ("", "all"):
        return list(SCENARIOS)
    if s == "matrix":
        return list(MATRIX)
    return ["+".join(parts(x)) for x in s.split(",") if x.strip()]
```

### traffic.py

```python
PING_FROM = ("ddos", "police", "te")   # a combined run keeps the probe of the first part listed here


def plan(cfg, key, clients, servers, rng):
    """Flows and probe ping of scenario `key`. Same result for the before and after phase."""
    if "+" in key:
        return combined(cfg, key, clients, servers, rng)
    # ... the existing single-scenario code stays as it is ...


def combined(cfg, key, clients, servers, rng):
    """Traffic of every part at once. A host may send for one part only, or the
    app could not tell which feature a host's traffic belongs to."""
    flows, owner, pings = [], {}, {}
    for p in config.parts(key):
        fl, pings[p] = plan(cfg, p, clients, servers, rng)
        for f in fl:
            if owner.setdefault(f["src"], p) != p:
                raise SystemExit(f"{key}: {f['src']} sends in both {owner[f['src']]} and {p}. "
                                 f"Give the parts different sender hosts (see config.py).")
        flows += fl
    for i, f in enumerate(flows):
        f["port"] = BASE_PORT + i          # one iperf port per flow, no clashes
    ping = next(pings[p] for p in PING_FROM if p in pings)
    if ping[0] in owner:
        raise SystemExit(f"{key}: probe source {ping[0]} also sends traffic")
    return flows, ping
```

### experiment.py, measure.py, analyse.py (one line each)

```python
# experiment.py, scenario(): turn on every feature of a combined key
app = subprocess.Popen([sys.executable, "app.py", "--features", config.features(key),
                        "--out", phase_dir, "--config", cfg_path])

# measure.py, phase_metrics(): DDoS metrics for any key that contains ddos
if "ddos" in meta["scenario"].split("+"):

# analyse.py, bars_figure(): DDoS plot layout for the same keys
metrics = DDOS_METRICS if "ddos" in scenario.split("+") else KEY_METRICS
```

### test_logic.py (update one test, add six)

```python
    # in test_ddos_roles_offsets_and_packet_sizes: new hosts
        self.assertEqual(roles, {"h17": "legit", "h18": "legit", "h21": "bulk", "h11": "flood", "h15": "flood"})
        self.assertEqual(ping, ("h19", "h25"))

    def test_matrix_has_seven_cases_in_demo_order(self):
        c = dict(config.defaults(), scenario="matrix")
        self.assertEqual(config.scenarios(c), ["te", "police", "te+police", "ddos",
                                               "ddos+te", "ddos+police", "ddos+te+police"])

    def test_combo_names_are_canonical(self):
        c = dict(config.defaults(), scenario="police+te,te+ddos")
        self.assertEqual(config.scenarios(c), ["te+police", "ddos+te"])
        self.assertEqual(config.features("police+ddos+te"), "ddos,te,police")

    def test_unknown_part_rejected(self):
        with self.assertRaises(SystemExit):
            config.validate(dict(config.defaults(), scenario="ddos+dns"))

    def test_every_combo_plans_without_host_clash(self):
        for key in config.MATRIX:
            flows, ping = self.plan(key)
            singles = sum(len(self.plan(p)[0]) for p in config.parts(key))
            self.assertEqual(len(flows), singles, key)
            self.assertEqual([f["port"] for f in flows], list(range(5001, 5001 + len(flows))), key)
            self.assertNotIn(ping[0], {f["src"] for f in flows}, key)

    def test_combo_probe_choice(self):
        self.assertEqual(self.plan("te+police")[1], ("h8", "h32"))
        self.assertEqual(self.plan("ddos+te+police")[1], ("h19", "h25"))

    def test_combo_sender_clash_rejected(self):
        with self.assertRaises(SystemExit):
            self.plan("ddos+te", ddos_flooders="h9:h25")
```

### budget.py (new file): capacity check before every run

```python
"""Offered load per edge switch, into and out of the fabric, for each test case.
'after' assumes the app works: floods blocked, policed hosts capped at police_limit.
Counts payload bits only. Pure Python, no Mininet:
    python3 budget.py                       defaults
    python3 budget.py --te-rate 2.5         any config.py flag works"""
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
```

Output with the defaults (run 18 Nov):

```
te              up-e1 80%->80%  down-e7 60%->60%  down-e8 60%->60%   [fits after actions]
police          up-e2 180%->55%  down-e7 165%->40%  down-e8 15%->15%   [fits after actions]
te+police       down-e7 225%->100%  up-e2 180%->55%  up-e1 80%->80%   [OVER CAPACITY even after actions]
ddos            down-e7 60%->20%  up-e5 20%->20%  up-e3 20%->0%   [fits after actions]
ddos+te         down-e7 120%->80%  up-e1 80%->80%  up-e3 60%->40%   [fits after actions]
ddos+police     down-e7 225%->60%  up-e2 180%->55%  up-e5 20%->20%   [fits after actions]
ddos+te+police  down-e7 285%->120%  up-e2 180%->55%  up-e1 80%->80%   [OVER CAPACITY even after actions]
```

Limits of this check: it sums load per edge switch over both uplinks, so it assumes a perfect split. One badly placed flow can still overload a single link (that is TC1's whole point). It counts payload bits only, so it understates small-packet floods (section 11).

### Apply and check

After the edits, from `task2/`:

```bash
./run.sh test
```

Expect `60 passed, 2 skipped`. Then one quick live check of one combined case before the full run:

```bash
./run.sh experiment --scenario ddos+police --tag smoke_combo
```

---

## 14. The final run

Every test, 3 times, for mean and standard deviation:

```bash
./run.sh experiment --scenario matrix --repeats 3 --tag final
```

```bash
./run.sh analyse results/runs/final
```

Time: about 2.5 min per test per repeat. 7 tests x 3 repeats is roughly 50-55 min. On Azyan's laptop, start it at the beginning of a 1-hour power window with the charger in, and run `guard check` first. Then the two fit variants (TC3, TC7) once each, about 5 min.

Outputs in `results/runs/final/`:

| File | Use |
|---|---|
| `summary.md` | Before/after table per test, mean ± std. Goes straight into slides |
| `summary_mean_std.csv` | Same numbers for spreadsheets |
| `plots/<test>_before_after.png` | Bar chart per test |
| `plots/<test>_timeline_rep1.png` | Per-second goodput with app actions marked. Best slide picture |
| `rep*/<test>_after/events.csv` | Every app decision with its reason |
| `config.json` | Exact parameters. Re-run identically with `--config results/runs/final/config.json --tag final_again` |

---

## 15. Research: reproducing the papers (the 30 % + 30 %)

The instructor wants our results to reproduce **similar results** to the papers we cite. We cannot match their testbeds. We reproduce the **shape** of their main result, with the same kind of metric.

| Our test | Paper | Their claim (verify the exact numbers) | What we measure to match it |
|---|---|---|---|
| TC1 | Al-Fares et al., Hedera, NSDI 2010 | Moving elephant flows off colliding paths beats static hashing on throughput | `goodput_total` and `loss_mean`, app off (static ONOS paths) vs app on |
| TC2 | Deo, Chaudhary, Assaf, PeerJ CS 2024 | Meters driven by switch statistics reduce packet loss | `loss_mean` of normal hosts, `jain`, greedy host capped at the limit |
| TC4 | Braga, Mota, Passito, IEEE LCN 2010 | Flow-statistics features detect floods with a high detection rate and few false alarms, with low overhead | `blocked` (detection), `false_pos`, `detect_s`, legit recovery |
| TC4-7 | Giotis et al., Computer Networks 2014 | Counter polling works at small scale, sampling (sFlow) scales further. Detection then mitigation through OpenFlow rules | Our detection delay of a few seconds is the cost of polling. We name sFlow-RT as the scaling path |
| Topology | Al-Fares et al., SIGCOMM 2008 | Fat-tree of commodity switches gives full bisection bandwidth | Our topology and its 4 equal-cost paths |

### For every paper, the slides need WHAT, WHY, HOW

- **WHAT** problem the paper solves, in one sentence.
- **WHY** it matters in a data centre.
- **HOW** they solve it, and how our version is the same or different. For example, Hedera uses a central scheduler and global first fit. We use a greedy least-loaded path per congested link, every 2 s.

### Our own contribution (the "meaningful modification" rule)

ONOS only gives us baseline forwarding. The decision code is ours: the bottleneck-aware path search, the elephant filter, meters with hold-and-release, the packet-rate plus packet-size flood rule, the priority scheme that makes the three features cooperate, and the combined test matrix.

---

## 16. Presentation and demo

### Slide outline (about 12 slides, 10 minutes)

1. Title, group
2. Problem: three things go wrong in a shared data-centre network (congestion, a greedy host, a flood)
3. Topology: fat-tree, why it is realistic (Al-Fares, Jupiter, Facebook fabric), our scaled numbers
4. Architecture: the pipeline from section 2
5. Feature 1 congestion: WHAT/WHY/HOW + Hedera
6. Feature 2 bandwidth: WHAT/WHY/HOW + meters paper
7. Feature 3 DDoS: type chosen, detection rule, Braga/Giotis
8. Test matrix (section 6 table)
9. Results TC1-TC3 (before/after bars)
10. Results TC4-TC7 (timeline plot with BLOCK marks, detection time, false positives)
11. Analysis and limits (section 17)
12. Conclusion + references

### Live demo (about 3 minutes)

A full test takes about 2.5 minutes, so the live part is one test. Show the rest from the recorded plots.

1. Open the ONOS GUI on the topology view. Show 20 switches, 32 hosts.
2. Run:

```bash
./run.sh experiment --scenario ddos+police --tag demo_live
```

3. While it runs, point at the terminal: first the "before" phase (no actions), then `START`, then `METER h5`, `METER h21`, `BLOCK h11`, `BLOCK h15`, each with its numbers.
4. In the ONOS GUI flow view on e3, show the priority-50000 drop rule.
5. Show `summary.md` for that run. Say: "observe, decide, act, measured".

Have a recorded screen capture of this run ready in case the live one fails.

### Viva questions to prepare (everyone)

| Question | Short answer |
|---|---|
| Why a fat-tree? | Real data-centre design (Al-Fares 2008, Google Jupiter), 4 equal-cost paths, and the Hedera paper used it |
| Why is your fabric only 10 Mbit/s? | A laptop cannot emulate gigabit links. We scaled speeds down, kept the shape |
| Why UDP traffic? | Fixed offered load, so congestion shows as measurable loss. TCP would back off and hide it |
| How do you get rates from ONOS? | Cumulative byte/packet counters polled every 2 s, rate over a 6 s window |
| Why not react instantly? | Polling. Detection takes about 5 s. sFlow sampling would be faster (Giotis 2014) |
| What is an elephant flow? | A flow above 10 % of link capacity (Hedera's threshold). Only those are worth moving |
| How does a meter work? | OpenFlow 1.3 meter with a drop band at 5000 kbit/s on the host's edge switch |
| Why block at the edge? | The flood dies at its first switch and never uses the fabric |
| How do you avoid blocking a heavy legit user? | Packet size. Floods are many small packets. h21 sends big packets and is never blocked |
| What if the attacker uses big packets? | Our rule misses it. Then policing still meters it to 5 Mbit/s. Entropy-based detection (Mousavi 2015) would catch more |
| What if the attacker spoofs MACs? | The block matches the input port too, so the right physical port is dropped. Random MACs per packet would split the counters, a known limit |
| Why do TC3 and TC7 still show loss? | Offered load into e7 exceeds its two links even after every action (budget.py). SDN shares capacity, it cannot create it |
| Do the features conflict? | Priorities 40000/45000/50000, DDoS runs first, rerouting skips metered rules, meter rules follow reroutes |
| What happens when the problem ends? | Every action is undone after 10 s of calm (UNBLOCK, RELEASE, RESTORE) |

---

## 17. Known limits (say these, they earn analysis marks)

- Counters are polled, so the loop reacts in 2-6 s, not instantly.
- Rerouting is per MAC pair. Return traffic (the reverse direction) is not moved.
- The flood rule uses packet rate and size. A slow flood under 2000 packets/s, or a big-packet flood, is not blocked.
- One controller, no failover.
- Scaled-down links. Absolute numbers are not data-centre numbers. Ratios and trends are what we compare.
- The 16 Nov numbers are single runs. The final tables use mean ± std over 3 runs.

---

## 18. Schedule to submission

| Date | Task | Done when |
|---|---|---|
| **Wed 18 Nov** | Everyone reads this guide. Each member sets up (section 3) or confirms they will use Azyan's machine | Each of us can run `./run.sh test` or `pytest` |
| Thu 19 Nov | Apply section 13 changes. Run `smoke_combo`. Fix what breaks | One combined test runs end to end |
| Fri 20 - Sat 21 | Run each of TC1-TC7 once. Tune thresholds only if a pass criterion fails, and write down why | 7 single runs with events that make sense |
| **Sun 22 Nov** | Progress report 2. Final run: `--scenario matrix --repeats 3 --tag final` | `results/runs/final/summary.md` |
| Mon 23 - Wed 25 | Plots, slides draft. Read and summarise papers (WHAT/WHY/HOW per paper) | Draft slides |
| Thu 26 - Sat 28 | Rehearse. Each member presents the full talk once and runs the demo once | Under 10 min each |
| **Sun 29 Nov** | Freeze. Zip code + slides | Zip ready |
| **Mon 30 Nov** | Submit on Canvas, screenshot the confirmation | Submitted |
| 1-3 Dec | Viva | |
| 4 Dec | Class presentation | |

Suggested split (decide as a group): one person owns experiments and numbers, one owns slides and plots, one owns the papers and the WHAT/WHY/HOW slides. Everyone must still be able to explain every test.

### What to submit

1. Code zip: all `.py` files, `run.sh`, `onos-netcfg.json`, `HOW_TO_RUN.md`, this guide, and `results/runs/final/` (summaries, plots, events, config. Raw logs are small, keep them).
2. Slides (PDF).

---

## 19. References

Same list and numbering as `Research_Papers.pdf` (clickable links). All 22 links and DOIs were checked on 21 Nov 2026 against Crossref or the publisher page. [NEW] marks papers added on 21 Nov after the Task 1 feedback.

**Core related work** (the related-work slide)

1. M. Al-Fares, A. Loukissas, A. Vahdat, "A Scalable, Commodity Data Center Network Architecture," ACM SIGCOMM 2008. https://doi.org/10.1145/1402958.1402967 . The fat-tree topology.
2. M. Al-Fares, S. Radhakrishnan, B. Raghavan, N. Huang, A. Vahdat, "Hedera: Dynamic Flow Scheduling for Data Center Networks," USENIX NSDI 2010. https://www.usenix.org/conference/nsdi10-0/hedera-dynamic-flow-scheduling-data-center-networks . Rerouting feature. Source of the 10 % elephant threshold.
3. K. Deo, K. Chaudhary, M. Assaf, "Adaptive quality of service for packet loss reduction using OpenFlow meters," PeerJ Computer Science 10:e1848, 2024. https://doi.org/10.7717/peerj-cs.1848 . Policing feature.
4. R. Braga, E. Mota, A. Passito, "Lightweight DDoS flooding attack detection using NOX/OpenFlow," IEEE LCN 2010, pp. 408-415. https://doi.org/10.1109/LCN.2010.5735752 . DDoS feature.

**Traffic engineering and monitoring limits**

5. I. F. Akyildiz, A. Lee, P. Wang, M. Luo, W. Chou, "A roadmap for traffic engineering in SDN-OpenFlow networks," Computer Networks 71, pp. 1-30, 2014. https://doi.org/10.1016/j.comnet.2014.06.002 . Background survey.
6. [NEW] A. R. Curtis, J. C. Mogul, J. Tourrilhes, P. Yalagandula, P. Sharma, S. Banerjee, "DevoFlow: Scaling Flow Management for High-Performance Networks," ACM SIGCOMM 2011. https://doi.org/10.1145/2018436.2018466 . Polling counters through the controller is slow and costly. Backs the 2-4 s reaction limit.
7. [NEW] A. R. Curtis, W. Kim, P. Yalagandula, "Mahout: Low-overhead datacenter traffic management using end-host-based elephant detection," IEEE INFOCOM 2011. https://doi.org/10.1109/INFCOM.2011.5934956 . Faster elephant detection, future work.
8. [NEW] J. Rasley, B. Stephens, C. Dixon, E. Rozner, W. Felter et al., "Planck: Millisecond-scale Monitoring and Control for Commodity Networks," ACM SIGCOMM 2014. https://doi.org/10.1145/2619239.2626310 . Puts our 2 s poll in context.

**DDoS detection and its boundaries**

9. [NEW] Q. Yan, F. R. Yu, Q. Gong, J. Li, "Software-Defined Networking (SDN) and Distributed Denial of Service (DDoS) Attacks in Cloud Computing Environments: A Survey, Some Research Issues, and Challenges," IEEE Communications Surveys & Tutorials 18(1), 2016. https://doi.org/10.1109/COMST.2015.2487361 . DDoS background slide.
10. [NEW] W. Zhijun, X. Wenjing, W. Liang, Y. Meng, "Low-Rate DoS Attacks, Detection, Defense, and Challenges: A Survey," IEEE Access 8, 2020. https://doi.org/10.1109/ACCESS.2020.2976609 . Failure test case: floods under 2000 pkt/s get through.
11. S. M. Mousavi, M. St-Hilaire, "Early detection of DDoS attacks against SDN controllers," ICNC 2015, pp. 77-81. https://doi.org/10.1109/ICCNC.2015.7069319 . Entropy-based detection as a contrast. It protects the controller, not end hosts.
12. K. Giotis et al., "Combining OpenFlow and sFlow for an effective and scalable anomaly detection and mitigation mechanism on SDN environments," Computer Networks 62, pp. 122-136, 2014. https://doi.org/10.1016/j.bjp.2013.10.014 . Polling works at small scale, sFlow scales further.

**Failure recovery** (cite only if link-failure recovery is built)

13. [NEW] S. Sharma, D. Staessens, D. Colle, M. Pickavet, P. Demeester, "OpenFlow: Meeting carrier-grade recovery requirements," Computer Communications 36(6), 2013. https://doi.org/10.1016/j.comcom.2012.09.011 . Controller-driven restoration. Best fit for this feature.
14. [NEW] V. Liu, D. Halperin, A. Krishnamurthy, T. Anderson, "F10: A Fault-Tolerant Engineered Network," USENIX NSDI 2013. https://www.usenix.org/conference/nsdi13/technical-sessions/presentation/liu_vincent . Why plain fat-trees recover slowly. Not SDN, background only.

**Tools and platforms**

15. N. McKeown et al., "OpenFlow: Enabling Innovation in Campus Networks," ACM SIGCOMM CCR 38(2), 2008. https://doi.org/10.1145/1355734.1355746
16. B. Lantz, B. Heller, N. McKeown, "A Network in a Laptop: Rapid Prototyping for Software-Defined Networks," ACM HotNets 2010. https://doi.org/10.1145/1868447.1868466 . Mininet.
17. P. Berde et al., "ONOS: Towards an Open, Distributed SDN OS," ACM HotSDN 2014. https://doi.org/10.1145/2620728.2620744

**Industry motivation, traffic and metrics**

18. [NEW] T. Benson, A. Akella, D. A. Maltz, "Network Traffic Characteristics of Data Centers in the Wild," ACM IMC 2010. https://doi.org/10.1145/1879141.1879175 . Justifies the traffic mix in `traffic.py`.
19. A. Singh et al., "Jupiter Rising: A Decade of Clos Topologies and Centralized Control in Google's Datacenter Network," ACM SIGCOMM 2015. https://doi.org/10.1145/2785956.2787508
20. A. Andreyev, "Introducing data center fabric, the next-generation Facebook data center network," Facebook Engineering blog, Nov 2014. https://engineering.fb.com/2014/11/14/production-engineering/introducing-data-center-fabric-the-next-generation-facebook-data-center-network/
21. R. Jain, D. Chiu, W. Hawe, "A Quantitative Measure of Fairness and Discrimination for Resource Allocation in Shared Computer Systems," DEC Research Report TR-301, 1984. https://arxiv.org/abs/cs/9809099 . Jain fairness index.
22. Cloudflare, quarterly DDoS threat reports. https://blog.cloudflare.com/tag/ddos-reports/ . Cite the latest edition you read.
