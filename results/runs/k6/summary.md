# Results: mean ± sample standard deviation over repeat runs

## ddos (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 3.677 ± 0.046 | 4.19 ± 0.026 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 12.29 ± 1.18 | 0.66 ± 0.52 | mean UDP loss over the measured flows, percent |
| jain | 1 ± 0 | 1 ± 0 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 1.82 ± 0.01 | 2.093 ± 0.015 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 20.543 ± 0.288 | 20.73 ± 0.56 | average RTT of the probe ping, ms |
| ping_loss | 0 ± 0 | 0 ± 0 | probe ping loss, percent |
| flood_goodput | 7.943 ± 0.029 | 0.42 ± 0.165 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 5.833 ± 1.158 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 ± 0 | 2 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 0 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| actions | 0 ± 0 | 2 ± 0 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 46.167 ± 3.092 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 2 ± 0 | flow rules the app installed during the phase (after only) |

## ddos+te+police (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 28.54 ± 1.738 | 37.62 ± 1.272 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 42.013 ± 2.239 | 18.56 ± 3.612 | mean UDP loss over the measured flows, percent |
| jain | 0.714 ± 0.011 | 0.885 ± 0.038 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.333 ± 0.257 | 2.007 ± 0.095 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 22.614 ± 2.265 | 100.252 ± 47.571 | average RTT of the probe ping, ms |
| ping_loss | 0 ± 0 | 3.75 ± 1.25 | probe ping loss, percent |
| flood_goodput | 6.997 ± 0.081 | 0.19 ± 0.026 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 5.18 ± 0.01 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 ± 0 | 2 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 0 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| metered | 0 ± 0 | 8 ± 1 | hosts that got a bandwidth meter (burst, police) |
| actions | 0 ± 0 | 26.333 ± 3.215 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 112.433 ± 9.322 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 178.667 ± 22.143 | flow rules the app installed during the phase (after only) |

## te (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 19.167 ± 0.254 | 23.78 ± 1.53 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 25.647 ± 1.169 | 5.833 ± 6.244 | mean UDP loss over the measured flows, percent |
| jain | 0.906 ± 0.067 | 0.995 ± 0.006 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 1.743 ± 0.75 | 3.63 ± 0.58 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 369.122 ± 603.774 | 131.976 ± 192.752 | average RTT of the probe ping, ms |
| ping_loss | 7.917 ± 13.712 | 4.167 ± 7.217 | probe ping loss, percent |
| actions | 0 ± 0 | 9 ± 0 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 57.533 ± 17.746 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 45 ± 0 | flow rules the app installed during the phase (after only) |
