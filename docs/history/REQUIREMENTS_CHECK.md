# Task 2 requirements check

Checked 16 Nov 2026, updated 25 Nov 2026, against `DCN_Course Project_Fall2026.pdf`, section "Task 2: SDN Solution Implementation, Evaluation, and Presentation". Handout line numbers (Hn) refer to `pdftotext -layout` output of that PDF. File lines are for the current files in this folder.

Status key: MET = in place and evidenced. PARTIAL = in place, evidence or a piece still missing. MISSING = not started.

| # | Requirement (handout wording) | Where it is met | Status |
|---|---|---|---|
| 1 | "design and implement a functional SDN-based solution" based on "the topic selected in Task 1" (H68) | Task 1 slides (`../canva/DCN_Task1_Slides.pdf`) promised congestion-aware load balancing, bandwidth policing and DDoS mitigation. `app.py` implements all three: `run_te` L161, `run_police` L125, `run_ddos` L105 | MET |
| 2 | "meaningful interaction with the SDN controller ... monitor network conditions, obtain network statistics, install or modify flow rules, control network behavior" (H69-H71) | Statistics: `app.py` L77 (`/statistics/ports`), L89 (`/flows`). Rules: `app.py` L110, L158, L174 (`add_flows`). Meters: `app.py` L132. ONOS REST client: `onos_client.py` | MET |
| 3 | "develop suitable test scenarios and demonstrate the behavior of the network before and after applying the proposed solution" (H77-H78) | `experiment.py` L57 runs each scenario with the app off, then on, with identical traffic (`traffic.py` L19). Scenarios: te, police, and ddos (`traffic.py` L29, added 16 Nov) | MET for te and police (16 Nov runs). ddos ran once live (`results/runs/smoke_ddos_2026-11-16/`) |
| 4 | "Results should be supported through relevant measurements such as throughput, bandwidth utilization, packet loss, latency, response time, flow statistics, number of detected or blocked attacks" (H78-H80) | `measure.py` L25 `METRICS`: goodput, loss, Jain fairness, probe RTT and loss, flood goodput, detection time, blocked hosts, false positives, app actions. Link utilisation per round in `<phase>/state.json` (`app.py` L195) | MET |
| 5 | Results backed by more than one run (not in the handout, needed for the 30 "Results and analysis" marks, H17) | `experiment.py` L99 `--repeats`, `measure.py` L135 `mean_std`, L145 `aggregate`. Tables in `summary.md`, figures via `analyse.py` | MET 25 Nov: `results/runs/final` (10 scenarios), `final_old`, `k6`, 3 repeats each, mean ± std. Tables in `RESULTS.md`, built from raw logs by `report_tables.py` |
| 6 | "presentation and live demonstration explaining the problem, proposed SDN architecture, implementation, experimental setup, results, and conclusions" (H82-H83) | `PLAN.md` section 8 maps each of the six items to a source and gives a 3-minute live demo command | MET 25 Nov: `../slides/Task2_Slides.pdf` (source `Task2_Slides.tex`, rebuild `../slides/build_task2.sh`). Demo on the Live demo slide. Not rehearsed yet |
| 7 | "Simply installing Mininet, connecting it to a controller, creating a topology, or successfully running pingall will not be considered sufficient" (H88-H89) | Control loop observes, decides, acts every `poll` s: `app.py` L209 `step`, L220 `run`. Decisions in `logic.py` L96, L155, L184 | MET |
| 8 | "simply reproducing an existing example without meaningful modification will not be considered a complete implementation" (H90-H92) | Own decision code: least-loaded equal-length path search (`logic.py` L71), Hedera-style elephant filter (L96), meter policing with hold and release (L155), packet-rate plus size flood rule (L184). ONOS reactive forwarding is only the baseline | MET (final judgement is the instructor's) |
| 9 | "Mininet Topology -> OpenFlow Switches -> External SDN Controller -> SDN Application / Monitoring Logic -> Network Control Action -> Performance Evaluation" (H98-H99) | `fattree.py` L165 -> OVS OpenFlow 1.3 (`fattree.py` L169) -> ONOS (`onos_client.py`) -> `app.py` / `logic.py` -> flow rules and meters -> `measure.py`, `analyse.py` | MET |
| 10 | "observing network behavior, making a decision, and taking an appropriate SDN-based action" in the final demonstration (H101-H102) | `events.csv` records every action with its trigger, for example `BLOCK h9 4510 pkt/s avg 106 B at e3 port 3` in the smoke run. `analyse.py` marks each action on the timeline figure | MET |
| 11 | Marks area "Network Topology design" 20 (H15) | `fattree.py` L62 `plan`, any even k. `PLAN.md` section 3. Oversubscription corrected from 2:1 to 20:1, with arithmetic (`PLAN.md` L35, `fattree.py` L120) | MET |
| 12 | Marks area "SDN project-specific topic-related research/config" 30 (H16) | `PLAN.md` section 6 (22 papers, same list as `Research_Papers.pdf`). `config.py` documents every threshold with its source | MET. All 22 links and DOIs checked 21 Nov |
| 13 | "Only one online submission per group is required (code and presentation slides)" (H6-H7) | Code is in this folder | PARTIAL: code and slides exist. No submission made: one group member submits on Canvas |
| 14 | "Task 2 is due on 20th Nov 2026" (H11, H65) | `PLAN.md` L4 now states all three dates. Live Canvas Fri 4 Dec 14:30 PKT is the working deadline | MET (needs instructor confirmation, see below) |
| 15 | Group of 3 or 4 (H5) | `PLAN.md` L3: three members | MET |

## Canvas announcement of 17 Nov 2026 (added 30 Nov)

The DCN announcement "DCN Project: task 2" sets three extra expectations the handout does not have, plus a date. This check missed them until 30 Nov.

| # | Requirement (announcement wording) | Where it is met | Status |
|---|---|---|---|
| A1 | Topology "as close as possible as commercial data networks", "proper research and cite it accordingly in your slides", "it has to replicate practical network" (20 %) | Topology slide cites Al-Fares [1] (fat-tree), Jupiter [19] and Facebook's fabric [20], and Hedera's own k=4 testbed [2]. It states where we differ (4 hosts per edge, 20:1 speed, shallow buffers) and why. The 2.5:1 to 8:1 commercial range is quoted from [1] section 2.1.2 | MET 30 Nov |
| A2 | "proper research of the topic (WHAT, WHY and HOW)", "the good papers ... would be main part of your presentation" (30 %) | Two Research slides: per paper, what it showed and what we took | MET 30 Nov |
| A3 | "simulation results and analysis must reproduce the similar results as paper/research work you are considering", "target some performance parameters" (30 %) | Slide "Our results next to the papers'": Hedera's 96 % of optimal against TC1T, Alamri and Gayantha's accuracy against TC10, Sharma's recovery target against TC8, Deo and Chiu-Jain against TC2 and TC2T | MET 30 Nov. Alamri's and Gayantha's figures are quoted from our proposal and not rechecked against the papers |
| A4 | "submit all files by 11/30 so that viva slot can be scheduled" (viva 1 to 3 Dec, presentation 4 Dec) | Canvas still lists Task2 as open on 30 Nov | OPEN: one member submits |

## Fixed in this pass

- Requirement 3: the `ddos` scenario was advertised in `run.sh` but missing from `experiment.py`. Now implemented as a benign load test between emulated hosts (`traffic.py` L29) and run once live.
- Requirement 5: repeats, mean and standard deviation, raw logs kept per phase, and a script that rebuilds every table and figure.
- Requirement 11: the oversubscription claim.
- Requirement 6: presentation checklist and demo command added to `PLAN.md` section 8.

## Still open

- Team review of the slides and a demo rehearsal (requirement 6).
- One member submits code and slides on Canvas (requirement 13).

## Ask the instructor

- Which deadline counts: handout 20 Nov, or Canvas Fri 4 Dec 14:30 PKT?
- H49 allows "another approved SDN-related application", but the handout never says how approval works. The topic matches the Task 1 submission, so this likely does not matter.
- The handout gives no required number of runs or statistics. Ask if mean ± std over 3 runs is enough.
- H89 and H91 do not say how much change to an example counts as "meaningful modification". The app uses ONOS reactive forwarding as a baseline only, and all decision code is the group's own.
