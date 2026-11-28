# Results: mean ± sample standard deviation over repeat runs

## burst (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 6.29 ± 0 | 6.29 ± 0 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 0 ± 0 | 0 ± 0 | mean UDP loss over the measured flows, percent |
| jain | 1 ± 0 | 1 ± 0 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 6.29 ± 0 | 6.29 ± 0 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 20.275 ± 0.142 | 20.388 ± 0.297 | average RTT of the probe ping, ms |
| ping_loss | 0 ± 0 | 0 ± 0 | probe ping loss, percent |
| heavy_goodput | 6.29 ± 0 | 6.29 ± 0 | goodput of the steady heavy user, Mbit/s (burst) |
| metered | 0 ± 0 | 0 ± 0 | hosts that got a bandwidth meter (burst, police) |
| actions | 0 ± 0 | 0 ± 0 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 20.1 ± 6.946 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 0 ± 0 | flow rules the app installed during the phase (after only) |

## ddos (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 2.243 ± 0.161 | 4.04 ± 0.01 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 46.517 ± 3.847 | 4.067 ± 0.212 | mean UDP loss over the measured flows, percent |
| jain | 0.995 ± 0.009 | 1 ± 0 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 1.063 ± 0.142 | 2.013 ± 0.006 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 22.843 ± 1.393 | 21.103 ± 0.338 | average RTT of the probe ping, ms |
| ping_loss | 0 ± 0 | 0 ± 0 | probe ping loss, percent |
| flood_goodput | 4.657 ± 0.09 | 0.357 ± 0.006 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 7.143 ± 0.006 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 ± 0 | 2 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 0 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| actions | 0 ± 0 | 2 ± 0 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 28.333 ± 6.523 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 2 ± 0 | flow rules the app installed during the phase (after only) |

## ddos+police (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 10.827 ± 1.608 | 12.567 ± 1.909 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 74.49 ± 3.456 | 33.35 ± 11.904 | mean UDP loss over the measured flows, percent |
| jain | 0.342 ± 0.06 | 0.91 ± 0.062 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.45 ± 0.05 | 1.74 ± 0.573 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 404.06 ± 266.28 | 496.638 ± 248.421 | average RTT of the probe ping, ms |
| ping_loss | 31.667 ± 8.509 | 21.25 ± 14.197 | probe ping loss, percent |
| flood_goodput | 3.07 ± 0.598 | 0.077 ± 0.1 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 5.817 ± 1.163 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 ± 0 | 2 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 0 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| metered | 0 ± 0 | 3 ± 0 | hosts that got a bandwidth meter (burst, police) |
| actions | 0 ± 0 | 5 ± 0 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 45.767 ± 1.15 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 36 ± 13.229 | flow rules the app installed during the phase (after only) |

## ddos+te (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 14 ± 0.845 | 26.267 ± 2.23 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 55.227 ± 0.67 | 15.457 ± 11.702 | mean UDP loss over the measured flows, percent |
| jain | 0.822 ± 0.012 | 0.93 ± 0.014 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.443 ± 0.006 | 1.75 ± 0.31 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 452.754 ± 170.987 | 790.687 ± 1072.83 | average RTT of the probe ping, ms |
| ping_loss | 21.667 ± 12.011 | 22.917 ± 21.518 | probe ping loss, percent |
| flood_goodput | 2.203 ± 0.04 | 0.067 ± 0.083 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 5.797 ± 1.164 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 ± 0 | 2 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 0 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| actions | 0 ± 0 | 7 ± 1.732 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 33.9 ± 6.802 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 27 ± 8.66 | flow rules the app installed during the phase (after only) |

## ddos+te+police (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 17.06 ± 2.175 | 23.27 ± 2.016 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 68.36 ± 2.56 | 48.203 ± 3.941 | mean UDP loss over the measured flows, percent |
| jain | 0.597 ± 0.052 | 0.949 ± 0.044 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.187 ± 0.127 | 1.467 ± 0.24 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 475.819 ± 140.184 | 452.81 ± 115.307 | average RTT of the probe ping, ms |
| ping_loss | 39.167 ± 7.108 | 15 ± 0 | probe ping loss, percent |
| flood_goodput | 2.777 ± 0.181 | 0.093 ± 0.083 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 6.463 ± 1.146 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 ± 0 | 2 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 0 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| metered | 0 ± 0 | 11 ± 0 | hosts that got a bandwidth meter (burst, police) |
| actions | 0 ± 0 | 25.333 ± 1.155 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 87.9 ± 5.64 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 193.667 ± 12.662 | flow rules the app installed during the phase (after only) |

## hard (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 4.2 ± 0 | 4.2 ± 0 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 0 ± 0 | 0 ± 0 | mean UDP loss over the measured flows, percent |
| jain | 1 ± 0 | 1 ± 0 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 2.1 ± 0 | 2.1 ± 0 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 20.292 ± 0.103 | 20.299 ± 0.064 | average RTT of the probe ping, ms |
| ping_loss | 0 ± 0 | 0 ± 0 | probe ping loss, percent |
| flood_goodput | 2.33 ± 0 | 0.233 ± 0.023 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 7.12 ± 0.061 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 ± 0 | 5 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 0 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| voip_goodput | 3.15 ± 0 | 3.15 ± 0 | goodput of the VoIP-like legitimate host, Mbit/s (hard) |
| actions | 0 ± 0 | 5 ± 0 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 22.433 ± 6.726 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 5 ± 0 | flow rules the app installed during the phase (after only) |

## linkfail (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 16.73 ± 1.682 | 17.36 ± 0.987 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 33.487 ± 7.091 | 29.643 ± 2.876 | mean UDP loss over the measured flows, percent |
| jain | 0.84 ± 0.043 | 0.861 ± 0.031 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.933 ± 0.434 | 1.147 ± 0.39 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 772.737 ± 413.517 | 716.875 ± 194.562 | average RTT of the probe ping, ms |
| ping_loss | 7.917 ± 3.146 | 9.167 ± 3.819 | probe ping loss, percent |
| outage_s | 0.333 ± 0.577 | 1.667 ± 1.528 | worst flow: seconds after the link failure with goodput under 10 % of before (blackholed, linkfail) |
| repath_s | - | 1.15 ± 0.066 | seconds from the link failure to the app's first REPATH (linkfail after only) |
| actions | 0 ± 0 | 8 ± 0 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 29.533 ± 12.815 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 40.667 ± 1.155 | flow rules the app installed during the phase (after only) |

## police (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 11.29 ± 0.372 | 9.797 ± 1.065 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 75.91 ± 2.635 | 41.38 ± 3.777 | mean UDP loss over the measured flows, percent |
| jain | 0.424 ± 0.018 | 0.933 ± 0.057 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.413 ± 0.145 | 2.617 ± 0.217 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 360.369 ± 35.472 | 534.514 ± 223.335 | average RTT of the probe ping, ms |
| ping_loss | 62.083 ± 2.602 | 10 ± 5.449 | probe ping loss, percent |
| metered | 0 ± 0 | 2.333 ± 1.155 | hosts that got a bandwidth meter (burst, police) |
| actions | 0 ± 0 | 2.333 ± 1.155 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 40.767 ± 26.346 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 21 ± 2.646 | flow rules the app installed during the phase (after only) |

## te (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 17.903 ± 0.651 | 20.983 ± 2.795 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 32.517 ± 2.505 | 19.303 ± 11.913 | mean UDP loss over the measured flows, percent |
| jain | 0.849 ± 0.014 | 0.932 ± 0.047 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 1.06 ± 0.062 | 1.827 ± 0.987 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 667.409 ± 92.043 | 338.12 ± 47.19 | average RTT of the probe ping, ms |
| ping_loss | 11.25 ± 2.5 | 2.083 ± 1.909 | probe ping loss, percent |
| actions | 0 ± 0 | 5 ± 0 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 32.1 ± 10.551 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 25 ± 0 | flow rules the app installed during the phase (after only) |

## te+police (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 21.03 ± 2.733 | 28.193 ± 0.76 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 60.13 ± 2.445 | 35.837 ± 7.571 | mean UDP loss over the measured flows, percent |
| jain | 0.628 ± 0.027 | 0.877 ± 0.131 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.243 ± 0.064 | 1.92 ± 0.843 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 436.683 ± 115.708 | 550.52 ± 621.181 | average RTT of the probe ping, ms |
| ping_loss | 62.5 ± 3.75 | 17.083 ± 19.777 | probe ping loss, percent |
| metered | 0 ± 0 | 8 ± 0 | hosts that got a bandwidth meter (burst, police) |
| actions | 0 ± 0 | 13.333 ± 1.528 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 62.767 ± 25.466 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 86.333 ± 22.189 | flow rules the app installed during the phase (after only) |
