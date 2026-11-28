# Results: mean ± sample standard deviation over repeat runs

## hping (1 run, no spread with 1 run)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 3 | 4.2 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 28.45 | 0 | mean UDP loss over the measured flows, percent |
| jain | 1 | 1 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 1.47 | 2.1 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 121.433 | 35.473 | average RTT of the probe ping, ms |
| ping_loss | 25 | 2.5 | probe ping loss, percent |
| flood_goodput | 5.58 | 0 | flood traffic that reached the victim, Mbit/s (ddos, hard) |
| detect_s | - | 6.15 | seconds from flood start to the first BLOCK or QUARANTINE of a flooder (after only) |
| blocked | 0 | 1 | flooding hosts blocked or quarantined (ddos, hard) |
| false_pos | 0 | 0 | non-flooding hosts blocked or quarantined (ddos, hard) |
| actions | 0 | 1 | REROUTE + REPATH + METER + QUARANTINE + BLOCK events made by the app |
| loop_ms | - | 37.3 | mean time of one control-loop round (poll ONOS, decide, act), ms (after only) |
| rules | - | 1 | flow rules the app installed during the phase (after only) |
