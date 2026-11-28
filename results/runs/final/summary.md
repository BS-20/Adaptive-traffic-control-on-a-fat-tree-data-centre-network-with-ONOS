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
| goodput_total | 4.2 ± 0 | 4.2 ± 0 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 0 ± 0 | 0 ± 0 | mean UDP loss over the measured flows, percent |
| jain | 1 ± 0 | 1 ± 0 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 2.1 ± 0 | 2.1 ± 0 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 20.289 ± 0.125 | 20.341 ± 0.014 | average RTT of the probe ping, ms |
| ping_loss | 0 ± 0 | 0 ± 0 | probe ping loss, percent |
| flood_goodput | 6.04 ± 0 | 0.317 ± 0.24 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 6.47 ± 1.178 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 ± 0 | 2 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 0 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| actions | 0 ± 0 | 2 ± 0 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 27.567 ± 13.493 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 2 ± 0 | flow rules the app installed during the phase (after only) |

## ddos+police (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 10.197 ± 0.049 | 14.327 ± 2.709 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 61.183 ± 7.398 | 30.993 ± 3.557 | mean UDP loss over the measured flows, percent |
| jain | 0.501 ± 0.091 | 0.938 ± 0.047 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.38 ± 0.078 | 2.05 ± 0.123 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 290.349 ± 11.373 | 2002.61 ± 2915.9 | average RTT of the probe ping, ms |
| ping_loss | 18.333 ± 10.181 | 9.583 ± 7.108 | probe ping loss, percent |
| flood_goodput | 4.367 ± 0.091 | 0.157 ± 0.185 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 5.19 ± 0.079 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 ± 0 | 2 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 0 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| metered | 0 ± 0 | 3 ± 0 | hosts that got a bandwidth meter (burst, police) |
| actions | 0 ± 0 | 5 ± 0 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 51.167 ± 26.553 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 36 ± 9.644 | flow rules the app installed during the phase (after only) |

## ddos+te (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 19 ± 1.055 | 22.84 ± 0.284 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 32.003 ± 2.373 | 25.167 ± 0.323 | mean UDP loss over the measured flows, percent |
| jain | 0.835 ± 0.026 | 0.89 ± 0.011 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.963 ± 0.369 | 1.567 ± 0.126 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 45.755 ± 43.276 | 39.072 ± 6.932 | average RTT of the probe ping, ms |
| ping_loss | 0 ± 0 | 0 ± 0 | probe ping loss, percent |
| flood_goodput | 3.703 ± 0.221 | 0.097 ± 0.119 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 5.863 ± 1.063 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 ± 0 | 2 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 0 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| actions | 0 ± 0 | 11 ± 1 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 52.267 ± 26.231 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 47 ± 5 | flow rules the app installed during the phase (after only) |

## ddos+te+police (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 20.94 ± 0.901 | 24.263 ± 2.664 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 62.937 ± 2.837 | 41.007 ± 5.645 | mean UDP loss over the measured flows, percent |
| jain | 0.485 ± 0.034 | 0.933 ± 0.037 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.243 ± 0.045 | 1.633 ± 0.032 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 627.107 ± 86.824 | 52.345 ± 28.805 | average RTT of the probe ping, ms |
| ping_loss | 28.75 ± 2.165 | 0 ± 0 | probe ping loss, percent |
| flood_goodput | 2.467 ± 0.405 | 0.13 ± 0.098 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 7.167 ± 0.093 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 ± 0 | 2 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 0 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| metered | 0 ± 0 | 10 ± 1.732 | hosts that got a bandwidth meter (burst, police) |
| actions | 0 ± 0 | 21.667 ± 4.509 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 87.6 ± 59.213 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 152.667 ± 51.404 | flow rules the app installed during the phase (after only) |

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
