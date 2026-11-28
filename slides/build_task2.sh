#!/usr/bin/env bash
# Rebuilds Task2_Slides.pdf: result tables from the raw logs, figures from results/runs/final/plots.
set -euo pipefail
cd "$(dirname "$0")"
( cd .. && ./run.sh report_tables )
P=../results/runs/${FINAL_TAG:-final}/plots
mkdir -p fig_task2
cp_fig() { [ -f "$P/$1" ] && cp "$P/$1" "fig_task2/$2" || echo "no figure $P/$1"; }
cp_fig te_timeline_rep1.png te_timeline.png
cp_fig ddos_timeline_rep1.png ddos_timeline.png
cp_fig linkfail_timeline_rep1.png linkfail_timeline.png
cp_fig "ddos+te+police_before_after.png" all_before_after.png
P=../results/runs/tc13_hping/plots; cp_fig hping_timeline_rep1.png hping_timeline.png
~/.local/bin/tectonic -X compile Task2_Slides.tex 2>&1 | grep -E "^(error|warning: .*(Overfull|undefined))|Writing" || true
ls -l Task2_Slides.pdf
# Canvas copy with student IDs (needs authors_private.tex, kept out of git)
if [ -f authors_private.tex ]; then
  printf '\\def\\withids{1}\\input{Task2_Slides.tex}\n' > Task2_Slides_submit.tex
  ~/.local/bin/tectonic -X compile Task2_Slides_submit.tex 2>&1 | grep -E "^error|Writing" || true
  rm -f Task2_Slides_submit.tex
  ls -l Task2_Slides_submit.pdf
fi
