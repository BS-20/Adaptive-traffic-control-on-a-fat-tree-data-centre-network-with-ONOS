# TC10: detector comparison

Data: results/datasets/data_full. 23887 host-rounds from 40 runs, 2146 attack (rows under 10 pkt/s dropped as idle).

Evaluation: leave-one-run-out. Each run is scored by detectors trained on the other 39 runs, and the held-out predictions are pooled. The entropy threshold is tuned on the training runs each time (chosen: [0.85, 0.9]). XGBoost settings come from grouped 5-fold CV on all runs: {'n_estimators': 200, 'max_depth': 3, 'learning_rate': 0.1}, so the XGBoost numbers are slightly optimistic.

Deployed model: fit on all 40 runs, `models/xgb.json`. The plain-Python scorer in detect.py matches xgboost to 1.0e-07.

## active rows

| Detector | Accuracy | Precision | Recall | F1 | FPR | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|---|
| fixed rule | 0.9192 | 0.5779 | 0.3733 | 0.4536 | 0.02691 | 801 | 585 | 1345 | 21156 |
| entropy | 0.7725 | 0.2091 | 0.5508 | 0.3032 | 0.2056 | 1182 | 4470 | 964 | 17271 |
| random forest | 0.9883 | 0.9451 | 0.9231 | 0.934 | 0.00529 | 1981 | 115 | 165 | 21626 |
| xgboost | 0.9994 | 0.9967 | 0.9963 | 0.9965 | 0.00032 | 2138 | 7 | 8 | 21734 |

## flagged rows (tvc>=3)

| Detector | Accuracy | Precision | Recall | F1 | FPR | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|---|
| fixed rule | 0.8945 | 0.5789 | 0.3784 | 0.4577 | 0.03671 | 800 | 582 | 1314 | 15274 |
| entropy | 0.739 | 0.2381 | 0.5539 | 0.333 | 0.23638 | 1171 | 3748 | 943 | 12108 |
| random forest | 0.9848 | 0.9458 | 0.9238 | 0.9347 | 0.00706 | 1953 | 112 | 161 | 15744 |
| xgboost | 0.9995 | 0.9972 | 0.9986 | 0.9979 | 0.00038 | 2111 | 6 | 3 | 15850 |

## Per held-out run (TP / FN / FP)

| Run | Attack | fixed rule | entropy | random forest | xgboost |
|---|---|---|---|---|---|
| data_full/run01 | 6 x 1804 pkt/s, 64 B | 0 / 101 / 0 | 0 / 101 / 62 | 99 / 2 / 0 | 99 / 2 / 0 |
| data_full/run02 | no attack | 0 / 0 / 0 | 0 / 0 / 94 | 0 / 0 / 0 | 0 / 0 / 0 |
| data_full/run03 | 3 x 2200 pkt/s, 64 B | 31 / 4 / 0 | 0 / 35 / 127 | 35 / 0 / 1 | 34 / 1 / 0 |
| data_full/run04 | 4 x 1605 pkt/s, 64 B | 0 / 92 / 0 | 0 / 92 / 72 | 92 / 0 / 0 | 92 / 0 / 0 |
| data_full/run05 | 6 x 4121 pkt/s, 32 B | 168 / 36 / 0 | 132 / 72 / 112 | 204 / 0 / 0 | 204 / 0 / 0 |
| data_full/run06 | no attack | 0 / 0 / 0 | 0 / 0 / 76 | 0 / 0 / 0 | 0 / 0 / 0 |
| data_full/run07 | no attack | 0 / 0 / 45 | 0 / 0 / 74 | 0 / 0 / 1 | 0 / 0 / 0 |
| data_full/run08 | no attack | 0 / 0 / 0 | 0 / 0 / 85 | 0 / 0 / 0 | 0 / 0 / 0 |
| data_full/run09 | 5 x 2600 pkt/s, 64 B | 169 / 1 / 0 | 143 / 27 / 81 | 170 / 0 / 0 | 170 / 0 / 0 |
| data_full/run10 | 5 x 1519 pkt/s, 256 B | 0 / 155 / 54 | 155 / 0 / 307 | 155 / 0 / 53 | 155 / 0 / 3 |
| data_full/run11 | 5 x 3508 pkt/s, 32 B | 42 / 28 / 0 | 5 / 65 / 120 | 70 / 0 / 1 | 70 / 0 / 0 |
| data_full/run12 | no attack | 0 / 0 / 44 | 0 / 0 / 84 | 0 / 0 / 0 | 0 / 0 / 0 |
| data_full/run13 | 3 x 3349 pkt/s, 512 B | 0 / 42 / 0 | 42 / 0 / 102 | 42 / 0 / 0 | 42 / 0 / 0 |
| data_full/run14 | 5 x 1105 pkt/s, 256 B | 0 / 55 / 40 | 0 / 55 / 40 | 55 / 0 / 0 | 52 / 3 / 0 |
| data_full/run15 | 5 x 3076 pkt/s, 128 B | 100 / 25 / 53 | 110 / 15 / 105 | 125 / 0 / 0 | 125 / 0 / 0 |
| data_full/run16 | 3 x 1978 pkt/s, 64 B | 40 / 20 / 0 | 0 / 60 / 105 | 60 / 0 / 1 | 60 / 0 / 1 |
| data_full/run17 | no attack | 0 / 0 / 0 | 0 / 0 / 195 | 0 / 0 / 0 | 0 / 0 / 0 |
| data_full/run18 | 2 x 3406 pkt/s, 256 B | 0 / 74 / 0 | 74 / 0 / 71 | 3 / 71 / 0 | 74 / 0 / 0 |
| data_full/run19 | no attack | 0 / 0 / 0 | 0 / 0 / 102 | 0 / 0 / 0 | 0 / 0 / 0 |
| data_full/run20 | 1 x 5392 pkt/s, 64 B | 12 / 0 / 0 | 0 / 12 / 179 | 0 / 12 / 0 | 12 / 0 / 0 |
| data_full/run21 | 3 x 1767 pkt/s, 128 B | 0 / 63 / 0 | 0 / 63 / 126 | 8 / 55 / 0 | 63 / 0 / 0 |
| data_full/run22 | no attack | 0 / 0 / 0 | 0 / 0 / 73 | 0 / 0 / 0 | 0 / 0 / 0 |
| data_full/run23 | 1 x 1623 pkt/s, 64 B | 0 / 24 / 0 | 1 / 23 / 91 | 24 / 0 / 0 | 24 / 0 / 0 |
| data_full/run24 | 5 x 1884 pkt/s, 256 B | 0 / 100 / 55 | 5 / 95 / 93 | 100 / 0 / 0 | 99 / 1 / 0 |
| data_full/run25 | 5 x 3644 pkt/s, 64 B | 64 / 16 / 0 | 80 / 0 / 97 | 80 / 0 / 0 | 80 / 0 / 0 |
| data_full/run26 | 6 x 1605 pkt/s, 512 B | 0 / 195 / 0 | 195 / 0 / 175 | 193 / 2 / 0 | 194 / 1 / 3 |
| data_full/run27 | no attack | 0 / 0 / 0 | 0 / 0 / 64 | 0 / 0 / 0 | 0 / 0 / 0 |
| data_full/run28 | 2 x 1171 pkt/s, 256 B | 0 / 32 / 43 | 0 / 32 / 125 | 12 / 20 / 0 | 32 / 0 / 0 |
| data_full/run29 | no attack | 0 / 0 / 38 | 0 / 0 / 4 | 0 / 0 / 0 | 0 / 0 / 0 |
| data_full/run30 | 4 x 1434 pkt/s, 64 B | 0 / 92 / 0 | 84 / 8 / 141 | 92 / 0 / 30 | 92 / 0 / 0 |
| data_full/run31 | 6 x 1379 pkt/s, 32 B | 79 / 17 / 54 | 0 / 96 / 146 | 96 / 0 / 26 | 96 / 0 / 0 |
| data_full/run32 | no attack | 0 / 0 / 0 | 0 / 0 / 99 | 0 / 0 / 0 | 0 / 0 / 0 |
| data_full/run33 | 4 x 3980 pkt/s, 512 B | 0 / 80 / 53 | 80 / 0 / 63 | 80 / 0 / 1 | 80 / 0 / 0 |
| data_full/run34 | no attack | 0 / 0 / 0 | 0 / 0 / 102 | 0 / 0 / 0 | 0 / 0 / 0 |
| data_full/run35 | 4 x 1853 pkt/s, 32 B | 0 / 64 / 0 | 28 / 36 / 260 | 64 / 0 / 0 | 64 / 0 / 0 |
| data_full/run36 | no attack | 0 / 0 / 0 | 0 / 0 / 151 | 0 / 0 / 0 | 0 / 0 / 0 |
| data_full/run37 | no attack | 0 / 0 / 106 | 0 / 0 / 127 | 0 / 0 / 1 | 0 / 0 / 0 |
| data_full/run38 | no attack | 0 / 0 / 0 | 0 / 0 / 103 | 0 / 0 / 0 | 0 / 0 / 0 |
| data_full/run39 | 6 x 4368 pkt/s, 128 B | 96 / 29 / 0 | 48 / 77 / 73 | 122 / 3 / 0 | 125 / 0 / 0 |
| data_full/run40 | no attack | 0 / 0 / 0 | 0 / 0 / 164 | 0 / 0 / 0 | 0 / 0 / 0 |

## XGBoost feature importance (gain, deployed model)

| Feature | Gain |
|---|---|
| avg_bytes | 575.61 |
| fan_in | 318.83 |
| dst_share | 292.56 |
| pps | 67.72 |
| mbps | 31.03 |
| growth | 24.8 |
| over_s | 13.98 |
| n_dst | 0.55 |
| reverse | 0.0 |

## Cross-validation (grouped by run)

| Trees | Depth | F1 mean | F1 std |
|---|---|---|---|
| 100 | 3 | 0.9877 | 0.0148 |
| 100 | 4 | 0.9918 | 0.0078 |
| 100 | 6 | 0.9719 | 0.0223 |
| 200 | 3 | 0.9933 | 0.0071 |
| 200 | 4 | 0.9926 | 0.0083 |
| 200 | 6 | 0.9716 | 0.0235 |
