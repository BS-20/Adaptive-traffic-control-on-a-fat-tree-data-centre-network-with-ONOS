#!/usr/bin/env bash
# Rebuilds Task2_Slides.pdf: result tables from the raw logs, figures from the run folders' plots.
# Refuses to finish while the deck still has a red \TBD{} number from before the final runs.
set -euo pipefail
cd "$(dirname "$0")"
( cd .. && ./run.sh report_tables )
for t in final final_tcp tc13_hping tc14_pulse; do
  [ -d "../results/runs/$t" ] && [ ! -d "../results/runs/$t/plots" ] && ( cd .. && ./run.sh analyse "results/runs/$t" > /dev/null )
done
mkdir -p fig_task2
cp_fig() { [ -f "$1" ] && cp "$1" "fig_task2/$2" || echo "no figure $1"; }
P=../results/runs/${FINAL_TAG:-final}/plots
cp_fig "$P/te_timeline_rep1.png" te_timeline.png
cp_fig "$P/ddos_timeline_rep1.png" ddos_timeline.png
cp_fig "$P/linkfail_timeline_rep1.png" linkfail_timeline.png
cp_fig "$P/ddos+te+police_before_after.png" all_before_after.png
cp_fig ../results/runs/tc13_hping/plots/hping_timeline_rep1.png hping_timeline.png
cp_fig ../results/runs/tc14_pulse/plots/pulse_timeline_rep1.png pulse_timeline.png
cp_fig ../results/runs/final_tcp/plots/te_timeline_rep1.png te_tcp_timeline.png
if grep -n '\\TBD{' Task2_Slides.tex | grep -v newcommand; then
  echo "Task2_Slides.tex still has \\TBD numbers (listed above): fill them from results/RESULTS.md" >&2
  exit 1
fi
~/.local/bin/tectonic -X compile Task2_Slides.tex 2>&1 | grep -E "^(error|warning: .*(Overfull|undefined))|Writing" || true
ls -l Task2_Slides.pdf
# Canvas copy with student IDs (needs authors_private.tex, kept out of git)
if [ -f authors_private.tex ]; then
  printf '\\def\\withids{1}\\input{Task2_Slides.tex}\n' > Task2_Slides_submit.tex
  ~/.local/bin/tectonic -X compile Task2_Slides_submit.tex 2>&1 | grep -E "^error|Writing" || true
  rm -f Task2_Slides_submit.tex
  ls -l Task2_Slides_submit.pdf
fi
