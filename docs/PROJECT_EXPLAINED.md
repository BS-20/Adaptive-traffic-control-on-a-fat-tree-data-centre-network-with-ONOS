# DCN Task 2, explained simply

Group project, Fall 2026. Updated 25 Nov 2026.

This file explains the whole project in plain words. Read it top to bottom once and you can explain any part of it in the demo. Every number here comes from a real run in `results/runs/` or from `results/RESULTS.md`. Nothing is made up.

## Contents

1. The project in one minute
2. Words you need
3. The network we built
4. How the pieces talk to each other
5. The control loop, step by step
6. Job 1: watching every host (monitor)
7. Job 2: catching floods (DDoS detection and blocking)
8. Job 3: sharing bandwidth fairly (policing)
9. Job 4: steering traffic (rerouting and link failure)
10. What we had before and what we have now
11. Every file and what it does
12. How one test runs
13. The 13 test cases
14. Results, explained
15. Reading the raw outputs
16. How we know it is complete
17. Honest weak spots
18. How to run everything (with or without Docker)
19. How to read the dashboard
20. The folder after cleanup
21. What is left

## 1. The project in one minute

Think of a city. Houses are computers. Roads are cables. Crossroads are switches. Normally every crossroad has its own dumb traffic light that never talks to the others.

In SDN (software-defined networking) there is one control room that sees the whole city. It reads how busy every road is. It tells every crossroad what to do.

We built a small city on one laptop and wrote the brain of that control room. Every 2 seconds our program looks at the whole network and fixes three problems:

- A road is jammed. We send some cars down an empty road instead. (traffic engineering)
- One greedy house hogs the road. We slow it down to its fair share. (bandwidth policing)
- Bad houses flood a victim with junk. We spot them and shut their door. (DDoS mitigation)

It also handles a fourth thing. When a road breaks, we move the cars stuck on it to a working road. (link failure recovery)

We test each problem twice with the same traffic. First with our program off, then with it on. The difference is our result.

## 2. Words you need

| Word | Simple meaning |
|---|---|
| Host | A computer in the network. Ours are named h1 to h32. |
| Switch | A box that forwards packets. Ours are c1-c4 (core), a1-a8 (aggregation), e1-e8 (edge). |
| Link | A cable between two boxes. |
| Packet | One small chunk of data. |
| Flow | All packets from one host to another, like one conversation. |
| SDN | The switches do not decide. A central controller decides for them. |
| Controller | The control room. We use ONOS. |
| OpenFlow | The language the controller uses to give switches orders. We use version 1.3. |
| Flow rule | An order on a switch: "packets from h9 to h27 go out port 3". |
| Meter | A speed limit on a switch: "this flow may use at most 4 Mbit/s". |
| Mininet | A program that fakes a whole network of switches and hosts on one laptop. |
| Open vSwitch (OVS) | The software switch Mininet uses. |
| REST API | A web address the program calls to ask ONOS questions and send orders. |
| Mbit/s | Megabits per second. Speed of data. Our fabric links carry 10 Mbit/s. |
| pps | Packets per second. A flood sends lots of tiny packets, so pps is high. |
| Goodput | Useful data that actually arrived, in Mbit/s. Higher is better. |
| Loss | Percent of packets that never arrived. Lower is better. |
| RTT | Round trip time of a ping. How long a question and its answer take. Lower is better. |
| Jain index | Fairness score from 0 to 1. 1 means every flow got an equal share. |
| DDoS | Distributed denial of service. Many hosts flood one victim so real users cannot get through. |
| False positive | We blocked an innocent host. We want zero of these. |
| Elephant flow | A big flow. Mice are small flows. We only move elephants. |

## 3. The network we built

The shape is called a fat-tree. Data centres use it because there are many equal paths between any two hosts. File: `fattree.py`.

```
                c1        c2        c3        c4          4 core switches
              /    \    /    \    /    \    /    \
   pod 1     a1    a2           ...           a7    a8    8 aggregation switches (2 per pod)
             |  \/  |                         |  \/  |
             e1    e2           ...           e7    e8    8 edge switches (2 per pod)
            /|\  /|\                        /|\  /|\ 
         h1..h4 h5..h8          ...       h25..h28 h29..h32   32 hosts (4 per edge switch)
```

Real numbers, from `./run.sh fattree --summary`:

- k = 4, so 4 pods, 20 switches (4 core), 32 hosts, 32 fabric links.
- Host cables are 100 Mbit/s with 1 ms delay. Fabric cables (switch to switch) are 10 Mbit/s with 2 ms delay.
- Pods 1 to 3 hold the clients (h1 to h24). Pod 4 holds the servers (h25 to h32).
- Oversubscription is 20:1 at the edge. Four hosts can push 4 x 100 = 400 Mbit/s into an edge switch, but it has only 2 x 10 = 20 Mbit/s going up. That is why the network jams so easily, and that is on purpose: we need jams to fix.
- Between two pods there are 4 equal paths, one through each core switch. ONOS picks one path per flow and never moves it. Our app fixes that.

We also ran a bigger version with k = 6 (45 switches, 54 hosts) in TC12 to show the same code scales.

## 4. How the pieces talk to each other

```
 Mininet (fake network, inside Docker image mininet-studio)
     |  32 hosts send traffic with iperf, one host pings
     v
 Open vSwitch switches (OpenFlow 1.3)
     |  ask "where does this packet go?"  /  report counters
     v
 ONOS controller (Docker container "onos", REST on 127.0.0.1:8181)
     |  ONOS "fwd" app gives each new flow a shortest path (this is the "app off" baseline)
     v
 Our app: app.py + logic.py + detect.py
     |  every 2 s: read counters, decide, send flow rules and meters back to ONOS
     v
 measure.py, analyse.py, report_tables.py
        turn the raw logs into tables, figures and RESULTS.md
```

The project handout asked for exactly this chain: "Mininet Topology -> OpenFlow Switches -> External SDN Controller -> SDN Application / Monitoring Logic -> Network Control Action -> Performance Evaluation".

Our app never touches the switches directly. It only talks to ONOS through `onos_client.py`, which wraps the ONOS web API:

- `GET /links`, `/hosts`, `/statistics/ports`, `/flows`: read the network.
- `POST /flows`: install rules (move a flow, drop a flooder).
- `POST /meters`: add a speed limit.

Our rules have higher priority than ONOS's own rules, so ours win:

| Who | Priority |
|---|---|
| ONOS reactive forwarding (baseline) | 10 |
| Our rerouting rules | 40000 |
| Our speed limits (meters) | 45000 |
| Our block rules | 50000 |

A block always beats a speed limit, which always beats a reroute.

## 5. The control loop, step by step

`app.py` runs one round every `poll` = 2 seconds. The function is `App.step`. In one round it does this, in this order:

1. Read dashboard commands from `commands.jsonl` (trust, untrust, unblock). These are manual overrides.
2. Check for broken links (`run_linkfail`).
3. Take a snapshot (`snapshot`): ask ONOS for links, hosts, port counters and flows. Turn the counters into speeds.
4. Monitor every host and flag suspicious ones (section 6).
5. Score flagged hosts and block or quarantine floods (section 7).
6. Police greedy hosts with meters (section 8).
7. Keep meter copies in sync when ONOS re-creates a rule (`sync_clones`).
8. Reroute flows off jammed links (section 9).
9. Write `features.csv` (one row per host) and `state.json` (live picture for the dashboard).

Every decision becomes one line in `events.csv`, with the reason. If ONOS gives an error or a missing key, the round is skipped and the loop keeps going. It never crashes the experiment.

The loop itself, from `app.py` (`App.run`):

```python
while True:
    t = time.time()
    try:
        self.step()  # one full round: look, decide, act
    except (OnosError, OSError, KeyError) as e:  # ONOS hiccup: skip this round, keep going
        print("step failed:", e, file=sys.stderr, flush=True)
    loop_f.write(f"{t:.2f},{(time.time() - t) * 1000:.1f},{self.onos.rules_added}\n")
    time.sleep(max(0.2, self.cfg["poll"] - (time.time() - t)))
```

Line by line:

- `while True`: run forever, until the experiment stops the app.
- `self.step()`: do one round (the 9 steps above).
- `except ...`: if ONOS is slow or gives a strange answer, print it and carry on. One bad round does not kill the app.
- `loop_f.write(...)`: write how long the round took (in ms) and how many rules we have installed so far. This is `loop.csv`, used in TC12.
- `time.sleep(...)`: wait for the rest of the 2 seconds, so each round starts 2 s after the last one.

The middle of `App.step`, shortened. Notice the fixed order: floods first, then policing, then rerouting.

```python
graph, hosts, util, host_rate, host_pps, flows = self.snapshot()      # read ONOS
...
frozen = set(self.mitig.active) | set(self.blocked)  # hosts under punishment do not learn
self.flagged = self.monitor.observe(host_rate, host_pps, frozen=frozen)
self.feats = detect.host_features(...)  # the 9 clues for every host
if "ddos" in self.features:
    self.run_ddos_model(hosts, host_rate, host_pps, now)              # job 2
if "police" in self.features:
    self.run_police_adaptive(hosts, host_rate, host_pps, util, ...)   # job 3
if "te" in self.features:
    self.run_te(graph, hosts, util, live, now)                        # job 4
self.write_state(hosts, util, host_rate, host_pps)  # state.json for the dashboard
```

### How speeds are measured

ONOS does not give speeds. It gives running totals: "this port has sent 81,234,000 bytes so far". To get a speed, `logic.RateWindow` keeps the last few readings and divides the change in bytes by the change in time.

One trap: ONOS reports time in whole seconds. Over 1 second that rounding can be 100 % wrong. Over a 6 second window (`rate_window` = 6) the error stays under about 17 %. The class also ignores a repeated reading and starts fresh if a counter resets.

## 6. Job 1: watching every host (monitor)

Simple version: every host gets its own "normal" level. If a host goes far above its own normal for 3 rounds in a row, we look closer.

Why not one fixed limit for everyone? A video server and a laptop have very different normal speeds. One number is too low for one and too high for the other.

What the code does (`logic.Baseline` and `logic.Monitor`):

1. For each host, keep a moving average of its speed (mu) and how much it wobbles (sigma). The average forgets old data slowly. alpha = 2 / (15 + 1) = 0.125, so about the last 30 seconds count.
2. Threshold = max(floor, 1.2 x (mu + 3 x sigma)). The floors are 1 Mbit/s and 300 pps, so a quiet host is not flagged for sending one small burst.
3. If the host's bit rate or packet rate is above its threshold, add 1 to its TVC (threshold violation counter). If it is below, the counter goes back to 0.
4. At TVC = 3 (three bad rounds, about 6 seconds) the host is flagged and goes to the detector.
5. The average learns only from clean rounds. If a flood round taught the baseline, the flooder would slowly look normal. A host the model calls normal resets its TVC, so a legit heavy user settles down.

Tests that prove each rule: `test_algorithms.py` class `Threshold` (8 tests), for example `test_burst_under_three_rounds_never_flagged` and `test_flood_flagged_on_third_round_and_baseline_frozen`.

### The code (`logic.py`)

How a host's "normal" is learned and turned into a threshold:

```python
def update(self, key, x):
    mu, var = self.s.get(key, (0.0, 0.0))  # old average and old wobble (0 for a new host)
    diff = x - mu  # how far today's speed is from the average
    incr = self.alpha * diff                  # move only 12.5 % of the way towards it
    self.s[key] = (mu + incr, (1 - self.alpha) * (var + diff * incr))

def threshold(self, key):
    mu, var = self.s.get(key, (0.0, 0.0))
    return max(self.floor, self.beta * (mu + self.sigmas * math.sqrt(max(var, 0.0))))
```

- `update` nudges the average a little towards the newest speed. One weird reading cannot move it much.
- `math.sqrt(var)` is sigma, the wobble. A host whose speed jumps around a lot gets a higher threshold.
- `threshold` is the formula from step 2: 1.2 x (average + 3 x wobble), but never under the floor.

How a host gets flagged each round:

```python
def observe(self, rates, pps, frozen=()):
    flagged = []
    for h in sorted(rates):
        r, p = rates[h], pps.get(h, 0.0)
        hit = self.over(h, r, p)  # above its own bit OR packet threshold?
        self.hist[h].append(hit)
        if hit:
            self.tvc[h] = self.tvc.get(h, 0) + 1  # one more bad round
            if self.tvc[h] >= self.tvc_max:       # 3 bad rounds in a row
                flagged.append(h)                 # send it to the detector
        else:
            self.tvc[h] = 0                       # a clean round wipes the count
            if h not in frozen:  # blocked hosts do not teach the baseline
                self.bps.update(h, r)
                self.pps.update(h, p)
    return flagged
```

The baseline only learns inside the `else` branch, on clean rounds. That one placement is what stops a flooder from slowly teaching the app that flooding is normal.

## 7. Job 2: catching floods (DDoS detection and blocking)

Simple version: once a host is flagged, a trained model looks at 9 clues and says how likely it is an attacker. Very likely: shut its door. Maybe: slow it down. Not likely: leave it alone.

### The 9 clues (`detect.FEATURES`)

| Clue | Meaning | Why it helps |
|---|---|---|
| pps | packets per second | floods send many packets |
| mbps | megabits per second | how much data |
| avg_bytes | average packet size | floods use tiny packets (about 106 B here), normal data uses big ones (about 1500 B) |
| n_dst | how many hosts it talks to | |
| reverse | traffic coming back, as a ratio | a victim does not answer a flood, a real conversation gets replies |
| growth | speed now divided by its normal speed | sudden jumps are suspicious |
| fan_in | how many hosts are sending to the same target | a DDoS has many senders at one victim |
| dst_share | this host's share of all traffic reaching that target | |
| over_s | seconds spent above threshold | |

`detect.host_features` builds these from the ONOS numbers.

### The model

We use XGBoost, a model made of many small yes/no decision trees. Each tree asks things like "is avg_bytes below 300?" and adds a little to the score. The total goes through a sigmoid, which turns it into a probability from 0 to 1.

The Mininet image has no xgboost library. So `detect.XGBModel` reads the saved model (`models/xgb.json`) and walks the trees in plain Python. The same file also explains each score: it reports the top 3 clues that pushed the score up. That text is what you see in events, for example `P=1.00 (avg_bytes=106, over_s=6, growth=6.717)`.

If the model file is missing, `load_model` falls back to the old fixed rule (`RuleModel`): attack if pps >= 2000 and average packet size <= 200 bytes.

The tree walker, from `detect.XGBModel`:

```python
def margin(self, x, contrib=None):
    total = self.base                                   # starting score
    for left, right, idx, cond, dflt, w in self.trees:  # for every tree
        n = 0                                           # start at the top question
        while left[n] != -1:                            # -1 means we reached a leaf
            v = x[idx[n]]  # the clue this question asks about
            nxt = (left[n] if dflt[n] else right[n]) if v is None or v != v else \
                  (left[n] if v < cond[n] else right[n])  # is the clue below the split value?
            ...
            n = nxt                                     # go down to the next question
        total += cond[n]                                # add this leaf's vote
    return total

def predict(self, x):
    return 1.0 / (1.0 + math.exp(-self.margin(x)))      # sigmoid: any number -> 0..1
```

Each tree is a chain of yes/no questions. The code walks down each tree until it hits a leaf, adds the leaf's vote, and moves to the next tree. If a clue is missing (`None` or NaN), it takes the default branch the tree learned in training. `predict` squeezes the total into a probability.

### What happens after the score (`detect.Mitigator`)

| Score P | Action | What the switch does |
|---|---|---|
| P >= 0.9 | BLOCK | drop rule at the host's own edge port. The flood dies at the door and never enters the network. |
| 0.5 <= P < 0.9 | QUARANTINE | meter at 1 Mbit/s. A maybe-attacker can still talk, slowly. |
| P < 0.5 | NORMAL | nothing. TVC is reset. |

- Trusted hosts (set from the dashboard) are never touched.
- A block lasts `hold` = 10 seconds. After that, if the host stays below half its threshold for 10 seconds, it is released (UNBLOCK).
- If the same host attacks again within 60 seconds, the hold doubles: 20 s, then 40 s. Repeat offenders stay out longer.
- If a quarantined host gets worse, it is upgraded to BLOCK and keeps its old timer.

The decision and the timer, from `detect.Mitigator`:

```python
def decide(self, mac, score):
    if mac in self.trusted:                         # a human said "trust it"
        return None
    cur = self.active.get(mac, {}).get("kind")      # what we are already doing to it
    if score >= self.b and cur != "block":          # b = 0.9
        return "block"
    if score >= self.q and cur is None:             # q = 0.5
        return "quarantine"
    return None

def start(self, mac, kind, now, score):
    h = self.history.get(mac)
    cur = self.active.get(mac)
    if cur:  # quarantine -> block keeps its timer
        hold = cur["hold"]
    elif h and now - h["end"] <= self.window:       # came back within 60 s
        h["strikes"] += 1
        hold = self.hold * 2 ** h["strikes"]  # 10 x 2 = 20 s, then 10 x 4 = 40 s
    else:                                           # first offence
        self.history[mac] = {"end": now, "strikes": 0}
        hold = self.hold                            # 10 s
    ...
    return hold
```

How the block reaches the switch, from `App.block`:

```python
dev, port = hosts[mac]  # which edge switch and port the host is on
if mac in self.policed:
    self.unmeter(mac)  # a block replaces any speed limit
rule = logic.flow_rule(dev, PRIO_BLOCK, [], port=None, in_port=port)
ids = self.onos.add_flows([rule])                        # POST /flows to ONOS
```

`port=None` means "no output port", so the switch drops every packet that comes in on that port. `logic.flow_rule` builds the JSON ONOS expects:

```python
def flow_rule(device, priority, match, port=None, meter=None, in_port=None):
    crit = [{"type": "ETH_TYPE", "ethType": "0x800"}]            # IPv4 packets only
    if in_port is not None:
        crit.append({"type": "IN_PORT", "port": int(in_port)})  # arriving on this port
    for kind, mac in match:
        crit.append({"type": kind, "mac": mac})  # from / to these hosts
    instr = []
    if meter is not None:
        instr.append({"type": "METER", "meterId": str(meter)})   # apply a speed limit
    if port is not None:
        instr.append({"type": "OUTPUT", "port": str(port)})      # send out this port
    return {"priority": priority, "timeout": 0, "isPermanent": True, "deviceId": device,
            "treatment": {"instructions": instr}, "selector": {"criteria": crit}}
```

Every rule the app installs (block, meter, reroute) goes through this one function. The selector says which packets the rule catches. The treatment says what to do with them. An empty treatment means drop.

A real example from `results/runs/final/rep1/ddos_after/events.csv`:

```
ddos,NORMAL,h21,"P=0.00 (pps=1908.5, over_s=6, growth=23.085)"
ddos,BLOCK,h11,"P=1.00 (avg_bytes=106, over_s=6, growth=6.717) at e3 port 5, hold 10 s"
ddos,BLOCK,h15,"P=1.00 (avg_bytes=106, over_s=6, growth=6.891) at e4 port 5, hold 10 s"
ddos,UNBLOCK,h15,below 0.5 x threshold for 10 s
```

Read it like a story. h21 is an innocent heavy user moving a big file at 30 Mbit/s. It sent 1908 packets a second and grew 23 times above normal, so it got flagged. The model looked at its big packets and said P = 0.00, so it was left alone. h11 and h15 are the flooders. Their packets were 106 bytes. The model said P = 1.00 and both were blocked at their edge ports. When h15 went quiet, it was let back in.

### How the model was trained (`collect.py`, `train.py`)

1. `collect.py` ran 40 random runs of 120 seconds each. Every run mixes five kinds of normal users, and about 70 % of runs add a flood from 1 to 6 hosts. The app ran in "record only" mode: it wrote the clues every round but took no action.
2. `train.py` labels each row. A row is "attack" while that host floods. Rows right at the start or end of a flood are dropped because they mix both states.
3. That gave 23,887 active host-rounds, 2,146 of them attacks.
4. Fair testing: rows from one run look almost the same, so splitting rows randomly would cheat. Instead each run is held out once and scored by a model trained on the other 39 (leave-one-run-out).
5. Four detectors were compared on the same held-out runs (TC10, section 14).
6. The final model was then trained on all 40 runs and saved to `models/xgb.json`.

We did not train on any outside dataset. CICDDoS2019 (a public attack dataset) was used only as an outside exam (`cic2019.py`, section 14).

## 8. Job 3: sharing bandwidth fairly (policing)

Simple version: when a road is full, every house on it gets an equal slice. A house taking more than its slice gets a speed limit. The limit starts loose and tightens step by step. When the road empties, the limit is lifted.

What the code does (`run_police_adaptive` in `app.py`, `max_min_share` and `aimd` in `logic.py`):

1. For each host, find the busiest fabric link it uses (`bottleneck_share`).
2. Work out the fair share on that link with max-min fairness ("water filling"): hand out capacity to the smallest users first, so small users get all they ask for and big users split what is left. We share 80 % of capacity (`fair_cap` = 0.8), not 100 %, to leave room for bursts.
3. If the host is above its fair share and the link is busy, put a meter on it (METER). The first limit is half its current speed.
4. Each round the link is still busy, halve the limit (DECREASE), but never below the fair share. If the link calms down, raise the limit by 0.5 Mbit/s per round. This is AIMD, the same idea TCP uses: multiply down fast, add up slowly.
5. When the host stays well under the limit, remove the meter (RELEASE).
6. A heavy user on a quiet network is not metered (NO_METER). Nobody is being hurt.

The two pieces of maths, from `logic.py`:

```python
def max_min_share(demands, capacity):
    out, remaining, n = {}, float(capacity), len(demands)
    for h, d in sorted(demands.items(), key=lambda x: (x[1], x[0])):  # smallest demand first
        got = min(d, remaining / n)  # what it asks for, or an equal slice of what is left
        out[h] = got
        remaining -= got
        n -= 1
    return out

def aimd(rate, share, busy, step):
    return max(share, rate / 2.0) if busy else rate + step
```

Try it with numbers. A link shares 8 Mbit/s (80 % of 10) between h6 wanting 3, h7 wanting 3 and h5 wanting 30. Sorted smallest first: h6 gets min(3, 8/3 = 2.67) = 2.67. h7 gets min(3, 5.33/2) = 2.67. h5 gets what is left, 2.67. Everyone gets the same. If h6 only wanted 1, it would get 1, and the other two would split the remaining 7.

`aimd` is one line. Busy link: halve the limit, but not below the fair share. Calm link: add `step` (0.5 Mbit/s).

A real example from `results/runs/final/rep1/police_after/events.csv`:

```
police,NO_METER,h5,"23.1 Mbit/s, busiest link a1-c2 at 75%"
police,METER,h5,"32.4 Mbit/s, c2-a7 at 100%, fair share 4.8, meter 16.2 Mbit/s"
police,DECREASE,h5,a2-c4 at 92%: 17.2 -> 8.6 Mbit/s (share 2.7)
police,DECREASE,h5,c4-a8 at 100%: 8.6 -> 4.3 Mbit/s (share 2.7)
```

h5 is the greedy host. At first its link was only 75 % full, so no meter. Then it hit a link at 100 %. It got a meter at half its speed (16.2), then 8.6, then 4.3. The limit stays above its fair share of 2.7.

The old version (16 Nov) gave every client the same fixed 5 Mbit/s cap. That punished heavy users even on an empty network (TC9).

## 9. Job 4: steering traffic (rerouting and link failure)

### Rerouting (`run_te` in `app.py`, `choose_reroutes` and `best_path` in `logic.py`)

Simple version: if a road is over 80 % full, take the biggest car on it and send it down the emptiest road of the same length.

1. Find links at or above `te_high` = 80 % of capacity.
2. On each hot link, pick the heaviest flow. Only elephants (at least 10 % of capacity, 1 Mbit/s) are moved. Mice are never moved.
3. Search all equal-length paths and pick the least loaded one (`best_path`).
4. Install one rule per hop on the new path (`path_rules`), priority 40000. At most 2 moves per round, one per hot link, so the network does not flap.
5. The moved flow goes back to its old path (RESTORE) after 10 calm seconds (`hold`). Calm means the flow has ended (under 1 % of capacity) or the old link would stay under `te_low` = 50 % with the flow back on it. Our rules are deleted, and ONOS forwarding takes over again.

Real example from `results/runs/final/rep1/te_after/events.csv`:

```
te,REROUTE,h9>h27,c2-a7 at 82%: e3-a3-c2-a7-e7 -> e3-a3-c1-a7-e7 (max 51%)
te,REROUTE,h2>h26,c2-a7 at 100%: e1-a1-c2-a7-e7 -> e1-a2-c4-a8-e7 (max 45%)
```

The link c2-a7 was 82 % full. h9's flow was moved from core c2 to core c1, where the busiest link on the new path was only 51 % full.

The heart of `logic.choose_reroutes`, shortened:

```python
# hottest link first
for link in sorted((l for l, u in util.items() if u >= high), key=lambda l: -util[l]):
    candidates = [k for k, devs in by_pair.items()
                  if devs.get(a) == graph.get(a, {}).get(b) and k not in taken   # flows on this link
                  and rate[k] >= elephant * capacity]  # elephants only
    for key in sorted(candidates, key=lambda k: -rate[k]):  # biggest flow first
        if len(out) >= max_moves:
            return out  # at most 2 moves per round
        old = path_of(s, d, by_pair[key], graph)
        trial = dict(planned_util)
        for x, y in zip(old, old[1:]):
            # pretend it left its old path
            trial[(x, y)] = max(0.0, trial.get((x, y), 0) - frac)
        # emptiest path of the same length
        new, worst = best_path(s, d, graph, trial, frac, max_hops=len(old) - 1)
        if not new or new == old or worst >= high:
            continue  # no better path, try next flow
        ...
        out.append((key, old, new, link, worst))
        break  # one move per hot link
```

The trick in the middle: before it looks for a new path, it takes the flow's own load off its old path. Otherwise the old path would always look busy because of the flow we are trying to move. `worst >= high` refuses a move that would just make a new jam somewhere else.

### Link failure (`run_linkfail`)

1. Each round, compare the link list with the last round. A link that vanished is a candidate failure.
2. Check the switch port. If the port is really down, it is a failure (LINK_DOWN). If the port is still up, the link only vanished because ONOS lost its discovery packets on a saturated link (LINK_LOST). We learned this the hard way: ONOS drops a 10 Mbit/s link from its list when it is full. Treating that as a failure would move traffic for no reason.
3. Find flows whose path uses the dead link (`stranded_pairs`).
4. Move them to the shortest working path, heaviest first, adding each one's load before placing the next (`repath_targets`). Event: REPATH.

Real example from `results/runs/final/rep1/linkfail_after/events.csv`:

```
te,LINK_LOST,c2-a7,"LLDP lost but port up: congestion, not a failure"
te,LINK_DOWN,a2-e1,
te,REPATH,h4>h30,a2-e1 down: -> e1-a1-c2-a7-e8 (max 109%)
```

## 10. What we had before and what we have now

### Timeline

| Date | What happened |
|---|---|
| 16 Nov | First working app: rerouting, fixed 5 Mbit/s policing, fixed 2000 pkt/s flood rule. One run per scenario. Those runs live in `results/legacy_2026-11-16_raw/`. |
| 18 Nov | Config system, measurement from raw logs, repeats with mean and spread, the ddos scenario. |
| 21 Nov | `PLAN.md`, 22 research papers, first requirements check. |
| 22 Nov | Team call picks the new algorithms. |
| 24 Nov | Proposal coded and unit tested. New test cases TC8 to TC12. |
| 24 to 25 Nov | Overnight pipeline: 40 training runs, model training, all live tests with 3 repeats, k = 6 runs. |
| 25 Nov | CICDDoS2019 outside check, tables, slides (`slides/Task2_Slides.pdf`, 23 pages), cleanup, this document. |

### Old algorithms vs new algorithms

| Part | 16 Nov (old) | 22 Nov proposal (now) |
|---|---|---|
| Noticing a problem | one fixed limit for all hosts | own adaptive threshold per host + 3 rounds of TVC |
| Bandwidth | fixed 5 Mbit/s cap on every client | max-min fair share on the busy link, AIMD meters, only when a link is busy |
| DDoS detection | fixed rule: >= 2000 pkt/s and <= 200 B | XGBoost on 9 clues, with explanation |
| DDoS action | block or nothing | graded: normal, quarantine, block, with growing hold time |
| Rerouting | Hedera-style elephant rerouting | same, kept |
| Link failure | nothing | detect real failures, ignore LLDP loss, repath stranded flows |

Both versions are still in the code. `--police-mode fixed --detect-mode rule` runs the old behaviour, so we can compare them on the same traffic (TC9 and TC11).

### "Before" and "after" inside each test

This is a different "before and after". In every test, "app off" means ONOS forwarding alone. "App on" means ONOS plus our app. The handout asks for this comparison.

## 11. Every file and what it does

### The network and the app

| File | What it does in one line | Main parts |
|---|---|---|
| `network/fattree.py` | Builds the fat-tree for Mininet and the ONOS layout file | `plan` (lists switches, hosts, links), `FatTree`, `start_net`, `oversubscription`, `netcfg` |
| `controller/onos_client.py` | Small wrapper over the ONOS web API | `Onos._call`, `add_flows`, `add_meter`, `set_component` |
| `controller/app.py` | The control loop. Reads ONOS, runs the four jobs, writes logs | `App.snapshot`, `run_ddos_model`, `run_ddos_rule`, `run_police_adaptive`, `run_police_fixed`, `run_te`, `run_linkfail`, `step`, `run` |
| `controller/logic.py` | All the maths behind the decisions. No network calls, so it is easy to test | `RateWindow`, `best_path`, `choose_reroutes`, `police_actions`, `flood_suspects`, `stranded_pairs`, `repath_targets`, `Baseline`, `Monitor`, `max_min_share`, `aimd`, `flow_rule` |
| `controller/detect.py` | DDoS clues, model scoring and graded response | `FEATURES`, `host_features`, `dst_entropy`, `XGBModel`, `RuleModel`, `load_model`, `Mitigator` |
| `controller/config.py` | Every setting in one table with its default and meaning | `DEFAULTS`, `resolve`, `validate`, `parse_flows`, `save` |
| `configs/k6.json`, `configs/k8.json` | Settings for the bigger fat-trees | |
| `configs/onos-netcfg.json` | Positions of switches and hosts for the ONOS web GUI | |

### Running tests and collecting data

| File | What it does |
|---|---|
| `start.sh` | The easy way in: a menu that checks the machine, sets up Docker and ONOS, and runs tests, replay, demo or experiments |
| `run.sh` | The engine under start.sh. Starts Mininet in Docker, refuses to run two jobs at once |
| `tools/Dockerfile.mininet` | Builds the `mininet-studio` image on a teammate's machine |
| `tools/package.sh`, `tools/make_pdf.py` | Build `DCN_Task2.zip` and this PDF |
| `network/bringup.py` | Checks the network comes up: runs pingall, compares ONOS device, link and host counts to the plan, and checks that switches support meters |
| `network/traffic.py` | Plans who sends what to whom in each scenario. Builds the iperf and ping commands |
| `network/experiment.py` | Runs each scenario app off, then app on, with the same traffic. Repeats with a fresh Mininet each time |
| `network/collect.py` | Makes the 40 labelled training runs for the detector |
| `network/budget.py` | Pen-and-paper check: how much traffic each edge switch pushes into the fabric in each test, before and after the app acts |

### Turning logs into results

| File | What it does |
|---|---|
| `analysis/measure.py` | Reads raw iperf and ping logs and events, computes goodput, loss, Jain, RTT, detection time, outage and more |
| `analysis/analyse.py` | Draws timeline and bar figures from a run folder |
| `analysis/report_tables.py` | Builds `results/RESULTS.md` and the LaTeX tables for the slides from the raw logs |
| `analysis/train.py` | Trains and compares the four detectors (TC10). Writes `models/xgb.json`, `models/report.md`, `models/metrics.json` |
| `analysis/cic2019.py` | Converts CICDDoS2019 into our 9 clues and scores it with our model |
| `dashboard/dashboard.py`, `dashboard/dashboard.html`, `dashboard/app.js` | The dashboard: Live, Replay and Results views (section 18) |
| `dashboard/demo.py` | Live demo driver inside the Mininet container. Keeps the fat-tree and `app.py` running and carries out the dashboard buttons |
| `dashboard/demo_cmds.py` | Checks every button command: host exists, action known, rates capped |
| `network/syncount.py` | TC13: counts the hping3 flood reaching the victim, writes it in iperf's log format |

### Tests and documents

| File | What it is |
|---|---|
| `tests/test_logic.py` | 62 offline tests: topology, rerouting, policing, flood rule, rates, config, scenarios, measurement |
| `tests/test_algorithms.py` | 46 offline tests: link failure, threshold, fair share, features, models, mitigation, new scenarios, full app decisions with a fake ONOS |
| `tests/test_dashboard.py` | 25 offline tests for the dashboard and demo commands |
| `docs/history/PLAN.md`, `docs/history/TEAM_GUIDE.md` | Project plan and full team guide |
| `docs/HOW_TO_RUN.md` | Commands for every step |
| `docs/history/REQUIREMENTS_CHECK.md` | Every handout requirement and where we meet it |
| `results/RESULTS.md` | All final result tables |

## 12. How one test runs

What `./run.sh experiment --scenario ddos --repeats 3` does, step by step:

1. `run.sh` checks no other Mininet job is running, then starts the `mininet-studio` Docker container with full network access.
2. Inside, `mn -c` cleans any old network.
3. `experiment.py` reads the settings (`config.py`), saves them to `results/runs/<tag>/config.json` so the run can be repeated exactly.
4. It builds the fat-tree and connects it to ONOS. It waits 15 s so ONOS can discover every switch and host.
5. App off phase. Start iperf servers on receivers. Start one ping as the probe. Start iperf clients with the planned rates and packet sizes. Flooders start 10 s later. Everything runs for 40 s. ONOS forwarding alone handles it.
6. Wait for the network to go quiet so old rules expire.
7. App on phase. Same traffic, but `app.py` runs alongside and acts every 2 s.
8. Save everything in `rep1/ddos_before/` and `rep1/ddos_after/`: one iperf log per flow, the ping log, `meta.json` (who sent what, start time), and the app's `events.csv`, `state.json`, `features.csv`, `loop.csv`.
9. Stop Mininet, start a fresh one, do rep 2 and rep 3.
10. `measure.py` reads the raw logs and writes `summary_mean_std.csv` and `summary.md`. `report_tables.py` collects every scenario into `results/RESULTS.md`.

The traffic is iperf in UDP mode, so it keeps sending at a set rate even when packets are lost. That makes loss visible. Floods are iperf with 64-byte payloads at 4 Mbit/s, about 8000 packets a second. All attack traffic stays inside the emulated network on the laptop.

## 13. The 13 test cases

| TC | Name | What we throw at the network | What should happen |
|---|---|---|---|
| TC1 | `te` | six 4 Mbit/s flows that ONOS happens to pile onto the same core links | flows move to empty paths |
| TC2 | `police` | h5 sends 30 Mbit/s, h6 and h7 send 3 Mbit/s each | h5 is limited, small users recover |
| TC3 | `te+police` | both at once | both fixes work together |
| TC4 | `ddos` | h11 and h15 flood server h25. h17, h18 are real clients. h21 moves a big file at 30 Mbit/s as a trap for false positives | flooders blocked, h21 left alone |
| TC5 | `ddos+te` | flood plus congestion | |
| TC6 | `ddos+police` | flood plus greedy host | |
| TC7 | `ddos+te+police` | everything at once | |
| TC8 | `linkfail` | TC1 traffic, then link e1-a2 dies at 20 s | stranded flows repathed |
| TC9 | `burst` | a heavy user on a quiet network, and a bursty user | nobody gets metered without reason |
| TC10 | detector comparison | offline, the 40 training runs | XGBoost beats the fixed rule |
| TC11 | `hard` | a slow flood at 1500 pkt/s (under the old 2000 rule), a flood split over 4 hosts at 700 pkt/s each, and an innocent VoIP host sending small packets at 3100 pkt/s | catch both floods, spare the VoIP host |
| TC12 | k = 6 | TC1, TC4, TC7 on 45 switches and 54 hosts | same code still works, loop stays fast |
| TC13 | `hping` | the Alamri paper's hping3 test scaled down 50x: h4 floods h9 at 10 Mbit/s, h1 and h2 normal (1 run, 28 Nov) | flood blocked, h1, h2 and h9 untouched |

## 14. Results, explained

All numbers are mean ± standard deviation over 3 repeats. The ± tells you how much the result wobbled between repeats. Full tables: `results/RESULTS.md`.

### TC1 rerouting

| | App off | App on |
|---|---|---|
| Goodput (Mbit/s) | 17.90 ± 0.65 | 20.98 ± 2.79 |
| Loss (%) | 32.52 ± 2.50 | 19.30 ± 11.91 |
| Jain index | 0.849 | 0.932 |
| Ping RTT (ms) | 667.4 | 338.1 |

More data arrives, a third less is lost, and ping time halves. Loss wobbles a lot with the app on (± 11.91) because which flows collide depends on timing.

### TC2 policing

| | App off | App on |
|---|---|---|
| Jain index | 0.424 | 0.933 |
| Loss (%) | 75.91 | 41.38 |
| Worst flow (Mbit/s) | 0.41 | 2.62 |

Without the app, h5 crushes everyone and the worst flow gets 0.41 Mbit/s. With it, fairness goes from 0.42 to 0.93 and the worst flow gets 6 times more.

### TC3 both

Goodput 21.03 -> 28.19 Mbit/s. Probe ping loss 62.50 % -> 17.08 %.

### TC4 DDoS

| | App off | App on |
|---|---|---|
| Flood reaching the victim (Mbit/s) | 6.04 | 0.32 ± 0.24 |
| Time to detect (s) | none | 6.47 ± 1.18 |
| Flooders stopped | 0 | 2 |
| False positives | 0 | 0 |

The flood reaching the server drops by about 95 %. Detection takes about 6.5 s. Three rounds of TVC at 2 s each is 6 s, then the next round acts. The big-file user h21 was never blocked.

### TC5, TC6, TC7 combined

| Test | Flood at victim off -> on | Goodput off -> on | Detect | False pos. |
|---|---|---|---|---|
| TC5 ddos+te | 3.70 -> 0.10 | 19.00 -> 22.84 | 5.86 s | 0 |
| TC6 ddos+police | 4.37 -> 0.16 | 10.20 -> 14.33 (Jain 0.50 -> 0.94) | 5.19 s | 0 |
| TC7 all three | 2.47 -> 0.13 | 20.94 -> 24.26 (Jain 0.49 -> 0.93) | 7.17 s | 0 |

The three jobs do not fight each other. Block rules beat meters, meters beat reroutes, as set by the priorities in section 4.

### TC8 link failure

| | App off | App on |
|---|---|---|
| Goodput (Mbit/s) | 16.73 | 17.36 |
| Loss (%) | 33.49 | 29.64 |
| Outage (s) | 0.33 ± 0.58 | 1.67 ± 1.53 |
| Repath time (s) | none | 1.15 ± 0.07 |

This one is worse with the app on, and we say so on the Limits slide. A repath takes 1.15 s and an outage averages 1.67 s, against 0.33 s for plain ONOS. Our best guess at the cause: our reroute rules are permanent, so traffic on them keeps going into the dead link until our next round moves it, while ONOS repairs its own short-lived rules faster. We have not proven this. The large ± means outage varied a lot between the 3 repeats.

### TC9 and TC11: old algorithms vs new (app on in both)

| | Old (16 Nov) | New (now) |
|---|---|---|
| TC9 heavy user goodput (Mbit/s) | 4.86 | 6.29 |
| TC9 hosts metered | 2 | 0 |
| TC11 flood reaching victims (Mbit/s) | 2.33 | 0.23 |
| TC11 flooders stopped | 0 | 5 |
| TC11 false positives | 1 | 0 |
| TC11 VoIP goodput (Mbit/s) | 0.00 | 3.15 |

The old fixed rule missed both clever floods. A flood at 1500 pkt/s is under its 2000 line, and a flood split over 4 hosts keeps each one small. Worse, it blocked the innocent VoIP host, because VoIP also sends many small packets. The new detector caught all 5 flooders and left VoIP alone. In TC9 the old fixed cap cut the heavy user to 4.86 Mbit/s on a quiet network for no reason.

### TC10 detector comparison (offline)

| Detector | Precision | Recall | F1 | False alarm rate |
|---|---|---|---|---|
| fixed rule | 0.578 | 0.373 | 0.454 | 2.69 % |
| entropy | 0.209 | 0.551 | 0.303 | 20.56 % |
| random forest | 0.945 | 0.923 | 0.934 | 0.53 % |
| XGBoost | 0.997 | 0.996 | 0.997 | 0.03 % |

Precision: of the hosts we called attackers, how many really were. Recall: of the real attackers, how many we caught. F1 combines both. XGBoost wins on all four. The clues it used most were avg_bytes, fan_in and dst_share.

### Outside check on CICDDoS2019

The model never saw this dataset. CIC runs at hundreds of Mbit/s and our links run at 10, so this is a hard exam.

| Day | Fixed rule F1 | Our model F1 | Model false alarm rate |
|---|---|---|---|
| 01-12 | 0.05 | 0.73 | 2.8 % |
| 03-11 | 0.21 | 0.66 | 4.1 % |

It catches DNS, LDAP, MSSQL, NTP, SNMP and SSDP floods well. It misses NetBIOS and Portmap almost completely and is weak on UDPLag. On the 01-12 Syn file it raised false alarms on 69 % of normal rows. Details: `models/cic2019_check_01-12.md` and `models/cic2019_check_03-11.md`.

### TC13: the Alamri hping3 test, scaled down 50 times (run on ONOS 28 Nov, 1 run)

The XGBoost paper we based the detector on (Alamri, A1) tested with hping3: h1 and h2 send normal traffic to h9, then h4 floods h9 after 5 s at up to 500 Mb/s. Our fabric links are 10 Mbit/s, so we copy the same layout and divide the rate by 50: 500 / 50 = 10 Mbit/s, enough to fill a fabric link.

| | Our iperf flood (TC4) | TC13, UDP mode (default) | TC13, SYN mode (option) |
|---|---|---|---|
| Tool | iperf | hping3 `--udp -d 64` | hping3 `-S` |
| Packet on the wire | 106 B | 106 B | 54 B |
| Rate asked | 4 Mbit/s per flooder | 10 Mbit/s | 10 Mbit/s |
| Hosts | h11, h15 -> h25 | h4 -> h9, h1 and h2 normal | same |

UDP mode makes the same packets as our iperf floods. Only the tool, the rate and the hosts change, which is what the paper did. SYN mode is a new attack type (layer 4, TCP handshake) that our live tests have never covered.

hping3 writes no log at the receiver. `syncount.py` runs on the victim, reads its kernel counters once a second (UDP packets to a port nobody listens on, or TCP segments for SYN), and writes them in iperf's format, so `measure.py` reads them like any other flow.

Checked first (26 Nov): hping3 is in the Mininet image, 5 unit tests pass, and a two-host check on a plain switch measured 8.8 Mbit/s for UDP mode (10,400 pkt/s) and 7.8 Mbit/s for SYN mode (18,000 pkt/s). hping3's timing runs a little slower than asked.

Run on ONOS (28 Nov, UDP mode, `results/runs/tc13_hping`, 1 run so no ± yet):

| Metric | App off | App on |
|---|---|---|
| Flood reaching victim (Mbit/s) | 5.58 | 0.00 |
| Detection (s) | - | 6.15 |
| Flooders stopped | 0 | 1 |
| False positives | 0 | 0 |
| Loss of h1, h2 (%) | 28.45 | 0.00 |
| Ping RTT h3 to h9 (ms) | 121.4 | 35.5 |
| Ping loss (%) | 25.00 | 2.50 |

What happened: the app saw h4 at about 9,300 packets per second of 106-byte packets, scored it P = 1.00 with the XGBoost model, and installed one drop rule for h4 on edge switch e1 about 6 seconds after the flood began. From then on nothing from h4 reached h9, and h1 and h2 went back to their full 2 Mbit/s with no loss. No normal host was blocked. Figure: `results/runs/tc13_hping/plots/hping_timeline_rep1.png`. The detection time matches TC4 (6.47 s), so the detector treats a different flood tool the same way. Still open: 3 repeats, and SYN mode:

```
./run.sh experiment --scenario hping --repeats 3 --tag tc13_hping3   # 3 repeats, about 8 min
./run.sh experiment --scenario hping --hping-mode syn --tag tc13_syn  # TCP SYN flood
```

### Datasets we checked and did not use: Mendeley SDN-DDoS (Hirsi et al., 2024)

A public "SDN-DDoS Traffic Dataset" (Mendeley Data, DOI 10.17632/b7vw628825.1, 1,048,575 rows) looked like a second outside check. It cannot be used:

| Check | Found |
|---|---|
| Labels | exactly 50 % attack, 50 % normal |
| Protocols | ICMP, TCP and UDP each exactly one third of each label |
| Attack vs normal | the same median on every column |
| Packet size | median about 5,700 bytes, but Ethernet carries at most 1,500 |
| Negative values | 88 % of rows have negative bytes per flow |
| Can anything learn the labels? | XGBoost on all 25 columns, 5-fold: ROC AUC 0.50 every time (a coin flip) |

The labels have no link to the traffic, so any detector scores about 50 % on it. Its rows also have no timestamps, so our 9 clues (growth, time over threshold, fan-in) cannot be built from it. This is why we trust CICDDoS2019 and our own Mininet data.

### TC12 bigger network (k = 4 vs k = 6)

| Test | Loop round k=4 -> k=6 (ms) | Rules k=4 -> k=6 | Goodput k=4 -> k=6 |
|---|---|---|---|
| TC1 te | 32.1 -> 57.5 | 25 -> 45 | 20.98 -> 23.78 |
| TC4 ddos | 27.6 -> 44.1 | 2 -> 2 | detection 6.47 -> 6.49 s |
| TC7 all | 87.6 -> 115.3 | 153 -> 180 | 24.26 -> 35.07 |

The network has more than twice the switches, and one round of thinking takes at most 115 ms. That is far under the 2 s poll. False positives stayed at 0 in every k = 6 run.

## 15. Reading the raw outputs

### events.csv

Columns: `time,feature,event,subject,detail`. One line per decision.

| Event | Job | Meaning |
|---|---|---|
| START | app | app started, with its modes |
| NORMAL | ddos | flagged but the model said innocent |
| QUARANTINE | ddos | slowed to 1 Mbit/s |
| BLOCK / UNBLOCK | ddos | dropped at its edge port / let back in |
| METER / NO_METER | police | speed limit added / checked and not needed |
| DECREASE | police | limit halved |
| RELEASE | police | limit removed |
| REROUTE / RESTORE | te | flow moved / moved back |
| LINK_DOWN / LINK_UP | te | real failure / recovery |
| LINK_LOST | te | link vanished but port is up, ignored |
| REPATH | te | stranded flow moved off a dead link |
| OVERRIDE | app | a human pressed a dashboard button |

Across the 10 scenarios of `final/rep1` there were 37 REROUTE, 25 METER, 20 NO_METER, 73 DECREASE, 2 LINK_DOWN and 3 REPATH events.

### features.csv

One row per host per round. Columns: time, host, the 9 clues, then `tvc`, `thr_mbps`, `thr_pps`, `status`, `dst_entropy`, `main_is_top`. This is the file the detector was trained on.

### state.json

The live picture the dashboard shows: link loads, every host's speed, threshold, TVC, score and reason, who is moved, metered, blocked, quarantined or trusted, and the last 30 events.

### loop.csv

How long each round took and how many rules it installed. TC12 uses it.

### Summary files

Each run folder has `summary_mean_std.csv` and `summary.md`. `results/RESULTS.md` collects them all. The slides tables come from the same script, so slides and results always match.

## 16. How we know it is complete

### Offline tests: 138 pass

```
./run.sh test
138 passed in 4.20s        (run 25 Nov 2026, 21:35: 108 system + 25 dashboard + 5 hping)
```

They check every decision with fake ONOS data, so they run in 2 seconds without Mininet:

| Group | Tests | Example |
|---|---|---|
| Topology and its numbers | 8 | 20 switches, 4 core paths between pods, 20:1 oversubscription |
| Rerouting | 8 | mice never moved, no move when every path is full |
| Policing (old and new) and fair share | 7 | water filling, AIMD, hold and release |
| Threshold and TVC | 8 | a burst under 3 rounds is never flagged |
| Flood rule, features, models, mitigation | 10 | the plain-Python tree walker scores a known model exactly, hold doubles on repeat |
| Link failure | 5 | repath avoids the dead link, vanished link with port up is not a failure |
| Scenarios and config | 31 | every combined scenario plans without two roles on one host |
| Measurement | 12 | iperf parsing on real logs, Jain index, outage |
| Full app decisions with a fake ONOS | 13 | heavy user on a quiet network is not metered, flood blocked at ingress then released |
| Config wiring, rule JSON, training labels | 4 | the app takes its thresholds from config.py |
| Old 16 Nov results still re-analyse | 2 | |
| hping3 scenario (TC13) | 5 | 10 Mbit/s gives `-i u85`, the counter log parses like iperf |
| Dashboard and demo commands | 25 | a flood above 8 Mbit/s or an unknown host is refused, an old state.json is never shown as live |

### Live tests: every scenario, 3 repeats

- `results/runs/final`: TC1 to TC9 and TC11, app off and on, 3 repeats each.
- `results/runs/final_old`: TC9 and TC11 with the old algorithms, 3 repeats.
- `results/runs/k6`: TC12, 3 repeats.
- `results/datasets/data_full`: the 40 training runs for TC10.
- Every table in `results/RESULTS.md` is rebuilt from these raw logs by `report_tables.py`. Nobody typed a number in by hand.

### Outside check

The detector was scored on two days of CICDDoS2019, a dataset it never saw.

### Handout requirements

`docs/history/REQUIREMENTS_CHECK.md` lists all 15. Thirteen are met with evidence. Requirement 6 (live demo) is ready but not rehearsed. Requirement 13 (one Canvas submission per group) is not done yet.

## 17. Honest weak spots

- TC8: our app makes a link outage longer (1.67 s vs 0.33 s).
- Detection takes 5 to 7 seconds. A flood gets through for that long.
- The CIC outside check misses NetBIOS and Portmap, and raised many false alarms on one Syn file.
- 3 repeats is a small number. Some ± values are large (TC1 loss, TC8 outage).
- Everything is emulated on one laptop with 10 Mbit/s links. Real switches and real speeds were not tested.
- `fair_cap` is 0.8. The proposal text says 1.0. One test gave Jain 0.916 at 0.8 vs 0.863 at 1.0, so we kept 0.8.

## 18. How to run everything (with or without Docker)

The easy way: `./start.sh` opens a menu. Or call it directly:

```
./start.sh check      # what is installed, what is missing
./start.sh setup      # build the Mininet image (first time), start ONOS
./start.sh test       # 138 offline tests, needs only python3 + pytest
./start.sh replay     # dashboard with recorded runs, no network needed
./start.sh demo       # live demo with buttons
./start.sh run ddos   # one experiment, app off then on
./start.sh results    # rebuild RESULTS.md and this PDF from the raw logs
```

Live runs need Docker, Open vSwitch on the host (`sudo apt install openvswitch-switch`) and ONOS. The rest of this section is what start.sh does underneath.

ONOS must be running first:

```
docker start onos
curl -s -o /dev/null -w '%{http_code}\n' -u onos:rocks http://127.0.0.1:8181/onos/v1/devices    # want 200
```

Then, from `task2/`:

```
./run.sh test                                         # 138 offline tests, 4 s
./run.sh bringup                                      # network comes up, pingall
./run.sh experiment --scenario ddos                   # one scenario, app off then on
./run.sh experiment --scenario all --repeats 3        # everything (long, mains power only)
./run.sh train results/datasets/data_full             # retrain the detector
./run.sh report_tables                              # rebuild RESULTS.md and slide tables
./run.sh dashboard                                    # dashboard (Replay + Results) on http://127.0.0.1:8000
./run.sh demo                                         # live demo with buttons (needs ONOS, mains power)
```

### Running without Docker (a friend's laptop)

Docker only packages two things: Mininet and ONOS. Both also install straight onto Ubuntu 22.04 or 24.04, and the scripts handle that. `run.sh` checks for the `mininet-studio` Docker image. If it is missing, it switches to native mode on its own and runs the Mininet scripts with `sudo`. It asks for the password once.

One-time install on the friend's machine:

```
sudo apt update
sudo apt install -y mininet openvswitch-switch iperf python3-pytest python3-matplotlib openjdk-11-jdk curl
sudo systemctl start openvswitch-switch
```

ONOS without Docker: `./start.sh setup` downloads the official ONOS 2.7.0 release (380 MB, from Maven Central) next to the `task2` folder and starts it. ONOS 2.7 needs Java 11. If `java -version` shows a different version, point it at 11 first:

```
export JAVA_HOME=/usr/lib/jvm/java-11-openjdk-amd64 PATH=$JAVA_HOME/bin:$PATH
```

Then the commands are the same as with Docker:

```
cd task2
./start.sh check      # shows "Mininet installed on this machine (native mode)"
./start.sh setup      # downloads and starts ONOS
./start.sh demo       # asks for the sudo password, then opens the dashboard
./start.sh run ddos   # one experiment, natively
```

To force a mode: `DCN_NATIVE=1 ./start.sh demo` (native) or `DCN_NATIVE=0` (Docker). Results written as root are given back to the user at the end of each run.

Without Linux at all (Windows or Mac): use an Ubuntu VM in VirtualBox with at least 4 GB RAM and 2 CPUs. WSL2 usually lacks the Open vSwitch kernel module. `./start.sh test` and `./start.sh replay` work on any machine with Python 3 and pytest.

Native mode is new. Its detection has been checked: with Docker hidden, `run.sh` picks native mode and `start.sh check` offers the ONOS tarball. A full native run on a friend's machine has not been done yet.

### What needs what

| Command | Needs | Laptop on battery? |
|---|---|---|
| `./start.sh test` | Python 3, pytest | fine, 4 seconds |
| `./start.sh replay` | Python 3 | fine, light |
| `./start.sh results` | Python 3, markdown, playwright | fine |
| `./start.sh demo` | Mininet (Docker or native), Open vSwitch, ONOS | mains power. ONOS alone uses about 1.5 GB RAM and a steady CPU load |
| `./start.sh run SCEN` | same as demo | mains power, about 3 min per scenario |
| `./start.sh all` | same as demo | mains power only, about 2 hours |

### Under the hood

If ONOS answers 200 but shows 0 devices and `docker logs onos` says "Class is not registered", recreate the container:

```
docker rm -f onos && docker run -d --name onos -p 8181:8181 -p 6653:6653 -p 8101:8101 -e ONOS_APPS=drivers,openflow,fwd,gui2 onosproject/onos:2.7.0
```

### The dashboard

Open http://127.0.0.1:8000 after either command. It has three tabs.

- Replay plays back a real recorded run from `results/runs/final`, `final_old` or `k6`. Pick a test and a repeat, press play. The fat-tree map shows flows, blocked hosts and reroutes as they happened. "Why it reacted" shows the chain for a host, for example in TC4: h15 floods h25, its rate crosses its threshold, TVC reaches 3, model scores P = 1.00, BLOCK at e4, flood at the victim falls. The app off and app on goodput graphs sit side by side. Replay works without ONOS or Mininet. Link load over time was never recorded, so the map shows a link percentage only where an app event reported one. The page says so.
- Live is for `./run.sh demo`. Buttons start a flood from chosen hosts, a greedy host, congestion, a link failure, or a whole test scenario, and the map and decision list update every round. Every command is checked first: flood at most 8 Mbit/s, greedy at most 50, at most 24 flows. Ctrl-C stops the demo and cleans up flows, links and app rules.
- Results shows the result tables as charts and lists the weak spots, including the TC8 outage and the missed CIC attack families.

Live mode has not yet been tried on the real network. The first test on mains power: `./run.sh demo`, then the TC4 flood scenario. h11 and h15 should get BLOCK events and show as blocked on the map.

## 19. How to read the dashboard

Start it with `./start.sh replay` (recorded runs, works on battery) or `./start.sh demo` (live, mains power). Open http://127.0.0.1:8000. The numbered arrows on each picture match the numbered lists under it.

### Replay view (recorded TC4 DDoS run, paused at 33.7 s)

![Replay view](guide_img/dash_replay.png)

1. Tabs. Live, Replay and Results. Keys 1, 2 and 3 switch between them.
2. Data source. RECORDED (amber) means a real saved run, with its folder and date next to it. In live mode this says LIVE (green), or NO LIVE DATA (red) when nothing is running. Old data is never shown as live.
3. Headline numbers at the moment the playhead is on. From left: goodput of the measured flows, flood reaching the victim h25, hosts blocked or metered right now, flow pairs moved by rerouting, and the steady goodput of the whole phase.
4. The fat-tree. Top row c1 to c4 are core switches, then a1 to a8 (aggregation), e1 to e8 (edge), and h1 to h32 (hosts) at the bottom. Lines are cables.
5. A blocked host. Red circle, the word "blocked" and a red × on its cable. Its edge switch now drops everything it sends. Here h11 and h15 are blocked.
6. Red outline on a switch. This is where the drop rule sits: h11's BLOCK is on e3, h15's on e4.
7. Arcs under the hosts. One arc per flow, from sender to receiver. They show the goodput measured at the receiver. Red dotted arcs are flood flows.
8. Legend. Moving dots show a path from a REROUTE or REPATH event. A link percentage is the load an app event reported. Replay cannot colour every link over time, because the runs never logged link load each second. The page says this.
9. Play and pause.
10. Scrubber. Drag to jump to any second of the 40-second phase.
11. Clock. Seconds since the phase started.
12. Speed. 1x, 2x, 4x or 8x.
13. Map phase. "app off" draws the run without our app, "app on" with it. Same traffic in both.
14. Host panel. Click any host on the map. It shows the host's rate against its own threshold (Mbit/s and pkt/s), its TVC count, the model's attack probability P, any meter, its average packet size, the top 3 clues the model used, and a small graph of its rate.
15. App off graph: goodput of every flow over time, with ONOS alone. Read it with the close-up below.
16. App on graph: the same traffic with our app.
17. Recorded run picker. Choose the set (`final`, `final_old` for the old algorithms, `k6` for the big fat-tree), the repeat (rep1 to rep3) and the test case.
18. Why it reacted. One chip per host the app looked at. "spared" means the model said normal, red means BLOCK. Click a chip to see its chain: h15 floods h25, rate crosses its adaptive threshold, TVC reaches 3, model scores P = 1.00, BLOCK at e4, flood at h25 falls. The times on the right (+3.1 s and so on) are the gaps between steps.
19. Decisions so far. Every line of `events.csv` up to the playhead, newest first, coloured by job.

### Reading a goodput graph (close-up of the App on graph above)

![Goodput chart](guide_img/dash_chart.png)

1. Which phase this is: app on or app off, and which run folder.
2. Summary numbers for the phase: steady goodput, loss, Jain fairness and ping RTT. Second line: flood reaching the victim, detection time, flooders stopped.
3. Up the side: goodput in Mbit/s, measured at the receiver by iperf every second.
4. Along the bottom: seconds since the phase started.
5. The two legit clients h17 and h18 (white and light blue, about 2 Mbit/s each). Flat lines mean the flood did not hurt them.
6. The 30 Mbit/s bulk user h21. It is above the top of the chart, so its line sits at the top edge ("off the scale" in the legend). It is the false-positive trap, and it is never blocked.
7. Dashed line: the moment the flood starts.
8. BLOCK markers and the two red flood lines. Each flood line drops to 0 right after its BLOCK, because the flood no longer reaches h25.
9. The white vertical line is the playhead. It moves as the replay plays.
10. Legend: one colour per flow. "legit" are normal users, "flood" are attackers.
11. Grey band: the first 15 s of settle time. The steady numbers in (2) leave it out, because traffic is still ramping up.

Compare 15 and 16 in the Replay view. With the app off, the red flood lines stay up for the whole phase, about 6 Mbit/s of junk reaching the victim. With the app on, they fall to 0 about 7 s after the flood starts.

### Live view (`./start.sh demo`)

This picture was made with a test state file, so the page could be drawn on battery. On a real run the same parts fill with live data every 2 seconds.

![Live view](guide_img/dash_live.png)

1. LIVE (green). The app's `state.json` is fresh. The top right corner says how old it is and whether the demo driver is on.
2. Live headline numbers: normal users' goodput at the victim, flood reaching it, the hottest link, hosts blocked, quarantined or metered, and flows moved by rerouting.
3. Link colours, read from ONOS port counters. Orange to red means busy, and the label gives the load in percent. A link marked "× down" has failed.
4. Moving dots run along the real path of each flow, read from the rules installed in the switches. Teal dots mean the flow was moved by rerouting.
5. Blocked host (red), as in Replay.
6. Arcs under the hosts: goodput at each receiver.
7. Action list. Scenarios, DDoS flood, Greedy user, Elephant flows, Normal users, VoIP-like host, Ping probe, Link failure. Each one opens a small form (sender, receiver, rate, packet size, length).
8. One-click scenarios. TC4 flood, TC1 congestion, TC2 greedy host, TC11 hard floods, TC8 link failure. Each starts the same traffic as that test case on the live network.
9. Running traffic. Every flow now running with its current goodput. The × stops one flow.
10. Stop all traffic stops every flow. Reset network stops every flow and brings every failed link back up.
11. Host panel. Click a host for its numbers, plus three override buttons: Trust (the app stops scoring it and lifts any block), Untrust, and Unblock. Each press shows up as an OVERRIDE event.
12. Goodput at the receivers over the last 2 minutes, with app decisions marked on it (BLOCK, REROUTE).
13. Probe round-trip time. Start a Ping probe, or the TC4 scenario, to see how fast the victim answers.
14. Why it reacted. The live chain for the selected host or flow. In the picture: 1 flow crosses the core, link c2-a7 hits 100 %, REROUTE h1>h25 onto a path whose busiest link peaks at 55 %.
15. Decisions: `events.csv`, newest first.

Every button is checked by the server before anything runs. The host must exist, the action must be known, a flood is capped at 8 Mbit/s and a greedy host at 50, with at most 24 flows. A refused command shows a red message.

A good live demo, in order:

1. `./start.sh demo` on mains power. Wait about 30 s until the map fills in.
2. Scenarios, then TC1 congestion. Watch a link turn red, then a REROUTE and teal dots on the new path.
3. Stop all traffic. Then Scenarios, then TC4 flood. After about 7 s h11 and h15 turn red, BLOCK appears, and the flood line falls.
4. Click h15, then Unblock. An OVERRIDE event appears. The app blocks it again a few rounds later if it keeps flooding.
5. Link failure on e1-a2. The link shows "× down" and REPATH appears.
6. Ctrl-C in the terminal stops everything and cleans up.

### Results view

![Results view](guide_img/dash_results.png)

1. Weak spots. Every result where the app, the new algorithms or the bigger network did worse, every change smaller than the spread between the 3 repeats, and every attack type the detector missed in the outside check. A rule picks them, not a person.
2. The test cases. Click one for its app off vs app on charts with ± error bars.
3. Why the row is listed. Here: TC8's goodput change is smaller than the spread of the repeats, so it is not a real gain.
4. The metric.
5. The values. Mean ± standard deviation for app off and app on (or k = 4 and k = 6).

## 20. The folder after cleanup

```
task2/
  README.md                start here: rubric map, how to run, every file
  start.sh                 menu: check, setup, test, replay, demo, run, results
  run.sh                   runs any script by name (./run.sh experiment, ./run.sh budget ...)
  controller/              the SDN app: app.py logic.py detect.py onos_client.py config.py
  network/                 fat-tree and traffic: fattree.py traffic.py syncount.py bringup.py
                           experiment.py collect.py budget.py
  analysis/                logs to numbers: measure.py analyse.py report_tables.py train.py cic2019.py
  dashboard/               dashboard.py dashboard.html app.js fonts/, live demo demo.py demo_cmds.py
  tools/                   package.sh make_pdf.py Dockerfile.mininet, overnight pipeline, CIC fetch
  configs/                 onos-netcfg.json (ONOS GUI layout), k6.json, k8.json
  models/                  xgb.json (the detector), report.md, metrics.json, CIC checks
  tests/                   test_logic test_algorithms test_dashboard test_hping (138 tests)
  docs/                    this file, HOW_TO_RUN, guide_img/, progress/
  docs/history/            PLAN, TEAM_GUIDE, REQUIREMENTS_CHECK (older, kept for the record)
  slides/                  Task2_Slides.tex and .pdf, build_task2.sh, fig_task2/
  results/
    RESULTS.md             all result tables (report_tables.py writes it, the dashboard reads it)
    runs/final  final_old  k6        the final live runs (3 repeats each)
    runs/tc13_hping                  TC13, hping3 flood (Alamri test scaled down)
    runs/legacy_2026-11-16           the 16 Nov first-version runs, re-analysed
    legacy_2026-11-16_raw/           the 16 Nov first-version run files
    datasets/data_full  cic2019      training data and the converted CIC dataset
    logs/                            overnight pipeline, CIC fetch and bring-up logs
  _archive/                old backups, dev and failed runs (not in git, not used by anything)
```

`run.sh` puts `controller/`, `network/`, `analysis/` and `dashboard/` on `PYTHONPATH`, so the modules still import each other by plain name (`import config`). Run every script through it from `task2/`. The cleanup moved files and deleted only Python caches.

## 21. What is left

1. All three members read `slides/Task2_Slides.pdf`.
2. Rehearse the live demo (Live demo slide), on mains power.
3. One member submits the code and slides on Canvas.
4. Ask the instructor which deadline counts: the handout says 20 Nov, Canvas says Fri 4 Dec 14:30 PKT.
