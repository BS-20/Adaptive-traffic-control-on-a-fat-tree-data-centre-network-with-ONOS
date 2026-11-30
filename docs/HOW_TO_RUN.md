# How to run Task 2

All commands run from this folder:

```bash
cd "/media/azyan/New Volume/University/SEM 5/DCN/Project/task2"
```

No sudo is needed. Mininet runs inside the `mininet-studio` Docker image, and your user is in the `docker` group.

## 1. Start ONOS once per boot

```bash
docker start onos
```

Wait about a minute, then check it answers (prints `200`):

```bash
curl -s -o /dev/null -w "%{http_code}\n" -u onos:rocks http://127.0.0.1:8181/onos/v1/devices
```

## 2. The commands

| Command | What it does | Time |
|---|---|---|
| `./run.sh test` | 138 offline tests (everything in `tests/`). No ONOS, no Mininet | 5 s |
| `./run.sh bringup` | Fat-tree up, ONOS discovery check, pingall, meter probe | 1 min |
| `./run.sh bringup --cli` | Same, then the Mininet CLI for poking around | |
| `./run.sh experiment --scenario ddos` | One scenario, one run, app off then app on | 2.5 min |
| `./run.sh experiment --scenario all --repeats 3 --tag final` | Every scenario 3 times, mean and spread | about 22 min |
| `./run.sh analyse results/runs/final` | Rebuilds every table and figure from the raw logs | 5 s |
| `./run.sh analyse --legacy results` | Figures from the 16 Nov single runs | 5 s |
| `./run.sh config --help` | Lists every parameter with its default | |
| `./run.sh fattree --summary --k 6` | Switch, host and oversubscription numbers for any topology | |

Run one Mininet job at a time. `run.sh` refuses to start a second one, because each run calls `mn -c`. On battery, prefer single scenarios over the 22-minute full run.

The command for the final numbers:

```bash
./run.sh experiment --scenario all --repeats 3 --tag final && ./run.sh analyse results/runs/final
```

## 3. Where results go

Nothing ever overwrites `results/` files from 16 Nov. Each run gets a new folder:

```
results/runs/<tag>/
  config.json                  every parameter of this run
  run_log.txt                  console log, app events, summary
  summary.md                   before/after table per scenario, mean ± std
  summary_mean_std.csv         same numbers, one row per metric
  plots/                       made by ./run.sh analyse
  rep1/<scenario>_before/      raw iperf server logs, ping log, meta.json
  rep1/<scenario>_after/       same, plus the app's events.csv and state.json
  rep1/<scenario>_summary.csv  per-flow table of that repeat
```

`--tag` names the folder. Without it the folder is named by date and time. A tag that already holds results is refused.

To repeat a run exactly, feed its config back in with a new tag:

```bash
./run.sh experiment --config results/runs/final/config.json --tag final_again
```

## 4. Parameters

Set any of them as a flag (`--fabric-bw 5`), or put a subset in a JSON file and pass `--config my.json`. Flags win over the file. The full list with defaults is in `config.py`.

### Topology and links

| Flag | Default | What it does |
|---|---|---|
| `--k` | 4 | Fat-tree size. k pods, (k/2)^2 core switches. k=6 means 45 switches, heavy for this laptop |
| `--hosts-per-edge` | 4 | Hosts on each edge switch |
| `--host-bw` / `--fabric-bw` | 100 / 10 | Link bandwidth in Mbit/s. The fabric is the bottleneck on purpose |
| `--host-delay` / `--fabric-delay` | 1ms / 2ms | One-way delay per link. The default RTT across the core is 2 x (2 x 1 + 4 x 2) = 20 ms |
| `--host-loss` / `--fabric-loss` | 0 / 0 | Random loss in percent on every link of that kind |
| `--queue-pkts` | 100 | Queue limit per link in packets (120 ms at 10 Mbit/s, a shallow switch buffer). `null` = Mininet's 1000, the 16 to 28 Nov runs: TCP fills it, ONOS rejects its own LLDP probes as stale and deletes busy links |

### Run control

| Flag | Default | What it does |
|---|---|---|
| `--scenario` | all | `te`, `police`, `ddos`, a comma list, or `all` |
| `--repeats` | 1 | Runs per scenario. Each repeat uses a fresh Mininet. Tables show mean ± sample std |
| `--seed` | 1 | Repeat r uses seed + r. Drives `random:N` pairs and `--start-jitter` |
| `--duration` | 40 | Seconds of traffic per phase |
| `--settle` | 15 | Seconds ignored at the start of each phase. Gives the app time to act |
| `--start-jitter` | 0 | Each flow starts 0..N s late (seeded). Changes which path ONOS picks first |
| `--tag` | date | Name of the results folder |

Timing knobs (`--app-warmup`, `--quiet`, `--idle-gap`, `--discovery-wait`, `--ping-interval`, `--server-lead`, `--drain`) rarely need changing. `config.py --help` explains each.

### Traffic

Flows are written `src:dst@rate`, rate in Mbit/s. A flow without `@rate` uses the scenario default.

| Flag | Default | What it does |
|---|---|---|
| `--te-pairs` | h1:h25,h2:h26,h3:h29,h4:h30,h9:h27,h10:h31 | te flows. `random:6` picks 6 random client-to-server pairs |
| `--te-rate` | 4 | Rate of each te flow |
| `--police-flows` | h5:h27@30,h6:h28@3,h7:h31@3 | h5 is the greedy host |
| `--ddos-legit` | h1:h25@2,h2:h25@2 | Legitimate clients of the victim h25 |
| `--ddos-bulk` | h21:h22@30 | Heavy but legitimate user with big packets. Checks false positives |
| `--ddos-flooders` | h9:h25,h10:h25 | Hosts that send the small-packet flood |
| `--ddos-flood-rate` | 4 | Payload rate of each flooder |
| `--ddos-flood-pkt` | 64 | Payload bytes per flood packet. 64 B at 4 Mbit/s is about 8000 packets/s |
| `--ddos-flood-start` | 10 | Seconds after the legit traffic starts that the flood begins |
| `--te-ping` / `--police-ping` / `--ddos-ping` | h5:h28 / h8:h32 / h3:h25 | Probe ping for latency |

| `--transport` | udp | `tcp` turns te, police, ddos and linkfail into real TCP: bulk transfers with no rate cap, a greedy host with parallel connections, app-paced clients, and a SYN flood with random spoofed sources |
| `--tcp-streams` | 8 | Parallel TCP connections of the greedy host in police (TCP) |
| `--syn-pps` | 12000 | SYN packets/s of each flooder (hping3 -S --rand-source) in ddos (TCP) |
| `--pulse-*`, `--grey-*` | see `./run.sh config` | TC14 (`--scenario pulse --duration 75`): two uncertain senders and an on-off flooder |

The `ddos` scenario is a benign load test. iperf sends UDP between emulated Mininet hosts on 10.0.0.0/24 inside this laptop. Nothing leaves the emulation.

### Controller app

| Flag | Default | What it does |
|---|---|---|
| `--poll` | 2 | Seconds per control round |
| `--te-high` / `--te-low` | 0.8 / 0.5 | Reroute above 80 % link use. Move back when the old link would stay under 50 % |
| `--elephant` | 0.1 | Only flows above 10 % of a fabric link are moved (Hedera) |
| `--hold` | 10 | Seconds a condition must stay clear before an action is undone |
| `--police-limit` | 5 | Allowed Mbit/s per client host |
| `--flood-pps` / `--flood-avg-bytes` | 2000 / 200 | Block a host above 2000 packets/s with an average packet of at most 200 B |
| `--link-watch` | 0.2 | Seconds between quick link checks between rounds, so a failed link is repathed at once. 0 = once a round |
| `--responder-ratio` | 1.0 | A flagged host that gets this many times what it sends from its own peers is a TCP receiver sending ACKs: not scored. 0 = off |

## 5. Three experiments to try

Each one changes one thing. The "expect" lines are predictions from the arithmetic. None of them has been run yet. Run them, then compare with the defaults in `results/runs/<tag>/summary.md`.

### Experiment 1: more traffic than rerouting can fix

```bash
./run.sh experiment --scenario te --te-rate 6 --repeats 3 --tag te_rate6
```

Expect: app-on loss stays well above 0 %, and some reroute attempts find no path below 80 %.

Why: h1 to h4 sit on edge switch e1 and now offer 4 x 6 = 24 Mbit/s. e1 has only 2 x 10 = 20 Mbit/s of uplinks, so at least 4 Mbit/s (17 %) must drop whatever path ONOS or the app picks. Rerouting moves load between paths. It cannot add capacity, and the 20:1 edge oversubscription is the hard limit.

### Experiment 2: short queues cut latency

```bash
./run.sh experiment --scenario police --queue-pkts 50 --repeats 3 --tag police_q50
```

Expect: probe RTT falls from about 1000 ms to under 100 ms in both phases. Goodput and fairness stay about the same.

Why: queueing delay is queue length divided by link rate. 1000 packets x 1500 B x 8 / 10 Mbit/s = 1.2 s, which is the 1006 ms the 16 Nov run saw. 50 packets gives 60 ms, plus the 20 ms base RTT. The link drops the excess earlier instead of holding it, which is bufferbloat in one line.

### Experiment 3: a flood the detector misses

```bash
./run.sh experiment --scenario ddos --ddos-flood-pkt 1200 --ddos-flood-rate 20 --tag ddos_bigpkt
```

Expect: `blocked` is 0 and `detect_s` is empty. Legit loss and RTT stay bad with the app on.

Why: each flooder now sends 20e6 / 8 / 1200 = about 2080 packets/s. That is over the 2000 packets/s limit, but the average packet is about 1240 B, far above the 200 B small-packet rule. The rule exists so the 30 Mbit/s bulk user is not blocked, and the same rule lets a big-packet flood through. Entropy detection (Mousavi 2015) or turning on policing would catch it.

## 6. What the results so far mean

### te, 16 Nov single run (`results/legacy_2026-11-16_raw/te_summary.csv`)

App off: total goodput 17.29 of 24 Mbit/s, mean loss 33.5 %, h2 got 0.47 Mbit/s. App on: 25.24 Mbit/s, 0 % loss. ONOS forwarding pins each flow to one of 4 core paths and never moves it, so two or three 4 Mbit/s flows can land on the same 10 Mbit/s link while others sit idle. The app saw two links above 80 %, moved h9 and h10 to idle paths, and the shared links into pod 4 cleared for h1 and h2 too. One run cannot rule out a luckier first path choice, so treat it as an example until `--repeats 3` gives a spread.

### police, 16 Nov single run (`results/legacy_2026-11-16_raw/police_summary.csv`)

App off: h5 at 30 Mbit/s took 9.96 Mbit/s and left h6 and h7 under 1 Mbit/s each (Jain 0.41). App on: h5 was metered to 4.87 Mbit/s, h6 and h7 got about 3 Mbit/s each (Jain 0.95). UDP does not back off, so without policing the greedy host fills the shared 10 Mbit/s uplink queue and the small flows lose most packets. Total goodput did not change (11.1 Mbit/s), because the meter only redistributes the same link. RTT stayed near 600 ms. The likely reason: the probe still crosses a 10 Mbit/s link toward pod 4 that carries the metered h5 plus h6 or h7, so that queue stays nearly full. Policing fixes shares, not total load.

### ddos, 16 Nov live smoke run (`results/runs/smoke_ddos_2026-11-16/`)

One run with defaults, made to check the new scenario end to end.

| Metric | App off | App on |
|---|---|---|
| Legit goodput (2 flows, 4 Mbit/s offered) | 1.66 Mbit/s | 4.18 Mbit/s |
| Legit loss | 60.4 % | 0.75 % |
| Legit RTT (h3 to h25) | 78 ms, 39 % ping loss | 26 ms, 7.5 % ping loss |
| Flood reaching the victim | 5.01 Mbit/s | 0.06 Mbit/s |
| Detection time | | 5.2 s |
| Flooders blocked / false positives | 0 / 0 | 2 / 0 |

The two flooders put about 2 x 8000 small packets per second on the wire, about 14 Mbit/s with headers, into 10 Mbit/s links toward h25. The queue fills with small packets, so legit packets wait about 80 ms (1000 x 106 B x 8 / 10 Mbit/s = 85 ms) or get dropped. The app blocked both flooders 5.2 s after the flood began. Most of that is the 6 s rate window and the 2 s poll. The 30 Mbit/s bulk user sends about 2550 packets/s, over the packet limit, but its 1500 B packets kept it off the block list.

## 7. Regenerating tables and figures

Every number in `summary.md`, `summary_mean_std.csv` and `plots/` comes from the raw logs in `rep*/`. Delete those outputs and rebuild them any time:

```bash
./run.sh analyse results/runs/<tag>
```

The figures:

- `plots/<scenario>_timeline_rep<r>.png`: per-second goodput of every flow, app off next to app on, with dashed lines where the app acted (REROUTE, METER, BLOCK, and their undo).
- `plots/<scenario>_before_after.png`: key metrics as bars, with error bars of one sample standard deviation when there are 2 or more repeats.

The 16 Nov runs kept only per-second goodput CSVs, not raw iperf logs. Their figures come from:

```bash
./run.sh analyse --legacy results
```

That writes to `results/runs/legacy_2026-11-16/` and only reads the old files.

## 8. When something goes wrong

| Symptom | Fix |
|---|---|
| `Connection refused` on port 8181 | ONOS is not up. `docker start onos`, wait a minute |
| `already has results. Pick another --tag` | Choose a new tag. Old results are protected |
| `another Task 2 run is active` | Wait for it, or stop it. Never run two at once |
| `host h40 is not in this topology` | After changing `--k` or `--hosts-per-edge`, change the flow flags to hosts that exist. `./run.sh fattree --summary --k 6` shows the host count. Servers are the last pod |
| Laptop slow, under 4 GB RAM free | Close other heavy apps. Run one scenario at a time |
| Leftover rules after a crash | `./run.sh experiment --help` cleans Mininet. For ONOS rules: `docker run --rm --net=host -v "$PWD":/task2 -w /task2 -e PYTHONPATH=controller:network mininet-studio python3 controller/app.py --cleanup` |


## 9. Proposal algorithms (coded 24 Nov)

The app now runs the proposal by default. The 16 Nov behaviour is still there for comparison:

| Flag | Default | Other value |
|---|---|---|
| `--police-mode` | `adaptive`: threshold + TVC + max-min fair share + AIMD meter | `fixed`: 5 Mbit/s cap on every client |
| `--fair-cap` | `0.8`: max-min share splits 80 % of the link, so it stays at the busy line with headroom | `1.0`: the proposal's full-capacity split. One police run: Jain 0.863 at 1.0, 0.916 at 0.8 |
| `--detect-mode` | `model`: score hosts at TVC >= 3 with `models/xgb.json`, quarantine at P >= 0.5, block at P >= 0.9 | `rule`: >= 2000 pkt/s and <= 200 B on every host, every round |

With no `models/xgb.json`, `model` mode scores with the fixed rule, behind the threshold and TVC. The app's START event says which scorer it loaded.

| Where | What |
|---|---|
| `logic.py` | `Monitor` (adaptive threshold on bit/s and pkt/s, TVC), `max_min_share`, `bottleneck_share`, `aimd`, link failure (`link_changes`, `stranded_pairs`, `repath_targets`) |
| `detect.py` | The 9 features, `XGBModel` (reads xgboost JSON in plain Python, the Mininet image has no xgboost), `Mitigator` (quarantine, block, doubling hold, trust) |
| `collect.py` | Labelled training runs, app in `record` mode (observes, never acts) |
| `train.py` | TC10: split by run, grouped 5-fold CV, fixed rule vs entropy vs Random Forest vs XGBoost. Writes `models/xgb.json`, `models/report.md` |
| `dashboard/` | The dashboard (`./start.sh`, http://127.0.0.1:8080): Setup steps, live map with controls, test cases, compare, results. See README.md |
| `configs/k6.json` | TC12: k=6 fat-tree, 45 switches, 54 hosts, flows moved to hosts that exist |

New scenarios:

| Scenario | Test | What it measures |
|---|---|---|
| `linkfail` | TC8 | te traffic, `--link-fail e1:a2` (the link the app moves h1 and h2 onto) goes down at `--link-fail-at 20` s. `outage_s`, `repath_s`, loss |
| `burst` | TC9 | heavy user h13 at 6 Mbit/s on a quiet link, bursty user h17. `metered`, `heavy_goodput` |
| `hard` | TC11 | low-rate flood (1500 pkt/s), distributed flood (4 x 700 pkt/s), VoIP-like host. `blocked`, `false_pos`, `voip_goodput` |

The model needs xgboost and scikit-learn on the host. They live in a venv on `/home`, not on `/`:

```bash
python3 -m venv ~/.venvs/dcn-task2 && ~/.venvs/dcn-task2/bin/pip install xgboost-cpu scikit-learn
```

Full detector pipeline. Collection takes about 2 h at the proposal's size, so run it on mains power:

```bash
./run.sh collect --gen-runs 40 --gen-duration 120 --tag data_full
```

```bash
./run.sh train results/datasets/data_full --out models
```

Old versus new on the same traffic, one tag each:

```bash
./run.sh experiment --scenario hard,burst --police-mode fixed --detect-mode rule --tag old_hard
```

```bash
./run.sh experiment --scenario hard,burst --tag new_hard
```

Dashboard during any run (follows the newest run under the folder), on http://127.0.0.1:8080:

```bash
./run.sh dashboard --dir results/runs
```

TC12 at k=6:

```bash
./run.sh experiment --config configs/k6.json --scenario te,ddos,ddos+te+police --repeats 3 --tag k6
```

## 10. Final runs (24-25 Nov) and how to rebuild everything

All final numbers come from these folders. Nothing in the tables or slides is typed by hand.

| Folder | What | Tests |
|---|---|---|
| `results/datasets/data_full/` | 40 labelled runs of 120 s for the detector | TC10 |
| `models/report.md`, `models/metrics.json`, `models/xgb.json` | Detector comparison and the deployed model. The 24 Nov model is kept in `models_p2_data1/` | TC10 |
| `models/cic2019_check_<day>.md` | Our model scored on CICDDoS2019, which it never trained on | TC10 outside check |
| `results/runs/final/` | 10 scenarios, app off vs app on, 3 repeats | TC1 to TC9, TC11 |
| `results/runs/final_old/` | `hard` and `burst` with the 16 Nov algorithms, 3 repeats | TC9, TC11 old vs new |
| `results/runs/k6/` | `te`, `ddos`, `ddos+te+police` on the k=6 fat-tree, 3 repeats | TC12 |

Rebuild the tables (`results/RESULTS.md`) and the slides (`slides/Task2_Slides.pdf`), from `task2/`:

```bash
./slides/build_task2.sh
```

Run everything again from scratch (about 4.5 h, needs ONOS and mains power). The script survives load shedding: it waits for AC or 50 % battery before each step, stops a step under 20 % battery, and a rerun skips finished steps (`results/logs/pipeline_done/`):

```bash
tools/pipeline_overnight.sh
tail -f results/logs/pipeline_status.txt
```

Each 3-repeat test runs as three one-repeat chunks, `--seed r --repeats 1`, merged into `rep1..3`. That is the same traffic as `--seed 1 --repeats 3`, because repeat r draws from `Random(seed + r)`.

A collection that stopped can resume into the same tag. Move the last, partial run folder aside first:

```bash
./run.sh collect --gen-runs 40 --gen-duration 120 --tag data_full --gen-start 31
```

Every app-on phase now also writes `loop.csv` (per round: time, step ms, rules installed so far). `measure.py` reports it as `loop_ms` and `rules`, the TC12 scale metrics.

CICDDoS2019, all 31 GB from the Hugging Face mirror `baalajimaestro/CICDDoS2019` (the UNB site asks for a registration form), converted to our 9 features:

```bash
tools/fetch_cic2019.sh
./run.sh cic2019 --check results/datasets/cic2019/03-11 --model models/xgb.json
```


## 11. What changed on 30 Nov, and the runs that came from it

A live TCP test found three problems the UDP tests could not show, and the code was changed for each. Every live result was then run again from the same code (`tools/final_runs.sh`, about 2 h 45 min, resumable; the 25 Nov folders are in `_archive/runs_2026-11-25/`).

| Change | Why | Where |
|---|---|---|
| Real TCP traffic, `--transport tcp` | All live tests were constant-rate UDP. Data-centre traffic is mostly TCP, and Hedera's results are TCP | `network/traffic.py` `to_tcp`, `analysis/measure.py` (TCP goodput, retransmits, RTT) |
| Shallow buffers, `--queue-pkts 100` | Mininet's 1000-packet queue is 1.2 s per hop. TCP filled it, ONOS rejected LLDP probes older than 1 s ("LLDP Packet failed to validate!") and after 10 s deleted the link, and its forwarding then tore down rules across the fabric | `controller/config.py` |
| Quick link check every 0.2 s | The app saw a dead link only at its next 2 s round; repath took 1.15 s. Now about 0.2 s | `controller/app.py` `watch_links` |
| A link is down if the port at either end is down | The quick check raced ONOS: it saw the link gone while the near port still said up | `controller/app.py` `run_linkfail` |
| Responder check before the model | The model blocked the receiver of a bulk TCP transfer (its ACKs, 1000 pkt/s of 66 B) at P = 0.90. It never saw a fast TCP receiver in training | `controller/app.py` `run_ddos_model` |
| Block drops IPv4 and IPv6 | It dropped IPv4 only | `controller/app.py` `block` |
| "App off" phase runs the app in observe mode | Logs link load (`util.csv`) in both phases, with the same ONOS polling | `network/experiment.py` |
| Outage = longest blackout, measured to 0.1 s | Whole-second sums counted lost capacity as outage | `analysis/measure.py` `outage` |
| TC14 `pulse` | Quarantine and the doubled hold had never fired live | `network/traffic.py`, config `pulse_*` |

```bash
setsid nohup tools/final_runs.sh > results/logs/final_runs.log 2>&1 &
```

| Folder | Tests |
|---|---|
| `results/runs/final_tcp/` | TC1T, TC2T, TC4T, TC7T, TC8T: te, police, ddos, ddos+te+police, linkfail in TCP |
| `results/runs/tc14_pulse/` | TC14, 75 s phases |
| `results/runs/final/`, `final_old/`, `tc13_hping/`, `k6/` | As in section 10, now with shallow buffers and the 30 Nov app; TC13 now 3 repeats |
