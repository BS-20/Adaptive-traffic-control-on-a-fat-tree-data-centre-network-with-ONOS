#!/usr/bin/env bash
# Builds ../DCN_Task2.zip (next to task2/, not inside it) for the Canvas submission: the task2/ tree as it is,
# minus the archive, handoff notes, caches, live/demo runs and the zip itself.
#   ./tools/package.sh
# Start inside the zip: task2/README.md
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$(cd .. && pwd)/DCN_Task2.zip"
rm -f "$OUT"
(cd .. && zip -qr -X "$OUT" task2 -x 'task2/_archive/*' 'task2/.handoff/*' 'task2/.git/*' \
    '*/__pycache__/*' '*/.pytest_cache/*' 'task2/results/logs/dashboard.log' \
    'task2/results/runs/live/*' 'task2/results/runs/demo_live/*' 'task2/slides/*.aux' 'task2/slides/*.log' \
    'task2/docs/ALGORITHM_PROPOSAL.*' 'task2/docs/Research_Papers.*' 'task2/results/logs/steps/*' 'task2/results/fattree_k*.mn')
echo "$OUT  $(du -h "$OUT" | cut -f1), $(unzip -l "$OUT" | tail -1 | awk '{print $2}') files"
