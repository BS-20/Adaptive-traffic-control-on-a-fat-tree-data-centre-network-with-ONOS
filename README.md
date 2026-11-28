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
  start.sh       the menu: check, setup, test, replay, demo, run, results
  run.sh         runs any script by name: ./run.sh experiment, ./run.sh budget ...

  controller/    the SDN app itself (observe, decide, act)
  network/       the fat-tree, the traffic, and the experiment runner
  analysis/      turns raw logs into numbers, tables, figures and the trained detector
  dashboard/     the web dashboard and the live demo driver
  tools/         packaging, PDF build, Docker image, overnight pipeline

  configs/       ONOS GUI layout and bigger fat-tree settings
  models/        the trained DDoS detector and its evaluation
  results/       RESULTS.md (every table), the recorded runs, datasets, logs
  tests/         138 offline tests
  docs/          the long explanation, how-to, algorithm proposal, papers
  slides/        the presentation
```

## Rubric map

| Rubric item (marks) | What we did | Where to look |
|---|---|---|
| Network topology design (20) | k=4 fat-tree, 20 switches, 32 hosts, ONOS GUI layout. Same code runs k=6 (45 switches, 54 hosts). A k=8 config is included but was not run | `network/fattree.py`, `configs/`, `network/bringup.py`, TC12 in `results/RESULTS.md` |
| SDN topic research and configuration (30) | Controller app with four jobs (rerouting, policing, DDoS detection and mitigation, link-failure repath), built on 22 papers | `controller/`, references slide in `slides/Task2_Slides.pdf` |
| Results and analysis (30) | 13 test cases, app off vs on, mean ± sample std over 3 repeats (TC13: 1 run). Offline detector comparison. Outside check on CICDDoS2019 | `results/RESULTS.md`, `results/runs/`, `models/report.md`, `docs/PROJECT_EXPLAINED.md` section 14 |
| Presentation (20) | 23-slide deck. Dashboard with replay, results and live demo buttons (start a flood, fail a link) | `slides/Task2_Slides.pdf`, `./start.sh replay`, `./start.sh demo` |

## Headline results

From `results/RESULTS.md`, k=4, 3 repeats each.

| Test | Metric | App off | App on |
|---|---|---|---|
| TC1 congestion | Ping RTT (ms) | 667.4 ± 92.0 | 338.1 ± 47.2 |
| TC2 greedy host | Jain fairness index | 0.424 ± 0.018 | 0.933 ± 0.057 |
| TC4 DDoS | Flood reaching victim (Mbit/s) | 6.04 | 0.32 ± 0.24 |
| TC7 everything at once | Jain fairness index | 0.485 ± 0.034 | 0.933 ± 0.037 |
| TC7 everything at once | Flood reaching victim (Mbit/s) | 2.47 ± 0.41 | 0.13 ± 0.10 |
| TC8 link failure | Outage (s) | 0.33 ± 0.58 | 1.67 ± 1.53 |
| TC11 hard flood + VoIP host | VoIP goodput (Mbit/s), old vs new algorithms | 0.00 | 3.15 |
| TC13 hping3 flood (1 run) | Flood reaching victim (Mbit/s) | 5.58 | 0.00 |

TC8 is worse with the app. We report it as it is. `docs/PROJECT_EXPLAINED.md` section 17 lists every weak spot.

## Quick start

Tested on Kubuntu 24.04 with Docker, ONOS 2.7.0, Python 3.14 on the host and 3.11 in the Mininet image. Run everything from `task2/`.

```bash
./start.sh            # menu
./start.sh check      # what is installed and what is missing
./start.sh test       # 138 offline tests, needs only python3 + pytest
./start.sh replay     # dashboard on the recorded runs: http://127.0.0.1:8000
```

The live parts need Docker, Open vSwitch and ONOS:

```bash
./start.sh setup                 # builds the mininet-studio image, starts ONOS (asks first)
./start.sh demo                  # live fat-tree + app + dashboard buttons, http://127.0.0.1:8000
./start.sh run ddos              # one scenario, app off then app on
./start.sh run hping             # TC13: hping3 flood, about 3 min
./start.sh all                   # every scenario, 3 repeats (about 2 h)
./start.sh results               # rebuild results/RESULTS.md and docs/PROJECT_EXPLAINED.pdf
./slides/build_task2.sh          # rebuild the slides (tables + figures from results/runs/final)
./tools/package.sh               # ../DCN_Task2.zip for the Canvas upload
```

ONOS GUI: http://127.0.0.1:8181/onos/ui (user `onos`, password `rocks`, the ONOS defaults). Scenarios: `te police te+police ddos ddos+te ddos+police ddos+te+police linkfail burst hard hping`. Every setting is a flag: `./run.sh config --help` lists them, `docs/HOW_TO_RUN.md` section 4 explains them.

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
| `dashboard.py` | Local web server for the Live, Replay and Results views |
| `dashboard.html`, `app.js`, `fonts/` | The page. Reads only recorded or live files, nothing simulated |
| `demo.py` | Live demo driver: keeps the fat-tree and the app running and carries out the dashboard buttons |
| `demo_cmds.py` | Validates every button command (host exists, action known, rates capped) |

### `tools/`: build and packaging

| File | What it does |
|---|---|
| `package.sh` | Builds `../DCN_Task2.zip` for Canvas (no archive, caches or live runs) |
| `make_pdf.py` | Markdown to PDF, used for `docs/PROJECT_EXPLAINED.pdf` |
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
