# Results: mean ± sample standard deviation over repeat runs

## ddos (1 run, no spread with 1 run)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 2.35 | 4.64 | sum of steady-state goodput of all measured flows, Mbit/s |
| jain | 0.981 | 1 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 1.01 | 2.3 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 20.206 | 20.294 | average RTT of the probe ping, ms |
| ping_loss | 0 | 0 | probe ping loss, percent |
| flood_goodput | 11.5 | 0.98 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 7.14 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 | 2 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 | 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| quarantined | 0 | 0 | hosts that got the soft action: a 1 Mbit/s quarantine meter (model unsure, 0.5 <= P < 0.9) |
| hold_max | - | 10 | longest hold time given to a mitigated host, s (doubles for a repeat offender) |
| retx | 13.252 | 0.56 | TCP segments retransmitted, percent of segments sent (TCP flows, the TCP view of loss) |
| tcp_rtt_ms | 29.2 | 53.1 | smoothed TCP round-trip time of the measured TCP flows, ms |
| util_max | 98.9 | 65 | busiest fabric link, percent of capacity, mean over the steady-state rounds |
| core_links | 2 | 2 | directed core links carrying over 10 % load, mean over the steady-state rounds |
| actions | 0 | 2 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | 26.3 | 31.6 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | 0 | 4 | flow rules the app installed during the phase (after only) |

## ddos+te+police (1 run, no spread with 1 run)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 25.58 | 25.34 | sum of steady-state goodput of all measured flows, Mbit/s |
| jain | 0.558 | 0.961 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.46 | 1.57 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 28.694 | 59.56 | average RTT of the probe ping, ms |
| ping_loss | 0 | 0 | probe ping loss, percent |
| flood_goodput | 10.78 | 0.04 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 5.15 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 | 2 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 | 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| quarantined | 0 | 0 | hosts that got the soft action: a 1 Mbit/s quarantine meter (model unsure, 0.5 <= P < 0.9) |
| hold_max | - | 10 | longest hold time given to a mitigated host, s (doubles for a repeat offender) |
| metered | 0 | 11 | hosts that got a bandwidth meter (burst, police) |
| retx | 4.747 | 6.515 | TCP segments retransmitted, percent of segments sent (TCP flows, the TCP view of loss) |
| tcp_rtt_ms | 160.4 | 94.1 | smoothed TCP round-trip time of the measured TCP flows, ms |
| util_max | 99.7 | 97.1 | busiest fabric link, percent of capacity, mean over the steady-state rounds |
| core_links | 9.5 | 9.3 | directed core links carrying over 10 % load, mean over the steady-state rounds |
| actions | 0 | 21 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | 35.1 | 73.9 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | 0 | 115 | flow rules the app installed during the phase (after only) |

## linkfail (1 run, no spread with 1 run)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 26.65 | 28.88 | sum of steady-state goodput of all measured flows, Mbit/s |
| jain | 0.671 | 0.724 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 1.05 | 0.94 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 20.794 | 20.81 | average RTT of the probe ping, ms |
| ping_loss | 0 | 0 | probe ping loss, percent |
| retx | 0.533 | 1.078 | TCP segments retransmitted, percent of segments sent (TCP flows, the TCP view of loss) |
| tcp_rtt_ms | 249.4 | 242.5 | smoothed TCP round-trip time of the measured TCP flows, ms |
| util_max | 98.1 | 98.1 | busiest fabric link, percent of capacity, mean over the steady-state rounds |
| core_links | 7 | 6.9 | directed core links carrying over 10 % load, mean over the steady-state rounds |
| outage_s | 0.4 | 2 | worst flow: longest stretch after the link failure with goodput under 10 % of before (blackout, linkfail) |
| repath_s | - | 0.2 | seconds from the link failure to the app's first REPATH (linkfail after only) |
| actions | 0 | 4 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | 28.6 | 32.6 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | 0 | 20 | flow rules the app installed during the phase (after only) |

## police (1 run, no spread with 1 run)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 12.62 | 11.97 | sum of steady-state goodput of all measured flows, Mbit/s |
| jain | 0.659 | 0.976 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 1.14 | 3.15 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 31.043 | 30.779 | average RTT of the probe ping, ms |
| ping_loss | 0 | 0 | probe ping loss, percent |
| metered | 0 | 2 | hosts that got a bandwidth meter (burst, police) |
| retx | 0.4 | 5.752 | TCP segments retransmitted, percent of segments sent (TCP flows, the TCP view of loss) |
| tcp_rtt_ms | 175.9 | 89.9 | smoothed TCP round-trip time of the measured TCP flows, ms |
| util_max | 98.1 | 93 | busiest fabric link, percent of capacity, mean over the steady-state rounds |
| core_links | 4 | 4 | directed core links carrying over 10 % load, mean over the steady-state rounds |
| actions | 0 | 2 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | 25.7 | 34 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | 0 | 12 | flow rules the app installed during the phase (after only) |

## te (1 run, no spread with 1 run)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 26.52 | 38.47 | sum of steady-state goodput of all measured flows, Mbit/s |
| jain | 0.68 | 0.879 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 1.15 | 3.61 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 20.394 | 22.771 | average RTT of the probe ping, ms |
| ping_loss | 0 | 0 | probe ping loss, percent |
| retx | 0.471 | 0.162 | TCP segments retransmitted, percent of segments sent (TCP flows, the TCP view of loss) |
| tcp_rtt_ms | 267.6 | 203.6 | smoothed TCP round-trip time of the measured TCP flows, ms |
| util_max | 98.1 | 98.1 | busiest fabric link, percent of capacity, mean over the steady-state rounds |
| core_links | 7 | 8 | directed core links carrying over 10 % load, mean over the steady-state rounds |
| actions | 0 | 2 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | 109.7 | 35.4 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | 0 | 10 | flow rules the app installed during the phase (after only) |
