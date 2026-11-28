# Legacy 16 Nov results: one run per scenario, so no spread

## police (1 run, no spread with 1 run)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 11.08 | 11.11 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 77.56 | 32.43 | mean UDP loss over the measured flows, percent |
| jain | 0.41 | 0.952 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.42 | 2.97 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 1006.37 | 616.157 | average RTT of the probe ping, ms |

## te (1 run, no spread with 1 run)

| Metric | App off (before) | App on (after) | Meaning |
|---|---|---|---|
| goodput_total | 17.29 | 25.24 | sum of steady-state goodput of all measured flows, Mbit/s |
| loss_mean | 33.54 | 0 | mean UDP loss over the measured flows, percent |
| jain | 0.814 | 1 | Jain fairness index of goodput (1 = equal shares) |
| worst_goodput | 0.47 | 4.2 | goodput of the worst measured flow, Mbit/s |
| ping_ms | 20.11 | 20.309 | average RTT of the probe ping, ms |
