# Results: mean ± sample standard deviation over repeat runs

## ddos (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 3.873 ± 0.284 | 4.187 ± 0.012 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 7.703 ± 6.685 | 0.633 ± 0.549 | mean UDP loss over the measured flows, percent |
| jain | 1 ± 0 | 1 ± 0 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 1.92 ± 0.156 | 2.093 ± 0.006 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 20.449 ± 0.23 | 20.402 ± 0.14 | average RTT of the probe ping, ms |
| ping_loss | 0 ± 0 | 0 ± 0 | probe ping loss, percent |
| flood_goodput | 8.077 ± 0.263 | 0.417 ± 0.326 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 6.493 ± 1.172 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 ± 0 | 2 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 0 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| actions | 0 ± 0 | 2 ± 0 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 44.1 ± 9.986 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 2 ± 0 | flow rules the app installed during the phase (after only) |

## ddos+te+police (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 26.677 ± 5.223 | 35.073 ± 2.782 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 49.267 ± 7.587 | 23.623 ± 3.361 | mean UDP loss over the measured flows, percent |
| jain | 0.67 ± 0.032 | 0.866 ± 0.117 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.363 ± 0.117 | 1.903 ± 0.093 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 46.897 ± 45.418 | 113.003 ± 135.788 | average RTT of the probe ping, ms |
| ping_loss | 7.083 ± 12.269 | 3.75 ± 5.449 | probe ping loss, percent |
| flood_goodput | 5.187 ± 1.169 | 0.25 ± 0.203 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 5.8 ± 1.152 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 ± 0 | 2 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 0 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| metered | 0 ± 0 | 8.667 ± 1.528 | hosts that got a bandwidth meter (burst, police) |
| actions | 0 ± 0 | 26.667 ± 2.517 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 115.267 ± 39.909 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 180 ± 37.027 | flow rules the app installed during the phase (after only) |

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
