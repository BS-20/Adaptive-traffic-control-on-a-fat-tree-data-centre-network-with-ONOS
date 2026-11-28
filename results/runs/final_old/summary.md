# Results: mean ± sample standard deviation over repeat runs

## burst (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 6.29 ± 0 | 4.86 ± 0 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 0 ± 0 | 22.74 ± 0 | mean UDP loss over the measured flows, percent |
| jain | 1 ± 0 | 1 ± 0 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 6.29 ± 0 | 4.86 ± 0 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 20.278 ± 0.009 | 20.244 ± 0.034 | average RTT of the probe ping, ms |
| ping_loss | 0 ± 0 | 0 ± 0 | probe ping loss, percent |
| heavy_goodput | 6.29 ± 0 | 4.86 ± 0 | goodput of the steady heavy user, Mbit/s (burst) |
| metered | 0 ± 0 | 2 ± 0 | hosts that got a bandwidth meter (burst, police) |
| actions | 0 ± 0 | 2 ± 0 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 17.3 ± 0.529 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 2 ± 0 | flow rules the app installed during the phase (after only) |

## hard (3 runs)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 4.2 ± 0 | 4.2 ± 0 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 0 ± 0 | 0 ± 0 | mean UDP loss over the measured flows, percent |
| jain | 1 ± 0 | 1 ± 0 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 2.1 ± 0 | 2.1 ± 0 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 20.154 ± 0.048 | 20.289 ± 0.028 | average RTT of the probe ping, ms |
| ping_loss | 0 ± 0 | 0 ± 0 | probe ping loss, percent |
| flood_goodput | 2.33 ± 0 | 2.33 ± 0 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| blocked | 0 ± 0 | 0 ± 0 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 ± 0 | 1 ± 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| voip_goodput | 3.15 ± 0 | 0 ± 0 | goodput of the VoIP-like legitimate host, Mbit/s (hard) |
| actions | 0 ± 0 | 1 ± 0 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 17.9 ± 1.552 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 1 ± 0 | flow rules the app installed during the phase (after only) |
