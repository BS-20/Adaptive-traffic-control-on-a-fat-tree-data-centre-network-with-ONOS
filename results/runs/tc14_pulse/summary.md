# Results: mean ± sample standard deviation over repeat runs

## pulse (1 run, no spread with 1 run)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 3.93 | 7.3 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 52.97 | 12.93 | mean UDP loss over the measured flows, percent |
| jain | 0.917 | 0.998 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.51 | 1.75 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 22.781 | 20.252 | average RTT of the probe ping, ms |
| ping_loss | 0 | 0 | probe ping loss, percent |
| flood_goodput | 8.38 | 2.35 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 7.16 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 | 3 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 | 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| quarantined | 0 | 2 | hosts that got the soft action: a 1 Mbit/s quarantine meter (model unsure, 0.5 <= P < 0.9) |
| hold_max | - | 20 | longest hold time given to a mitigated host, s (doubles for a repeat offender) |
| util_max | 99.9 | 99.9 | busiest fabric link, percent of capacity, mean over the steady-state rounds |
| core_links | 6 | 3 | directed core links carrying over 10 % load, mean over the steady-state rounds |
| actions | 0 | 4 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | 75.8 | 30.6 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | 0 | 4 | flow rules the app installed during the phase (after only) |
