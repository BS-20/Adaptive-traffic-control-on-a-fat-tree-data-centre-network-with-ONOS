# DCN Task 2 plan: Adaptive Traffic Control on a 32-host fat-tree

Group: Abeer Ansari, Bareera Junaid Shaikh, Azyan Ahmed
Deadlines: the handout says 20 Nov 2026. An earlier version of this plan assumed Sun 29 Nov. Live Canvas shows **Fri 4 Dec 2026, 14:30 PKT**, and that is the working deadline. Screenshot the Canvas due date as proof of the extension. The schedule below still finishes on 29 Nov, which leaves five days of slack.
Progress reports: every **Wednesday and Sunday**, in `progress/`.

## 1. What the handout grades (Task 2, 100 marks)

| Area | Marks | What earns it |
|---|---|---|
| Network topology design | 20 | 32-host fat-tree, justified with the Al-Fares paper |
| SDN research and config | 30 | Controller app that observes, decides, acts. Must be more than an example |
| Results and analysis | 30 | Before/after numbers for every feature: goodput, loss, latency, fairness, detection time |
| Presentation | 20 | Slides plus live demo. Any member can be picked, so all three rehearse |

The handout says pingall or a bare topology is not enough. The demo must show observe, decide, act.

## 2. What Task 1 promised (canva/DCN_Task1_Slides.pdf)

One ONOS application, three features, a dashboard:

| Condition | Detection | Action | Code |
|---|---|---|---|
| Congestion | Link utilisation above 80 % | Reroute the heaviest flow | `logic.choose_reroutes`, `App.run_te` |
| Bandwidth unfairness | Host rate above policy | OpenFlow meter on its edge switch | `logic.police_actions`, `App.run_police` |
| Possible DDoS | High packet rate of small packets | Drop rule at the source edge port | `logic.flood_suspects`, `App.run_ddos` |

## 3. Topology

k=4 fat-tree with 4 hosts per edge switch. 20 switches, 32 hosts, 32 fabric links.

- Core c1-c4, aggregation a1-a8, edge e1-e8. Pods of 2 agg + 2 edge.
- Clients h1-h24 in pods 1-3. Servers h25-h32 in pod 4.
- Host links 100 Mbit/s 1 ms. Fabric links 10 Mbit/s 2 ms.
- 20:1 oversubscription at the edge, so congestion is real. Each edge switch has 4 x 100 = 400 Mbit/s of host links and 2 x 10 = 20 Mbit/s of uplinks: 400 / 20 = 20. The aggregation layer is 1:1 (2 x 10 down, 2 x 10 up). A whole pod is also 20:1 (8 x 100 = 800 Mbit/s of hosts over 4 x 10 = 40 Mbit/s to the core). The old "2:1" counted ports only (4 host ports, 2 uplinks) and ignored the 10x speed gap. `python3 fattree.py --summary` prints these ratios for any parameters.
- 4 equal-cost paths between any two pods. ONOS reactive forwarding picks one per flow and never moves it.

Why this one: it is the standard data-centre topology (Al-Fares 2008), Hedera (2010) solved the same rerouting problem on it, and it has enough path diversity to show rerouting. It runs on this laptop: start-up 4 s, ONOS sees 20/20 devices, 64/64 links, 32/32 hosts, pingall 0 % loss (`results/bringup.txt`).

## 4. Code (`task2/`)

| File | Role |
|---|---|
| `config.py` | Every parameter in one place: topology, links, traffic, durations, repeats, seed, app thresholds |
| `fattree.py` | Topology for any even k, roles, link parameters, oversubscription, ONOS netcfg (GUI layout) |
| `onos_client.py` | ONOS REST: flows, meters, config |
| `logic.py` | Pure decisions, one function per feature |
| `app.py` | Control loop every `poll` s (2 by default). Events to `<out>/events.csv`, live state to `<out>/state.json` |
| `traffic.py` | Flows of each scenario from the config, including the `ddos` load test |
| `measure.py` | Parses raw iperf and ping logs, computes metrics, mean and standard deviation over repeats |
| `analyse.py` | Rebuilds every table and figure from raw logs |
| `test_logic.py` | 56 offline tests: `./run.sh test` |
| `bringup.py` | Topology + ONOS discovery + meter probe |
| `experiment.py` | Before/after scenarios: `te`, `police`, `ddos`, with repeats |
| `run.sh` | Runs a script in the mininet-studio Docker image, no sudo. Also `analyse` and `test` on the host |

Full commands and parameters: `HOW_TO_RUN.md`. Short version:

```bash
docker start onos
```

```bash
./run.sh bringup
```

```bash
./run.sh experiment --scenario all --repeats 3 --tag final
```

## 5. Schedule

| Date | Milestone | Done when |
|---|---|---|
| Mon 16 Nov | Fat-tree up, app with 3 features, te + police experiments | Done: te loss 33.5 % to 0 %, police Jain 0.41 to 0.95 (`results/`) |
| **Wed 18 Nov** | Report 1. Each member runs bringup on their own machine. Read papers 1-4 | All 3 can explain the topology and the loop |
| Thu 19 - Sat 21 | DDoS scenario in `experiment.py` (legit clients, a bulk user, flooding hosts, before/after). Code written 16 Nov and run once live (`results/runs/smoke_ddos_2026-11-16/`). Measures detection time, legit response time, false positives | `results/runs/<tag>/summary.md` has a ddos table |
| **Sun 22 Nov** | Report 2. All 3 features measured. Tune thresholds, repeat each scenario 3 times for mean and spread | 3 runs per scenario |
| Mon 23 - Tue 24 | Dashboard page reading `state.json`. Plots: `./run.sh analyse results/runs/<tag>`. Combined run with all features on | Plots in `results/runs/<tag>/plots/` |
| **Wed 25 Nov** | Report 3. Slides draft, report draft | Draft PDF |
| Thu 26 - Sat 28 | Rehearse demo 3 times, each member presents once. Fix what breaks | Timed run under 10 min |
| **Sun 29 Nov** | Report 4 (final). Submit code zip + slides | Submitted, screenshot of confirmation |

Suggested split (change it if you like): one person owns experiments and numbers, one owns slides and the dashboard, one owns the report and papers. Everyone runs the demo once before the 29th.

## 6. Papers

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

## 7. Known limits (say these in the presentation, they earn analysis marks)

- ONOS counters are polled, so the loop reacts in 2-4 s, not instantly. Giotis et al. [12] and DevoFlow [6] discuss this cost. Planck [8] shows millisecond monitoring is possible with port mirroring.
- Rerouting is per MAC pair. TCP ACKs take the reverse path, which is not moved.
- The flood rule uses packet rate and size only. A slow flood below 2000 pkt/s is not caught. Low-rate attacks are a known blind spot [10]. Entropy (Mousavi [11]) would catch more.
- One controller, no failover.
- The 16 Nov numbers are single runs. In the te run, h1 and h2 recovered in the "after" phase without being rerouted themselves. The app moved h9 and h10, which shared the links into pod 4 with them, so that is the likely cause. One run cannot rule out a luckier first path choice by ONOS, which is why every table now reports mean ± std over `--repeats` runs.
- In the police run the probe RTT stays near 600 ms after metering. h5 is capped at 5 Mbit/s, but the probe likely still crosses a 10 Mbit/s link toward pod 4 that carries h5 plus h6 or h7. When that link is full, the default 1000-packet queue holds about 1.2 s of 1500-byte packets at 10 Mbit/s.

## 8. Presentation and demo checklist (handout Task 2, "presentation and live demonstration")

The handout asks the talk to explain the problem, proposed SDN architecture, implementation, experimental setup, results and conclusions.

| Handout item | Source |
|---|---|
| Problem | Section 2 table, Task 1 slides |
| Proposed SDN architecture | Mininet fat-tree -> OVS (OpenFlow 1.3) -> ONOS -> `app.py` loop -> flow rules and meters -> `measure.py` |
| Implementation | `logic.py` (decide), `app.py` (observe and act), section 4 table |
| Experimental setup | `HOW_TO_RUN.md`, `results/runs/<tag>/config.json` |
| Results | `results/runs/<tag>/summary.md` and `plots/` |
| Conclusions | Section 7 limits plus the before/after tables |

Live demo (observe, decide, act), about 3 minutes: `./run.sh experiment --scenario ddos --tag demo_<date>`, with the ONOS GUI open on http://127.0.0.1:8181/onos/ui. Point at the BLOCK line in the log, then at the drop rule in the GUI flow view.

