# Adaptive traffic control on a fat-tree data centre network with ONOS

DCN course project, Task 2 (EE/CE 424/341, Fall 2026). An SDN controller app for ONOS 2.7.0 that watches a Mininet k=4 fat-tree (20 Open vSwitch switches, 32 hosts) every 2 seconds and acts on what it sees:

- **Congestion.** It moves flows off the hottest core links onto idle equal-cost paths (traffic engineering).
- **Greedy hosts.** It gives each host a max-min fair share and enforces it with OpenFlow meters (bandwidth policing, AIMD).
- **DDoS floods.** It scores every host with an adaptive threshold and an XGBoost model, then blocks or rate-limits the flooders (detection and mitigation).
- **Link failure.** It repaths flows stranded on a dead link.

Every test runs twice with the same traffic: app off (ONOS reactive forwarding only), then app on. The chain the handout asks for is all here: Mininet topology, OpenFlow switches, external ONOS controller, our app (observe, decide, act), flow and meter rules, measured before and after.

## What is in this folder

```
task2/
  README.md      this file
  start.sh       opens the dashboard (the viva starts here); also check, setup, test, run, results
  run.sh         runs any script by name: ./run.sh experiment, ./run.sh budget ...

  controller/    the SDN app itself (observe, decide, act)
  network/       the fat-tree, the traffic, and the experiment runner
  analysis/      turns raw logs into numbers, tables, figures and the trained detector
  dashboard/     the web dashboard and the live demo driver
  tools/         packaging, PDF build, Docker image, overnight pipeline

  configs/       ONOS GUI layout and bigger fat-tree settings
  models/        the trained DDoS detector and its evaluation
  results/       RESULTS.md (every table), the recorded runs, datasets, logs
  tests/         143 offline tests
  docs/          the long explanation, how-to, algorithm proposal, papers
  slides/        the presentation
```

## Rubric map

| Rubric item (marks) | What we did | Where to look |
|---|---|---|
| Network topology design (20) | k=4 fat-tree, 20 switches, 32 hosts, ONOS GUI layout. Same code runs k=6 (45 switches, 54 hosts). A k=8 config is included but was not run | `network/fattree.py`, `configs/`, `network/bringup.py`, TC12 in `results/RESULTS.md` |
| SDN topic research and configuration (30) | Controller app with four jobs (rerouting, policing, DDoS detection and mitigation, link-failure repath), built on 22 papers | `controller/`, references slide in `slides/Task2_Slides.pdf` |
| Results and analysis (30) | 13 test cases, app off vs on, mean ± sample std over 3 repeats (TC13: 1 run). Offline detector comparison. Outside check on CICDDoS2019 | `results/RESULTS.md`, `results/runs/`, `models/report.md`, `docs/PROJECT_EXPLAINED.md` section 14 |
| Presentation (20) | 24-slide deck. Dashboard that runs the whole demo from one command: setup steps, live map, test cases, side-by-side compare | `slides/Task2_Slides.pdf`, `./start.sh` |

## Headline results

From `results/RESULTS.md`, k=4, 3 repeats each.

| Test | Metric | App off | App on |
|---|---|---|---|
| TC1 congestion | Ping RTT (ms) | 667.4 ± 92.0 | 338.1 ± 47.2 |
| TC2 greedy host | Jain fairness index | 0.424 ± 0.018 | 0.933 ± 0.057 |
| TC4 DDoS | Loss of the real clients (%) | 46.52 ± 3.85 | 4.07 ± 0.21 |
| TC4 DDoS | Flood reaching victim (Mbit/s) | 4.66 ± 0.09 | 0.36 ± 0.01 |
| TC7 everything at once | Jain fairness index | 0.597 ± 0.052 | 0.949 ± 0.044 |
| TC7 everything at once | Flood reaching victim (Mbit/s) | 2.78 ± 0.18 | 0.09 ± 0.08 |
| TC8 link failure | Outage (s) | 0.33 ± 0.58 | 1.67 ± 1.53 |
| TC11 hard flood + VoIP host | VoIP goodput (Mbit/s), old vs new algorithms | 0.00 | 3.15 |
| TC13 hping3 flood (1 run) | Flood reaching victim (Mbit/s) | 5.58 | 0.00 |

TC8 is worse with the app. We report it as it is. `docs/PROJECT_EXPLAINED.md` section 17 lists every weak spot.

## Quick start

Tested on Kubuntu 24.04 with Docker, ONOS 2.7.0, Python 3.14 on the host and 3.11 in the Mininet image. Run everything from `task2/`.

```bash
./start.sh            # opens the dashboard at http://127.0.0.1:8080
```

That is the only command for the viva. The dashboard's **Setup** tab runs the rest in order, one button per step, and shows each step's exact commands and its output:

1. Check the machine
2. Start the ONOS controller (Docker), then open the ONOS GUI (onos / rocks)
3. Start a small k=2 fat-tree (intro: 5 switches, 8 hosts)
4. Optional: open the topology in MiniEdit (Mininet's GUI) or in Mininet Studio
5. Start the k=4 fat-tree with our app
6. Stop the network

Then **Network** shows the live map with a control tray: controller app on/off, run any test case, send a file (sender, receiver, size, start time), start a flood, break a link. **Test cases** shows what each test sends and the exact commands. **Compare** plays the recorded app-off and app-on runs side by side on one clock. **Results** has every table.

The same steps from a terminal:

```bash
./start.sh check                 # what is installed and what is missing
./start.sh setup                 # builds the mininet-studio image, starts ONOS (asks first)
./start.sh onos                  # start ONOS and wait for it
./run.sh demo-driver             # the live k=4 network in the background (--k 2 for the intro)
./run.sh demo-stop               # stop it
./start.sh test                  # 143 offline tests, needs only python3 + pytest
./start.sh run ddos              # one experiment, app off then app on, recorded to results/runs/
./start.sh all                   # every scenario, 3 repeats (about 2 h)
./start.sh results               # rebuild results/RESULTS.md and docs/PROJECT_EXPLAINED.pdf
./slides/build_task2.sh          # rebuild the slides (tables + figures from results/runs/final)
./tools/package.sh               # ../DCN_Task2.zip for the Canvas upload
```

ONOS GUI: http://127.0.0.1:8181/onos/ui (user `onos`, password `rocks`, the ONOS defaults). Mininet Studio uses port 8000, which is why the dashboard is on 8080. Studio cleans Open vSwitch when it starts and stops, so the dashboard refuses to start a network while Studio runs, and the other way round.

Scenarios: `te police te+police ddos ddos+te ddos+police ddos+te+police linkfail burst hard hping`. Every setting is a flag: `./run.sh config --help` lists them, `docs/HOW_TO_RUN.md` section 4 explains them.

`run.sh` puts `controller/`, `network/`, `analysis/` and `dashboard/` on `PYTHONPATH`, so modules import each other by plain name. Call scripts through it (`./run.sh budget`, `./run.sh fattree --summary --k 6`), not with `python3 file.py`. Without the `mininet-studio` Docker image it falls back to native Mininet with sudo. Retraining the detector needs a venv with xgboost, scikit-learn and numpy at `~/.venvs/dcn-task2` (`./start.sh check` prints the command).

## Every file

### `controller/`: the SDN app

| File | What it does |
|---|---|
| `app.py` | The control loop. Reads ONOS statistics, runs the four jobs, installs flow and meter rules, logs every decision |
| `logic.py` | The maths behind the decisions: path choice, rerouting, fair share, AIMD, flood rule, link-failure repath. No network calls |
| `detect.py` | DDoS features (rates, destination entropy), XGBoost and rule scorers, graded mitigation |
| `onos_client.py` | Small wrapper over the ONOS REST API (flows, meters, devices, links, hosts) |
| `config.py` | Every setting in one table with its default and meaning. `--config results/runs/<tag>/config.json` repeats a run exactly |

### `network/`: topology, traffic, experiments

| File | What it does |
|---|---|
| `fattree.py` | Builds the k-ary fat-tree for Mininet and the ONOS layout |
| `traffic.py` | Plans who sends what to whom in each scenario and builds the iperf, ping and hping3 commands |
| `experiment.py` | Runs each scenario app off then app on with the same traffic, fresh Mininet per repeat |
| `bringup.py` | Brings the fat-tree up, runs pingall, checks ONOS device, link and host counts and meter support |
| `collect.py` | Makes the 40 labelled runs the detector is trained on |
| `budget.py` | Paper check of the load each edge switch offers to the fabric, before and after the app acts |
| `syncount.py` | TC13: counts the hping3 flood at the victim, in iperf's log format |

### `analysis/`: logs to results

| File | What it does |
|---|---|
| `measure.py` | Turns raw iperf and ping logs and app events into goodput, loss, Jain, RTT, detection time, outage |
| `analyse.py` | Draws timeline and before/after figures for a run folder |
| `report_tables.py` | Writes `results/RESULTS.md` and `slides/task2_tables.tex` from the raw logs |
| `train.py` | TC10: trains and compares four detectors, writes `models/xgb.json`, `models/report.md`, `models/metrics.json` |
| `cic2019.py` | Converts CICDDoS2019 into our features and scores it with our model (outside check, no training on it) |

### `dashboard/`: dashboard and live demo

| File | What it does |
|---|---|
| `dashboard.py` | Local web server (127.0.0.1:8080): the pages and the JSON API. POSTs need the dashboard's own header and a localhost address, so no other web page can drive it |
| `steps.py` | The Setup steps in viva order. Each is one fixed command; the browser only sends a step id. Output goes to `results/logs/steps/` |
| `testcases.py` | The 13 test cases: what each sends, what should happen, the exact host commands (from `network/traffic.py`) and which part of the map to zoom into |
| `demo.py` | Live network driver: keeps the fat-tree and the app running and carries out the dashboard's commands (test cases, file transfers, floods, link failures, app on/off) |
| `demo_cmds.py` | Validates every dashboard command (hosts exist, rates capped, test case known) |
| `dashboard.html`, `app.css`, `app.js` | The page shell, the light theme (Material 3 tokens) and the app state and polling |
| `js/setup.js`, `js/network.js`, `js/cases.js`, `js/compare.js`, `js/results.js` | The five tabs |
| `js/topo.js`, `js/chart.js`, `js/ui.js` | The fat-tree map (load colours, real ONOS paths, focus zoom), the line charts, shared helpers |
| `fonts/` | IBM Plex, so the page works offline |

### `tools/`: build and packaging

| File | What it does |
|---|---|
| `package.sh` | Builds `../DCN_Task2.zip` for Canvas (no archive, caches or live runs) |
| `make_pdf.py` | Markdown to PDF, used for `docs/PROJECT_EXPLAINED.pdf` |
| `miniedit.py`, `miniedit_open.py` | Mininet's MiniEdit (unchanged) and a launcher that opens it with the fat-tree from `network/fattree.py` already drawn |
| `Dockerfile.mininet` | The `mininet-studio` image: Mininet, OVS, iperf, hping3 |
| `pipeline_overnight.sh` | The overnight script that produced the final runs and training data |
| `fetch_cic2019.sh` | Downloads and converts CICDDoS2019 (the 8.2 GB raw set is not in this repo) |

### Data, tests, docs, slides

| Path | What it is |
|---|---|
| `configs/onos-netcfg.json` | Names and positions of every switch and host in the ONOS GUI |
| `configs/k6.json`, `configs/k8.json` | Settings for the bigger fat-trees |
| `models/` | `xgb.json` (the detector), `report.md` and `metrics.json` (TC10), CIC check reports |
| `results/RESULTS.md` | Every final result table |
| `results/runs/final` | TC1 to TC9 and TC11, 3 repeats, raw logs and `plots/` |
| `results/runs/final_old` | TC9 and TC11 with the first (16 Nov) algorithms, for old vs new |
| `results/runs/k6` | TC12 on the k=6 fat-tree |
| `results/runs/tc13_hping` | TC13, the hping3 flood |
| `results/runs/legacy_2026-11-16`, `results/legacy_2026-11-16_raw` | The first version's runs, re-analysed |
| `results/datasets/` | Training data (`data_full`) and the converted CIC check data (`cic2019`) |
| `results/logs/` | Overnight pipeline, CIC fetch and bring-up logs |
| `tests/` | `test_logic.py` (topology, rerouting, policing, measurement), `test_algorithms.py` (link failure, threshold, fair share, models, full app with a fake ONOS), `test_dashboard.py`, `test_hping.py` |
| `docs/PROJECT_EXPLAINED.md` (+ `.pdf`) | The whole project in plain words. Read before the demo: the instructor can ask any member about any part |
| `docs/HOW_TO_RUN.md` | Every command, parameter and fix for common errors |
| `docs/guide_img/`, `docs/progress/`, `docs/history/` | Dashboard screenshots, progress reports, earlier plan and team guide |
| `slides/Task2_Slides.pdf` (+ `.tex`) | The presentation. `build_task2.sh` rebuilds it with tectonic |

## Known limits

- TC8: the app makes a link outage longer (1.67 s vs 0.33 s).
- Detection takes 5 to 7 s, so a flood gets through for that long.
- TC13 (hping3 flood) has 1 run so far: flood 5.58 to 0 Mbit/s, detected in 6.15 s, no false positives. SYN mode is untested.
- Everything is emulated on one laptop with 10 Mbit/s links. 3 repeats per test, so some ± values are large.
