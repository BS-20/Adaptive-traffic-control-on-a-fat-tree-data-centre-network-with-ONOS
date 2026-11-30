#!/usr/bin/env python3
"""Regenerates every table and figure from raw results. Never edits raw files.

    ./run.sh analyse results/runs/<tag>      new runs (raw iperf/ping logs)
    ./run.sh analyse --legacy results/legacy_2026-11-16_raw   the 16 Nov single runs (per-second CSVs only)

Tables need nothing extra. Figures need matplotlib (/usr/bin/python3 has it, the
Mininet image does not). Without matplotlib the tables are still written.

Output for a run folder:
    summary_mean_std.csv, summary.md, rep<r>/<scenario>_summary.csv
    plots/<scenario>_timeline_rep<r>.png   per-second goodput, app actions marked
    plots/<scenario>_before_after.png      mean ± std of the key metrics
Output for --legacy: results/runs/legacy_2026-11-16/plots/ and summary.md
(the legacy files themselves are only read).
"""
import argparse
import csv
import glob
import os
import re

import measure

# Categorical slots 1-6 of the dataviz reference palette (light mode), fixed order.
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
OTHER = "#8c8c88"
PHASE_COLOR = {"before": "#8c8c88", "after": "#2a78d6"}
INK, MUTED, GRID = "#1f1f1e", "#5f5e5a", "#e4e3df"
KEY_METRICS = [("goodput_total", "Total goodput (Mbit/s)"), ("loss_mean", "Mean loss (%)"),
               ("jain", "Jain fairness"), ("ping_ms", "Probe RTT (ms)")]
DDOS_METRICS = [("goodput_total", "Legit goodput (Mbit/s)"), ("loss_mean", "Legit loss (%)"),
                ("ping_ms", "Legit RTT (ms)"), ("flood_goodput", "Flood reaching victim (Mbit/s)")]


def plt_or_none():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not found: tables written, figures skipped. Use /usr/bin/python3.")
        return None
    plt.rcParams.update({"axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED,
                         "ytick.color": MUTED, "text.color": INK, "axes.grid": True, "grid.color": GRID,
                         "axes.spines.top": False, "axes.spines.right": False, "font.size": 9,
                         "lines.linewidth": 2})
    return plt


def color_of(i):
    return SERIES[i] if i < len(SERIES) else OTHER


def timeline_figure(plt, panels, title, path):
    """panels: [(phase, {flow: [(t, mbps)]}, [(t, label)] marks)]. One panel per phase, shared y."""
    fig, axes = plt.subplots(1, len(panels), figsize=(5.2 * len(panels), 3.4), sharey=True, squeeze=False)
    flows = sorted({f for _, series, _ in panels for f in series}, key=lambda s: [int(x) for x in re.findall(r"\d+", s)])
    for ax, (phase, series, marks) in zip(axes[0], panels):
        for i, flow in enumerate(flows):
            pts = sorted(series.get(flow, []))
            if pts:
                xs, ys = [], []
                for k, (t, v) in enumerate(pts):          # no line across a gap with no reports (between pulses)
                    if k and t - pts[k - 1][0] > 1.5:
                        xs.append(float("nan")); ys.append(float("nan"))
                    xs.append(t); ys.append(v)
                ax.plot(xs, ys, color=color_of(i), label=flow)
        merged = {}
        for t, label in marks:                     # one label per moment: "BLOCK h9, h10"
            ev, _, who = label.partition(" ")
            merged.setdefault((round(t), ev), []).append(who)
        marks = [(t, f"{ev} {', '.join(w for w in who if w)}".strip()) for (t, ev), who in sorted(merged.items())]
        for t, label in marks:
            ax.axvline(t, color=MUTED, linestyle="--", linewidth=1)
            ax.text(t, ax.get_ylim()[1] if ax.lines else 1, " " + label, rotation=90, va="top",
                    fontsize=7, color=MUTED)
        ax.set_title(f"{phase}: app {'off' if phase == 'before' else 'on'}")
        ax.set_xlabel("time in phase (s)")
    axes[0][0].set_ylabel("goodput (Mbit/s)")
    axes[0][-1].legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def label_of(v):
    return f"{v:.0f}" if abs(v) >= 100 else f"{v:.2f}".rstrip("0").rstrip(".")


def bars_figure(plt, scenario, stats, path, n):
    metrics = DDOS_METRICS if "ddos" in scenario.split("+") else KEY_METRICS
    fig, axes = plt.subplots(1, len(metrics), figsize=(2.6 * len(metrics), 3.0))
    for ax, (name, label) in zip(axes, metrics):
        for j, phase in enumerate(("before", "after")):
            s = next((x for x in stats if x["scenario"] == scenario and x["phase"] == phase
                      and x["metric"] == name), None)
            if not s or s["mean"] is None:
                continue
            ax.bar(j, s["mean"], width=0.6, color=PHASE_COLOR[phase],
                   yerr=s["std"] if s["std"] is not None else None, capsize=4, ecolor=INK)
            ax.text(j, s["mean"], label_of(s["mean"]), ha="center", va="bottom", fontsize=8, color=INK)
        ax.set_xticks([0, 1], ["app off", "app on"])
        ax.set_title(label, fontsize=9)
        ax.grid(axis="x", visible=False)
    spread = f"{n} runs, error bars = 1 sample std" if n > 1 else "1 run, no error bars"
    fig.suptitle(f"{scenario}: before vs after ({spread})")
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def analyse_run(run_dir):
    records, stats = measure.write_tables(run_dir)
    if not records:
        raise SystemExit(f"no rep*/<scenario>_<phase>/meta.json under {run_dir}")
    print(open(os.path.join(run_dir, "summary.md")).read())
    plt = plt_or_none()
    if not plt:
        return
    out = os.path.join(run_dir, "plots")
    os.makedirs(out, exist_ok=True)
    import json
    for sc in sorted({r["scenario"] for r in records}):
        reps = sorted({r["rep"] for r in records if r["scenario"] == sc})
        for rep in reps:
            panels = []
            for rec in [r for r in records if r["scenario"] == sc and r["rep"] == rep]:
                _, _, timeline = measure.phase_metrics(rec["dir"])
                series, bulk = {}, set()
                for flow, role, t, mbps in timeline:
                    if role == "bulk":                   # 30 Mbit/s trap flow: it would flatten every other line
                        bulk.add(flow); continue
                    name = flow + (f" ({role})" if role in ("flood", "bulk") else "")
                    acc = series.setdefault(name, {})     # one host pair sent as several flows (pulses): sum them
                    acc[round(t, 1)] = acc.get(round(t, 1), 0.0) + mbps
                series = {k: sorted(v.items()) for k, v in series.items()}
                meta = json.load(open(os.path.join(rec["dir"], "meta.json")))
                marks = [(f["offset"], "flood start") for f in meta["flows"] if f["role"] == "flood"][:1]
                for e in measure.read_events(os.path.join(rec["dir"], "events.csv")):
                    if e["event"] in ("REROUTE", "REPATH", "METER", "BLOCK", "QUARANTINE", "RESTORE", "RELEASE",
                                      "UNBLOCK", "UNQUARANTINE"):
                        marks.append((round(e["time"] - meta["t0"], 1), f"{e['event']} {e['subject']}"))
                panels.append((rec["phase"], series, marks))
            note = f" (bulk {', '.join(sorted(bulk)).replace('-', '>')} at ~30 Mbit/s not drawn)" if bulk else ""
            timeline_figure(plt, panels, f"{sc}, rep {rep}: goodput per iperf report{note}",
                            os.path.join(out, f"{sc}_timeline_rep{rep}.png"))
        bars_figure(plt, sc, stats, os.path.join(out, f"{sc}_before_after.png"), len(reps))
    print("figures in", out)


def analyse_legacy(results_dir, out_dir):
    """16 Nov single runs: <sc>_summary.csv and <sc>_<phase>_<flow>.csv. Raw iperf logs were not kept."""
    os.makedirs(out_dir, exist_ok=True)
    stats = []
    for path in sorted(glob.glob(os.path.join(results_dir, "*_summary.csv"))):
        sc = os.path.basename(path).split("_")[0]
        rows = list(csv.DictReader(open(path)))
        for phase in ("before", "after"):
            total = next(r for r in rows if r["phase"] == f"{sc}_{phase}" and r["flow"] == "TOTAL")
            flows = [r for r in rows if r["phase"] == f"{sc}_{phase}" and r["flow"] != "TOTAL"]
            m = {"goodput_total": float(total["goodput"]), "loss_mean": float(total["loss"]),
                 "jain": float(total["ping_ms"].split("=")[1]),
                 "worst_goodput": min(float(r["goodput"]) for r in flows),
                 "ping_ms": float(flows[0]["ping_ms"])}
            stats += [dict(scenario=sc, phase=phase, metric=k, n=1, mean=v, std=None) for k, v in m.items()]
    with open(os.path.join(out_dir, "summary.md"), "w") as f:
        f.write(measure.markdown(stats).replace(
            "# Results: mean ± sample standard deviation over repeat runs",
            "# Legacy 16 Nov results: one run per scenario, so no spread", 1))
    print(open(os.path.join(out_dir, "summary.md")).read())
    plt = plt_or_none()
    if not plt:
        return
    plots = os.path.join(out_dir, "plots")
    os.makedirs(plots, exist_ok=True)
    for sc in sorted({s["scenario"] for s in stats}):
        panels = []
        for phase in ("before", "after"):
            series = {}
            for p in glob.glob(os.path.join(results_dir, f"{sc}_{phase}_*.csv")):
                flow = os.path.basename(p)[len(f"{sc}_{phase}_"):-4]
                series[flow] = [(float(r["t"]), float(r["mbps"])) for r in csv.DictReader(open(p))]
            panels.append((phase, series, []))
        timeline_figure(plt, panels, f"{sc}, 16 Nov single run: per-second goodput",
                        os.path.join(plots, f"{sc}_timeline.png"))
        bars_figure(plt, sc, stats, os.path.join(plots, f"{sc}_before_after.png"), 1)
    print("figures in", plots)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", nargs="?", help="results/runs/<tag>")
    ap.add_argument("--legacy", metavar="DIR", help="folder with the 16 Nov summary CSVs (results)")
    ap.add_argument("--out", default="results/runs/legacy_2026-11-16", help="output folder for --legacy")
    a = ap.parse_args()
    if a.legacy:
        analyse_legacy(a.legacy, a.out)
    elif a.run_dir:
        analyse_run(a.run_dir)
    else:
        ap.error("give a run folder or --legacy results")


if __name__ == "__main__":
    main()
